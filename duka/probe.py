import sys

from .catalog import Catalog
from .config import load_settings
from .matcher import Matcher
from .sie import SIE


def main() -> None:
    settings = load_settings()
    catalog = Catalog.load(settings.catalog_path)
    matcher = Matcher(SIE(settings), catalog, settings)
    for query in sys.argv[1:]:
        for rerank, instruction in ((False, None), (True, None), (True, settings.rerank_instruction)):
            match = matcher.match(query, rerank=rerank, instruction=instruction)
            label = "dense    " if not rerank else ("rerank+ins" if instruction else "rerank    ")
            print(f"{query!r} {label} -> {match.name} ({match.confidence:.2f})")
            for candidate in match.candidates[:3]:
                print(f"    {candidate.score:8.4f}  {catalog[candidate.sku].name}")


if __name__ == "__main__":
    main()
