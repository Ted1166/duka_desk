from .config import load_settings
from .sie import SIE


def main() -> None:
    sie = SIE(load_settings())
    for model in sorted(sie.models(), key=lambda m: m["name"]):
        print(f"{model['name']:50s} {','.join(model.get('outputs', []))}")


if __name__ == "__main__":
    main()
