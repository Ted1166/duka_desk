import base64
import http.client
import io
import json
import threading
from datetime import datetime, timedelta

import pytest
from PIL import Image

from duka.agent import Agent
from duka.extract import Extractor
from duka.intake import read_list
from duka.ledger import Ledger
from duka.scenarios import SCENARIOS
from duka.server import App, RateLimiter, Sessions, serve

from .stubs import StubMatcher

MAPPING = {"jogoo unga 2kg": "SKU001", "fresh fri 3L": "SKU013"}
START = datetime(2026, 12, 5, 10, 0, 0)
OVER_LIMIT = {"customer_id": "C003", "text": "Please send 10 x Jogoo unga 2kg and 6 x Fresh Fri 3L"}


class Client:
    def __init__(self, port):
        self.port = port
        self.cookie = None

    def request(self, method, path, body=None, raw=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        payload = raw if raw is not None else (json.dumps(body) if body is not None else None)
        sent = dict(headers or {})
        if payload is not None:
            sent["Content-Type"] = "application/json"
        if self.cookie:
            sent["Cookie"] = self.cookie
        connection.request(method, path, body=payload, headers=sent)
        response = connection.getresponse()
        data = response.read()
        set_cookie = response.getheader("Set-Cookie")
        if set_cookie:
            self.cookie = set_cookie.split(";", 1)[0]
        result = (response.status, response, data)
        connection.close()
        return result

    def post(self, path, body, headers=None):
        status, response, data = self.request("POST", path, body, headers=headers)
        return status, json.loads(data)

    def state(self):
        return json.loads(self.request("GET", "/api/state")[2])


@pytest.fixture()
def clock():
    return [START]


@pytest.fixture()
def ticker():
    return [0.0]


@pytest.fixture()
def make_app(sie, catalog, settings, clock, ticker):
    def build(session_limit=50, ip_limit=1000, message_limit=1000, trust_proxy=False, reader=True):
        def factory():
            ledger = Ledger.load(catalog, settings.customers_path, settings.invoices_path)
            matcher = StubMatcher(catalog, MAPPING)
            return Agent(matcher, Extractor(sie, settings), ledger, catalog, settings), ledger, catalog

        sessions = Sessions(factory, sie, clock=lambda: clock[0], ttl=7200, limit=session_limit, ticker=lambda: ticker[0])
        return App(
            sessions,
            RateLimiter(ip_limit, 60, ticker=lambda: ticker[0]),
            RateLimiter(message_limit, 3600, ticker=lambda: ticker[0]),
            trust_proxy=trust_proxy,
            reader=(lambda raw: read_list(sie, settings, raw)) if reader else None,
        )

    return build


@pytest.fixture()
def start_server(make_app):
    running = []

    def start(**options):
        app = make_app(**options)
        server = serve(app, "127.0.0.1", 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        running.append(server)
        return app, lambda: Client(server.server_address[1])

    yield start
    for server in running:
        server.expirer_stop.set()
        server.shutdown()
        server.server_close()


@pytest.fixture()
def web(start_server):
    app, new_client = start_server()
    return app, new_client(), new_client


def test_index_and_static_assets_are_served_with_security_headers(web):
    _, client, _ = web
    status, response, body = client.request("GET", "/")
    assert status == 200 and b"Duka Desk" in body
    assert "default-src 'self'" in response.getheader("Content-Security-Policy")
    assert response.getheader("X-Content-Type-Options") == "nosniff"
    assert client.request("GET", "/static/app.js")[0] == 200
    assert client.request("GET", "/static/style.css")[0] == 200
    status, response, _ = client.request("GET", "/static/logo.svg")
    assert status == 200 and response.getheader("Content-Type") == "image/svg+xml"


def test_page_uses_only_relative_urls_and_no_inline_code():
    from duka.server import WEB

    page = (WEB / "index.html").read_text(encoding="utf-8")
    script = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'id="photo"' in page and 'id="attach"' in page
    assert 'src="static/app.js"' in page and 'href="static/style.css"' in page
    assert "<script>" not in page and "style=" not in page
    assert "'/api" not in script and '"/api' not in script
    assert "style:" not in script


@pytest.mark.parametrize("path", ["/static/%2e%2e/config.py", "/static/..%2Fserver.py", "/static/missing.js", "/nope"])
def test_unknown_and_unsafe_paths_are_404(web, path):
    assert web[1].request("GET", path)[0] == 404


def test_health_and_scenarios(web):
    _, client, _ = web
    assert json.loads(client.request("GET", "/healthz")[2]) == {"ok": True}
    scenarios = json.loads(client.request("GET", "/api/scenarios")[2])
    known = {c["id"] for c in client.state()["customers"]}
    assert len(scenarios) == len(SCENARIOS) >= 6
    assert {s["customer_id"] for s in scenarios} <= known


def test_new_visitor_gets_an_http_only_session_cookie(web):
    _, client, _ = web
    _, response, _ = client.request("GET", "/api/state")
    cookie = response.getheader("Set-Cookie")
    assert cookie.startswith("duka_sid=") and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert "Secure" not in cookie
    _, again, _ = client.request("GET", "/api/state")
    assert again.getheader("Set-Cookie") is None


def test_forged_session_cookie_is_replaced(web):
    _, client, _ = web
    client.cookie = "duka_sid=short"
    _, response, _ = client.request("GET", "/api/state")
    assert response.getheader("Set-Cookie").startswith("duka_sid=")
    client.cookie = "duka_sid=" + "A" * 24
    _, response, _ = client.request("GET", "/api/state")
    assert response.getheader("Set-Cookie") is not None


def test_secure_flag_is_set_behind_an_https_proxy(start_server):
    _, new_client = start_server(trust_proxy=True)
    _, response, _ = new_client().request("GET", "/api/state", headers={"X-Forwarded-Proto": "https"})
    assert "Secure" in response.getheader("Set-Cookie")


def test_over_limit_flow_opens_and_resolves_a_card(web):
    _, client, _ = web
    status, result = client.post("/api/message", OVER_LIMIT)
    assert status == 200 and result["entry"]["kind"] == "approval"
    card = client.state()["cards"][0]
    assert card["default_action"] == "hold"
    assert card["expires_at"] - card["created_at"] == 60000
    assert [o["key"] for o in card["options"]] == ["approve_partial", "hold", "call"]
    status, resolved = client.post(f"/api/card/{card['id']}/resolve", {"action": "approve_partial"})
    assert status == 200 and resolved["entry"]["kind"] == "invoiced"
    after = client.state()
    assert after["cards"] == [] and len(after["log"]) == 2
    assert {c["id"]: c["balance"] for c in after["customers"]}["C003"] == 7815


def test_card_expires_to_hold_after_the_window(web, clock):
    app, client, _ = web
    client.post("/api/message", OVER_LIMIT)
    desk = app.sessions.desks()[0]
    clock[0] = START + timedelta(seconds=59)
    desk.expire_due()
    assert len(client.state()["cards"]) == 1
    clock[0] = START + timedelta(seconds=61)
    desk.expire_due()
    after = client.state()
    assert after["cards"] == [] and after["log"][-1]["owner_action"] == "timeout"
    assert {c["id"]: c["balance"] for c in after["customers"]}["C003"] == 7200


def test_sessions_are_isolated_between_visitors(web):
    _, first, new_client = web
    second = new_client()
    first.post("/api/message", OVER_LIMIT)
    assert len(first.state()["cards"]) == 1
    assert second.state()["cards"] == [] and second.state()["log"] == []
    first.post("/api/reset", {})
    assert first.state()["log"] == []


def test_reset_only_affects_the_callers_session(web):
    _, first, new_client = web
    second = new_client()
    first.post("/api/message", OVER_LIMIT)
    second.post("/api/message", OVER_LIMIT)
    second.post("/api/reset", {})
    assert len(first.state()["log"]) == 1 and second.state()["log"] == []


def test_a_card_from_another_session_cannot_be_resolved(web):
    _, first, new_client = web
    second = new_client()
    first.post("/api/message", OVER_LIMIT)
    card = first.state()["cards"][0]
    second.state()
    status, body = second.post(f"/api/card/{card['id']}/resolve", {"action": "approve_partial"})
    assert status == 400
    assert len(first.state()["cards"]) == 1


def test_bad_requests_are_rejected_cleanly(web):
    _, client, _ = web
    assert client.request("POST", "/api/message", raw="not json")[0] == 400
    assert client.request("POST", "/api/message", raw="[1, 2]")[0] == 400
    assert client.post("/api/message", {"customer_id": "C005", "text": "   "})[0] == 400
    assert client.post("/api/message", {"customer_id": "NOPE", "text": "hi"})[0] == 400
    assert client.post("/api/card/card-99/resolve", {"action": "hold"})[0] == 400
    assert client.post("/api/unknown", {"x": 1})[0] == 404


def test_overlong_message_is_rejected(web):
    _, client, _ = web
    status, body = client.post("/api/message", {"customer_id": "C005", "text": "a" * 1001})
    assert status == 400 and "too long" in body["error"]


def test_invalid_card_action_is_rejected_and_card_stays_open(web):
    _, client, _ = web
    client.post("/api/message", OVER_LIMIT)
    card = client.state()["cards"][0]
    status, _ = client.post(f"/api/card/{card['id']}/resolve", {"action": "approve_everything"})
    assert status == 400 and len(client.state()["cards"]) == 1


def test_per_ip_rate_limit_returns_429_with_retry_after(start_server, ticker):
    _, new_client = start_server(ip_limit=3)
    client = new_client()
    for _ in range(3):
        assert client.post("/api/reset", {})[0] == 200
    status, body = client.post("/api/reset", {})
    assert status == 429 and "try again" in body["error"]
    _, response, _ = client.request("POST", "/api/reset", {})
    assert int(response.getheader("Retry-After")) >= 1
    ticker[0] = 61
    assert client.post("/api/reset", {})[0] == 200


def test_global_message_budget_protects_credits(start_server):
    _, new_client = start_server(message_limit=2)
    first, second = new_client(), new_client()
    assert first.post("/api/message", {"customer_id": "C005", "text": "hi"})[0] == 200
    assert second.post("/api/message", {"customer_id": "C005", "text": "hi"})[0] == 200
    assert first.post("/api/message", {"customer_id": "C005", "text": "hi"})[0] == 429


def test_forwarded_ip_is_used_only_behind_a_trusted_proxy(start_server):
    _, new_client = start_server(ip_limit=1, trust_proxy=True)
    client = new_client()
    assert client.post("/api/reset", {}, headers={"X-Forwarded-For": "9.9.9.9, 1.1.1.1"})[0] == 200
    assert client.post("/api/reset", {}, headers={"X-Forwarded-For": "9.9.9.9, 2.2.2.2"})[0] == 200
    assert client.post("/api/reset", {}, headers={"X-Forwarded-For": "9.9.9.9, 2.2.2.2"})[0] == 429

    _, untrusted = start_server(ip_limit=1)
    other = untrusted()
    assert other.post("/api/reset", {}, headers={"X-Forwarded-For": "1.1.1.1"})[0] == 200
    assert other.post("/api/reset", {}, headers={"X-Forwarded-For": "2.2.2.2"})[0] == 429


def test_session_cap_evicts_the_least_recently_used(make_app, ticker):
    sessions = make_app(session_limit=3).sessions
    ids = []
    for moment in range(4):
        ticker[0] = float(moment)
        ids.append(sessions.get(None)[0])
    assert len(sessions) == 3
    ticker[0] = 10.0
    assert sessions.get(ids[0])[0] != ids[0]
    assert sessions.get(ids[3])[0] == ids[3]


def test_idle_sessions_expire(make_app, ticker):
    sessions = make_app().sessions
    sid, _ = sessions.get(None)
    ticker[0] = 7000.0
    assert sessions.get(sid)[0] == sid
    ticker[0] = 14201.0
    assert sessions.get(sid)[0] != sid


def test_state_exposes_sie_events_newest_first(web, sie):
    _, client, _ = web
    sie.events.extend([{"ts": 1, "op": "encode", "model": "m", "items": 2, "cached": 0, "ms": 1.0},
                       {"ts": 2, "op": "score", "model": "m", "items": 3, "cached": 3, "ms": 0.5}])
    assert [e["ts"] for e in client.state()["sie"]] == [2, 1]


def test_message_entries_carry_trace_and_guard_status(web):
    _, client, _ = web
    _, result = client.post("/api/message", {"customer_id": "C005", "text": "Habari za asubuhi", "source": "voice"})
    entry = result["entry"]
    assert entry["source"] == "voice" and entry["guard_ok"] is True
    assert entry["trace"] and entry["customer_name"] == "Amina Kioski"


def photo_payload(customer_id="C005", fmt="PNG", raw=None):
    if raw is None:
        buffer = io.BytesIO()
        Image.new("RGB", (80, 60), "white").save(buffer, format=fmt)
        raw = buffer.getvalue()
    return {"customer_id": customer_id, "image": base64.b64encode(raw).decode("ascii")}


def test_photo_is_read_by_sie_and_handled_like_a_message(web, sie):
    _, client, _ = web
    status, result = client.post("/api/photo", photo_payload())
    assert status == 200
    entry = result["entry"]
    assert entry["source"] == "photo" and entry["text"] == "Unga jogoo 2kg - 3\nOmo 1kg - 2"
    assert ("read_image", 1) in sie.calls
    assert entry["guard_ok"] is True


def test_photo_accepts_a_data_url(web):
    _, client, _ = web
    body = photo_payload()
    body["image"] = "data:image/png;base64," + body["image"]
    assert client.post("/api/photo", body)[0] == 200


@pytest.mark.parametrize(
    "body",
    [
        {"customer_id": "C005"},
        {"customer_id": "C005", "image": "!!!not base64!!!"},
        {"customer_id": "C005", "image": base64.b64encode(b"just text").decode()},
        {"customer_id": "C005", "image": ""},
    ],
)
def test_photo_rejects_bad_images(web, body):
    _, client, _ = web
    status, payload = client.post("/api/photo", body)
    assert status == 400 and "error" in payload


def test_photo_rejects_unknown_customer_before_spending_credits(web, sie):
    _, client, _ = web
    status, _ = client.post("/api/photo", photo_payload(customer_id="NOPE"))
    assert status == 400
    assert ("read_image", 1) not in sie.calls


def test_oversized_photo_is_rejected(web):
    _, client, _ = web
    huge = base64.b64encode(b"0" * (4 * 1024 * 1024 + 1)).decode("ascii")
    assert client.post("/api/photo", {"customer_id": "C005", "image": huge})[0] == 400


def test_photo_route_is_disabled_without_a_reader(start_server):
    _, new_client = start_server(reader=False)
    status, payload = new_client().post("/api/photo", photo_payload())
    assert status == 400 and "not enabled" in payload["error"]


def test_photo_ocr_failure_returns_502_without_a_traceback(web, sie):
    _, client, _ = web

    def broken(model, image):
        raise RuntimeError("upstream exploded")

    sie.read_image = broken
    status, payload = client.post("/api/photo", photo_payload())
    assert status == 502 and "try again" in payload["error"]
    assert "exploded" not in payload["error"]


def test_photo_counts_against_the_global_budget(start_server):
    _, new_client = start_server(message_limit=1)
    client = new_client()
    assert client.post("/api/photo", photo_payload())[0] == 200
    assert client.post("/api/photo", photo_payload())[0] == 429
