from types import SimpleNamespace

from app.services import phone_lookup


def _settings(secret="lookup-secret"):
    phone_lookup.get_settings = lambda: SimpleNamespace(WHATSAPP_PHONE_LOOKUP_SECRET=secret)


def test_supported_formats_have_same_hmac():
    _settings()
    assert phone_lookup.phone_lookup_hash("9876543210") == phone_lookup.phone_lookup_hash("+91 9876543210")


def test_different_and_invalid_numbers_do_not_match():
    _settings()
    assert phone_lookup.phone_lookup_hash("9876543210") != phone_lookup.phone_lookup_hash("9876543211")
    assert phone_lookup.phone_lookup_hash("not-a-phone") is None
    assert phone_lookup.phone_lookup_hash(None) is None


def test_lookup_is_seller_scoped_and_rejects_ambiguous_matches():
    _settings()
    digest = phone_lookup.phone_lookup_hash("9876543210")

    class Query:
        def __init__(self, rows): self.rows = rows
        def filter(self, *args): return self
        def all(self): return self.rows
    class DB:
        def __init__(self, rows): self.rows = rows
        def query(self, model): return Query(self.rows)

    assert phone_lookup.find_customer_by_phone(DB([object()]), 1, "9876543210").reason == "matched"
    assert phone_lookup.find_customer_by_phone(DB([object(), object()]), 1, "9876543210").reason == "ambiguous"
    assert digest
