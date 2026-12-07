import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

Transform = Callable[[str], str] | None


@dataclass(frozen=True)
class Sku:
    sku: str
    name: str
    unit: str
    price: int
    stock: int
    aliases: tuple[str, ...]

    def rows(self, transform: Transform = None) -> list[str]:
        texts = [self.name, *self.aliases]
        return [transform(text) for text in texts] if transform else texts

    def document(self, transform: Transform = None) -> str:
        aliases = [transform(a) for a in self.aliases] if transform else list(self.aliases)
        return f"{self.name} ({'; '.join(aliases)})"


class Catalog:
    def __init__(self, skus: list[Sku]):
        self.skus = skus
        self._by_id = {sku.sku: sku for sku in skus}

    @classmethod
    def load(cls, path: Path) -> "Catalog":
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            [
                Sku(
                    sku=item["sku"],
                    name=item["name"],
                    unit=item["unit"],
                    price=item["price"],
                    stock=item["stock"],
                    aliases=tuple(item["aliases"]),
                )
                for item in raw
            ]
        )

    def __getitem__(self, sku: str) -> Sku:
        return self._by_id[sku]

    def __len__(self) -> int:
        return len(self.skus)

    def rows(self, transform: Transform = None) -> list[tuple[str, str]]:
        return [(sku.sku, text) for sku in self.skus for text in sku.rows(transform)]
