import argparse
import base64
import json
import math
import os
import re
import secrets
import threading
import time
from collections import deque
from datetime import datetime
from decimal import Decimal
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .agent import ApprovalCard, Outcome
from .bootstrap import build_agent
from .catalog import Catalog
from .config import load_settings
from .intake import read_list
from .matcher import Matcher
from .scenarios import SCENARIOS
from .sie import SIE

WEB = Path(__file__).resolve().parent / "web"
STATIC_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
CARD_RESOLVE = re.compile(r"^/api/card/([A-Za-z0-9-]+)/resolve$")
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
}
MAX_BODY = 65536
PHOTO_BODY = 6 * 1024 * 1024
MAX_PHOTO = 4 * 1024 * 1024
MAX_TEXT = 1000
COOKIE = "duka_sid"
SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
LOG_LIMIT = 200
SIE_LIMIT = 40


def _number(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


def _epoch_ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


class Desk:
    def __init__(self, factory, sie, clock=datetime.now):
        self._factory = factory
        self._sie = sie
        self._clock = clock
        self._lock = threading.RLock()
        self._build()

    def _build(self) -> None:
        self._agent, self._ledger, self._catalog = self._factory()
        self._log: list[dict] = []
        self._counter = 0

    def reset(self) -> None:
        with self._lock:
            self._build()

    def _record(self, customer_id, text, source, outcome: Outcome, owner_action=None) -> dict:
        self._counter += 1
        customer = self._ledger.customer(customer_id)
        entry = {
            "id": self._counter,
            "at": self._clock().strftime("%H:%M:%S"),
            "customer_id": customer_id,
            "customer_name": customer.name,
            "text": text,
            "source": source,
            "owner_action": owner_action,
            "reply": outcome.reply,
            "kind": outcome.kind,
            "language": outcome.language,
            "guard_ok": outcome.guard_ok,
            "violations": list(outcome.violations),
            "trace": list(outcome.trace),
            "card_id": outcome.card.id if outcome.card else None,
            "invoice_id": outcome.invoice_id,
        }
        self._log.append(entry)
        del self._log[:-LOG_LIMIT]
        return entry

    def has_customer(self, customer_id: str) -> bool:
        with self._lock:
            return any(c.id == customer_id for c in self._ledger.customers())

    def message(self, customer_id: str, text: str, source: str) -> dict:
        with self._lock:
            self._ledger.customer(customer_id)
            outcome = self._agent.handle_message(customer_id, text, self._clock())
            return self._record(customer_id, text, source, outcome)

    def resolve(self, card_id: str, action: str) -> dict:
        with self._lock:
            cards = {card.id: card for card in self._agent.pending_cards()}
            if card_id not in cards:
                raise ValueError(f"no open card {card_id}")
            outcome = self._agent.resolve_card(card_id, action, self._clock())
            return self._record(
                cards[card_id].customer_id, None, "owner", outcome, owner_action=action
            )

    def expire_due(self) -> None:
        with self._lock:
            now = self._clock()
            due = [card for card in self._agent.pending_cards() if now >= card.expires_at]
            if not due:
                return
            for card, outcome in zip(due, self._agent.expire(now)):
                self._record(card.customer_id, None, "timeout", outcome, owner_action="timeout")

    def _card_json(self, card: ApprovalCard) -> dict:
        return {
            "id": card.id,
            "customer_id": card.customer_id,
            "customer_name": self._ledger.customer(card.customer_id).name,
            "kind": card.kind,
            "title": card.title,
            "detail": card.detail,
            "options": [{"key": o.key, "label": o.label} for o in card.options],
            "default_action": card.default_action,
            "created_at": _epoch_ms(card.created_at),
            "expires_at": _epoch_ms(card.expires_at),
        }

    def state(self) -> dict:
        with self._lock:
            customers = []
            for customer in self._ledger.customers():
                balance = self._ledger.balance(customer.id)
                customers.append(
                    {
                        "id": customer.id,
                        "name": customer.name,
                        "language": customer.language,
                        "balance": _number(balance),
                        "limit": _number(customer.credit_limit),
                    }
                )
            return {
                "now": _epoch_ms(self._clock()),
                "customers": customers,
                "cards": [self._card_json(card) for card in self._agent.pending_cards()],
                "log": list(self._log),
                "sie": list(self._sie.events)[-SIE_LIMIT:][::-1],
            }


class Sessions:
    def __init__(self, factory, sie, clock=datetime.now, ttl=7200.0, limit=200, ticker=time.monotonic):
        self._factory = factory
        self._sie = sie
        self._clock = clock
        self._ttl = ttl
        self._limit = limit
        self._ticker = ticker
        self._lock = threading.Lock()
        self._desks: dict[str, list] = {}

    def __len__(self) -> int:
        return len(self._desks)

    def _purge(self, now: float) -> None:
        for sid in [s for s, (_, seen) in self._desks.items() if now - seen > self._ttl]:
            del self._desks[sid]

    def get(self, sid: str | None) -> tuple[str, Desk]:
        with self._lock:
            now = self._ticker()
            self._purge(now)
            if sid in self._desks:
                self._desks[sid][1] = now
                return sid, self._desks[sid][0]
            while len(self._desks) >= self._limit:
                oldest = min(self._desks, key=lambda s: self._desks[s][1])
                del self._desks[oldest]
            sid = secrets.token_urlsafe(16)
            desk = Desk(self._factory, self._sie, self._clock)
            self._desks[sid] = [desk, now]
            return sid, desk

    def desks(self) -> list[Desk]:
        with self._lock:
            return [entry[0] for entry in self._desks.values()]


class RateLimiter:
    def __init__(self, limit: int, window: float, ticker=time.monotonic):
        self._limit = limit
        self._window = window
        self._ticker = ticker
        self._lock = threading.Lock()
        self._events: dict[str, deque] = {}

    def allow(self, key: str) -> tuple[bool, int]:
        with self._lock:
            now = self._ticker()
            if len(self._events) > 5000:
                for stale in [k for k, q in self._events.items() if not q or now - q[-1] >= self._window]:
                    del self._events[stale]
            queue = self._events.setdefault(key, deque())
            while queue and now - queue[0] >= self._window:
                queue.popleft()
            if len(queue) >= self._limit:
                return False, max(1, math.ceil(self._window - (now - queue[0])))
            queue.append(now)
            return True, 0


class App:
    def __init__(
        self,
        sessions: Sessions,
        ip_limiter: RateLimiter,
        message_limiter: RateLimiter,
        trust_proxy: bool = False,
        reader=None,
    ):
        self.reader = reader
        self.sessions = sessions
        self.ip_limiter = ip_limiter
        self.message_limiter = message_limiter
        self.trust_proxy = trust_proxy


def scenarios_json() -> list[dict]:
    return [
        {
            "id": s.id,
            "title": s.title,
            "customer_id": s.customer_id,
            "source": s.source,
            "text": s.text,
        }
        for s in SCENARIOS
    ]


def decode_image(value) -> bytes:
    if not isinstance(value, str) or not value:
        raise ValueError("image is required")
    if value.startswith("data:"):
        value = value.split(",", 1)[-1]
    try:
        raw = base64.b64decode(value, validate=True)
    except ValueError:
        raise ValueError("image is not valid base64") from None
    if not raw or len(raw) > MAX_PHOTO:
        raise ValueError("image must be between 1 byte and 4 MB")
    return raw


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            return

        def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for name, value in SECURITY_HEADERS.items():
                self.send_header(name, value)
            for name, value in (extra or {}).items():
                self.send_header(name, value)
            pending = getattr(self, "_new_sid", None)
            if pending:
                secure = app.trust_proxy and self.headers.get("X-Forwarded-Proto", "") == "https"
                cookie = f"{COOKIE}={pending}; Path=/; HttpOnly; SameSite=Lax; Max-Age=7200"
                self.send_header("Set-Cookie", cookie + ("; Secure" if secure else ""))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload, extra: dict | None = None) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8", extra)

        def _static(self, name: str) -> None:
            path = WEB / name
            if not STATIC_NAME.match(name) or not path.is_file():
                self._json(404, {"error": "not found"})
                return
            content_type = CONTENT_TYPES.get(path.suffix, "application/octet-stream")
            self._send(200, path.read_bytes(), content_type)

        def _client_ip(self) -> str:
            if app.trust_proxy:
                forwarded = self.headers.get("X-Forwarded-For", "")
                if forwarded:
                    return forwarded.split(",")[-1].strip()
            return self.client_address[0]

        def _desk(self) -> Desk:
            jar = SimpleCookie()
            try:
                jar.load(self.headers.get("Cookie", ""))
            except Exception:
                jar = SimpleCookie()
            morsel = jar.get(COOKIE)
            sid = morsel.value if morsel and SESSION_ID.match(morsel.value) else None
            current, desk = app.sessions.get(sid)
            if current != sid:
                self._new_sid = current
            return desk

        def _limited(self, limiter: RateLimiter, key: str) -> bool:
            allowed, retry = limiter.allow(key)
            if allowed:
                return False
            self._json(
                429,
                {"error": f"Too many requests, try again in {retry} seconds"},
                {"Retry-After": str(retry)},
            )
            return True

        def _body(self, limit: int = MAX_BODY) -> dict | None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None
            if length <= 0 or length > limit:
                return None
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None
            return data if isinstance(data, dict) else None

        def do_GET(self) -> None:
            self._new_sid = None
            path = self.path.split("?", 1)[0]
            if path == "/":
                self._static("index.html")
            elif path.startswith("/static/"):
                self._static(path[len("/static/"):])
            elif path == "/healthz":
                self._json(200, {"ok": True})
            elif path == "/api/state":
                self._json(200, self._desk().state())
            elif path == "/api/scenarios":
                self._json(200, scenarios_json())
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            self._new_sid = None
            path = self.path.split("?", 1)[0]
            ip = self._client_ip()
            if self._limited(app.ip_limiter, ip):
                return
            if path == "/api/reset":
                self._desk().reset()
                self._json(200, {"ok": True})
                return
            data = self._body(PHOTO_BODY if path == "/api/photo" else MAX_BODY)
            if data is None:
                self._json(400, {"error": "invalid JSON body"})
                return
            try:
                if path == "/api/message":
                    text = str(data.get("text", "")).strip()
                    if not text:
                        raise ValueError("text is required")
                    if len(text) > MAX_TEXT:
                        raise ValueError(f"message is too long (limit {MAX_TEXT} characters)")
                    if self._limited(app.message_limiter, "all"):
                        return
                    source = str(data.get("source", "text"))
                    entry = self._desk().message(str(data.get("customer_id", "")), text, source)
                    self._json(200, {"entry": entry})
                    return
                if path == "/api/photo":
                    if app.reader is None:
                        raise ValueError("photo reading is not enabled on this server")
                    raw = decode_image(data.get("image"))
                    customer_id = str(data.get("customer_id", ""))
                    desk = self._desk()
                    if not desk.has_customer(customer_id):
                        raise KeyError(customer_id)
                    if self._limited(app.message_limiter, "all"):
                        return
                    try:
                        text = app.reader(raw)[:MAX_TEXT]
                    except ValueError:
                        raise
                    except Exception:
                        self._json(502, {"error": "the photo could not be read right now, try again"})
                        return
                    self._json(200, {"entry": desk.message(customer_id, text, "photo")})
                    return
                found = CARD_RESOLVE.match(path)
                if found:
                    entry = self._desk().resolve(found.group(1), str(data.get("action", "")))
                    self._json(200, {"entry": entry})
                    return
            except KeyError:
                self._json(400, {"error": "unknown customer"})
                return
            except ValueError as error:
                self._json(400, {"error": str(error)})
                return
            self._json(404, {"error": "not found"})

    return Handler


def serve(app: App, host: str, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(app))
    stop = threading.Event()

    def expirer() -> None:
        while not stop.wait(0.5):
            for desk in app.sessions.desks():
                desk.expire_due()

    threading.Thread(target=expirer, daemon=True).start()
    server.expirer_stop = stop
    return server


def main() -> None:
    managed = "PORT" in os.environ or "HOST" in os.environ
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0" if managed else "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()
    settings = load_settings()
    sie = SIE(settings)
    catalog = Catalog.load(settings.catalog_path)
    matcher = Matcher(sie, catalog, settings, normalise=True)
    sessions = Sessions(
        lambda: build_agent(settings, sie, matcher),
        sie,
        ttl=float(os.environ.get("SESSION_TTL_MINUTES", "120")) * 60,
        limit=int(os.environ.get("MAX_SESSIONS", "200")),
    )
    app = App(
        sessions,
        RateLimiter(int(os.environ.get("RATE_PER_MINUTE", "40")), 60),
        RateLimiter(int(os.environ.get("RATE_GLOBAL_PER_HOUR", "600")), 3600),
        trust_proxy=os.environ.get("TRUST_PROXY", "") == "1",
        reader=lambda raw: read_list(sie, settings, raw),
    )
    server = serve(app, args.host, args.port)
    print(f"Duka Desk running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.expirer_stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
