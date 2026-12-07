import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    embed_model: str
    rerank_model: str
    rerank_instruction: str
    extract_model: str
    ner_min_score: float
    top_k: int
    accept_threshold: float
    size_penalty: float
    ocr_model: str
    content_guard: str
    guard_model: str
    approval_seconds: int
    dense_temperature: float
    rerank_temperature: float
    cache_dir: Path
    trace_path: Path
    catalog_path: Path
    customers_path: Path
    invoices_path: Path
    test_set_path: Path
    holdout_path: Path
    extraction_path: Path
    reports_dir: Path


def load_settings() -> Settings:
    _load_env_file(ROOT / ".env")
    return Settings(
        api_key=os.environ.get("SIE_API_KEY", ""),
        base_url=os.environ.get("SIE_BASE_URL", "https://api.superlinked.com"),
        embed_model=os.environ.get("SIE_EMBED_MODEL", "BAAI/bge-m3"),
        rerank_model=os.environ.get("SIE_RERANK_MODEL", "Qwen/Qwen3-Reranker-4B"),
        extract_model=os.environ.get("SIE_EXTRACT_MODEL", "urchade/gliner_multi-v2.1"),
        ner_min_score=float(os.environ.get("NER_MIN_SCORE", "0.3")),
        rerank_instruction=os.environ.get(
            "RERANK_INSTRUCTION",
            "Given a shop owner's message naming a product, find the catalog item with the same brand, product type and pack size",
        ),
        top_k=int(os.environ.get("MATCH_TOP_K", "6")),
        approval_seconds=int(os.environ.get("APPROVAL_SECONDS", "60")),
        size_penalty=float(os.environ.get("SIZE_PENALTY", "0.03")),
        content_guard=os.environ.get("CONTENT_GUARD", "0"),
        guard_model=os.environ.get("SIE_GUARD_MODEL", "fastino/gliguard-LLMGuardrails-300M"),
        ocr_model=os.environ.get("SIE_OCR_MODEL", "lightonai/LightOnOCR-3-4B"),
        accept_threshold=float(os.environ.get("MATCH_ACCEPT_THRESHOLD", "0.8247")),
        dense_temperature=float(os.environ.get("DENSE_TEMPERATURE", "0.03")),
        rerank_temperature=float(os.environ.get("RERANK_TEMPERATURE", "0.1")),
        cache_dir=ROOT / ".cache" / "sie",
        trace_path=ROOT / "reports" / "trace.jsonl",
        catalog_path=ROOT / "data" / "catalog.json",
        customers_path=ROOT / "data" / "customers.json",
        invoices_path=ROOT / "data" / "invoices.json",
        test_set_path=ROOT / "data" / "test_set.jsonl",
        holdout_path=ROOT / "data" / "holdout.jsonl",
        extraction_path=ROOT / "data" / "extraction_set.jsonl",
        reports_dir=ROOT / "reports",
    )
