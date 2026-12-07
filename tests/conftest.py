import pytest

from duka.catalog import Catalog
from duka.config import load_settings
from duka.ledger import Ledger
from duka.matcher import Candidate, Match, Matcher

from .fakes import FakeSIE


@pytest.fixture(scope="session")
def settings():
    return load_settings()


@pytest.fixture(scope="session")
def catalog(settings):
    return Catalog.load(settings.catalog_path)


@pytest.fixture()
def sie():
    return FakeSIE()


@pytest.fixture()
def matcher(sie, catalog, settings):
    return Matcher(sie, catalog, settings)


@pytest.fixture()
def ledger(catalog, settings):
    return Ledger.load(catalog, settings.customers_path, settings.invoices_path)


@pytest.fixture()
def make_match(catalog):
    def build(query, sku, confidence, alternatives=()):
        candidates = (Candidate(sku, confidence), *(Candidate(s, confidence / 2) for s in alternatives))
        return Match(query, sku, catalog[sku].name, confidence, False, candidates)

    return build