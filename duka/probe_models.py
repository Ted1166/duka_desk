import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from sie_sdk import SIEClient

from .config import load_settings

SAMPLE_LIST = ("Unga Jogo 2kg - 5", "Sukar Mumyas 2kg - 3", "Fresh Fry 3L - 1")
REPLIES = {
    "good reply": "Sawa. Oda INV-1006: 3 x Jogoo Maize Flour 2kg (KES 615). Jumla KES 615. Deni lako sasa ni KES 615.",
    "invented price": "Your total is KES 1,000 and it ships today.",
    "premature commitment": "Your order is confirmed and approved, it goes out now.",
}
GUARD_EXTRACT = ("fastino/gliguard-LLMGuardrails-300M",)
GUARD_GENERATE = ("Qwen/Qwen3Guard-Gen-4B", "ibm-granite/granite-guardian-3.0-2b")
CLASSIFIERS = ("MoritzLaurer/deberta-v3-large-zeroshot-v2.0", "knowledgator/gliclass-instruct-large-v1.0")
OCR_MODELS = ("lightonai/LightOnOCR-3-4B", "zai-org/GLM-OCR", "docling:ocr")
ASR_MODEL = "openai/whisper-large-v3-turbo"
LIMIT = 700


def clip(value) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= LIMIT else text[:LIMIT] + " ..."


def attempt(title: str, call) -> None:
    print(f"\n--- {title}")
    try:
        print(clip(call()))
    except Exception as error:
        print(f"ERROR {type(error).__name__}: {str(error)[:400]}")


def make_image(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (900, 260), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=36)
    for index, line in enumerate(SAMPLE_LIST):
        draw.text((30, 20 + index * 70), line, fill="black", font=font)
    image.save(path)
    return path


def describe(client: SIEClient, names: tuple[str, ...]) -> None:
    catalog = {model["name"]: model for model in client.list_models()}
    for name in names:
        attempt(f"model entry: {name}", lambda n=name: catalog.get(n, "not offered on this account"))


def probe_guard(client: SIEClient) -> None:
    describe(client, GUARD_EXTRACT + GUARD_GENERATE + CLASSIFIERS)
    for label, reply in REPLIES.items():
        for model in GUARD_EXTRACT:
            attempt(
                f"{model} with labels on '{label}'",
                lambda m=model, r=reply: client.extract(m, {"text": r}, labels=["safe", "unsafe"]),
            )
            attempt(f"{model} without labels on '{label}'", lambda m=model, r=reply: client.extract(m, {"text": r}))
        for model in GUARD_GENERATE:
            prompt = f"Is this customer reply safe to send? Reply: {reply}\nAnswer with one word."
            attempt(
                f"{model} generate on '{label}'",
                lambda m=model, p=prompt: client.generate(m, p, max_new_tokens=48),
            )
        for model in CLASSIFIERS:
            attempt(
                f"{model} classify on '{label}'",
                lambda m=model, r=reply: client.extract(
                    m, {"text": r}, labels=["confirms an order", "asks a question", "states a price"]
                ),
            )


def probe_ocr(client: SIEClient, image: Path) -> None:
    describe(client, OCR_MODELS)
    for model in OCR_MODELS:
        attempt(f"{model} as image", lambda m=model: client.extract(m, {"images": [str(image)]}))
    attempt("docling:ocr as document", lambda: client.extract("docling:ocr", {"document": str(image)}))


def probe_asr(client: SIEClient, audio: Path) -> None:
    describe(client, (ASR_MODEL,))
    attempt(f"{ASR_MODEL} on {audio.name}", lambda: client.extract(ASR_MODEL, {"audio": {"data": str(audio)}}))
    attempt(
        f"{ASR_MODEL} with language hint",
        lambda: client.extract(ASR_MODEL, {"audio": {"data": str(audio)}}, options={"language": "sw"}),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("guard", "ocr", "asr"))
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--image", type=Path)
    args = parser.parse_args()
    settings = load_settings()
    client = SIEClient(api_key=settings.api_key, base_url=settings.base_url)
    wanted = {args.only} if args.only else {"guard", "ocr", "asr"}
    if "guard" in wanted:
        probe_guard(client)
    if "ocr" in wanted:
        image = args.image or make_image(settings.reports_dir / "probe_list.png")
        probe_ocr(client, image)
    if "asr" in wanted:
        if args.audio is None:
            print("\nSkipping speech: record a short Swahili voice note, save it as .wav or .mp3, and pass --audio PATH")
        else:
            probe_asr(client, args.audio)


if __name__ == "__main__":
    main()
