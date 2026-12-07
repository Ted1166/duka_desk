from .agent import Agent
from .catalog import Catalog
from .config import Settings
from .extract import Extractor
from .ledger import Ledger
from .matcher import Matcher
from .safety import ContentGuard


def build_agent(settings: Settings, sie, matcher: Matcher | None = None) -> tuple[Agent, Ledger, Catalog]:
    catalog = Catalog.load(settings.catalog_path)
    ledger = Ledger.load(catalog, settings.customers_path, settings.invoices_path)
    matcher = matcher or Matcher(sie, catalog, settings, normalise=True)
    extractor = Extractor(sie, settings)
    guard = None
    if settings.content_guard in ('1', 'en'):
        languages = frozenset({'en'}) if settings.content_guard == 'en' else None
        guard = ContentGuard(sie, settings.guard_model, languages=languages)
    return Agent(matcher, extractor, ledger, catalog, settings, guard), ledger, catalog
