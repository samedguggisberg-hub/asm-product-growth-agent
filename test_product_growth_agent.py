import csv
from urllib.parse import parse_qs, urlsplit

import product_growth_agent as app
import pytest


def test_build_utm_link_preserves_query_and_fragment():
    link = app.build_utm_link(
        "https://shop.example/path?ref=partner&utm_source=old#checkout",
        "linkedin",
        "organic",
        "Summer Launch",
    )

    parsed = urlsplit(link)
    query = parse_qs(parsed.query)
    assert parsed.path == "/path"
    assert parsed.fragment == "checkout"
    assert query["ref"] == ["partner"]
    assert query["utm_source"] == ["linkedin"]
    assert query["utm_medium"] == ["organic"]
    assert query["utm_campaign"] == ["summer_launch"]


def test_build_utm_link_rejects_empty_or_invalid_urls():
    assert app.build_utm_link("", "social", "organic", "launch") == ""
    assert app.build_utm_link("https://[invalid", "social", "organic", "launch") == ""
    assert app.build_utm_link("javascript:alert(1)", "social", "organic", "launch") == ""
    assert app.build_utm_link(
        "https://user:pass@example.com/path", "social", "organic", "launch"
    ) == ""


def test_build_utm_link_handles_empty_tracking_values():
    parsed = urlsplit(app.build_utm_link("https://shop.example", None, None, None))

    assert parse_qs(parsed.query) == {
        "utm_source": ["social"],
        "utm_medium": ["organic"],
        "utm_campaign": ["launch"],
    }


def test_growth_access_code_requires_exact_configured_match():
    assert app._is_valid_growth_access_code("paid-code", "paid-code")
    assert not app._is_valid_growth_access_code("wrong-code", "paid-code")
    assert not app._is_valid_growth_access_code("paid-code", "")
    assert not app._is_valid_growth_access_code("código", "paid-code")


def test_growth_access_code_accepts_individual_codes():
    assert app._is_valid_growth_access_code("buyer-two", ("buyer-one", "buyer-two"))
    assert not app._is_valid_growth_access_code("unknown", ("buyer-one", "buyer-two"))


def test_growth_access_codes_support_unique_values_and_legacy_setting(monkeypatch):
    configured = {
        "GROWTH_ACCESS_CODES": "buyer-one\nbuyer-two, buyer-three",
        "GROWTH_ACCESS_CODE": "legacy-code",
    }
    monkeypatch.setattr(app, "get_secret", lambda name, *_args: configured.get(name, ""))

    assert app.configured_growth_access_codes() == (
        "buyer-one",
        "buyer-two",
        "buyer-three",
        "legacy-code",
    )


@pytest.mark.parametrize("query_key", ["access", "unlock"])
def test_growth_query_tokens_are_removed_without_unlocking(query_key):
    for key in list(app.st.session_state.keys()):
        del app.st.session_state[key]
    app.st.query_params.clear()
    app.st.query_params[query_key] = "paid-code"
    app.st.query_params["utm_source"] = "campaign"

    app.clear_growth_access_query_params()

    assert app.st.session_state.get("asm_growth_unlocked") is not True
    assert query_key not in app.st.query_params
    assert app.st.query_params["utm_source"] == "campaign"


def test_growth_checkout_uses_product_specific_selar_url():
    assert app.SELAR_CHECKOUT_URL == "https://selar.com/growth_agent"


def test_supabase_headers_respect_publishable_and_legacy_key_formats():
    publishable_headers = app._supabase_headers("sb_publishable_test")
    assert publishable_headers["apikey"] == "sb_publishable_test"
    assert "Authorization" not in publishable_headers

    secret_headers = app._supabase_headers("sb_secret_test")
    assert secret_headers["apikey"] == "sb_secret_test"
    assert "Authorization" not in secret_headers

    legacy_key = "e" + "yJ-test"
    legacy_headers = app._supabase_headers(legacy_key)
    assert legacy_headers["Authorization"] == f"Bearer {legacy_key}"


def test_campaign_backup_writes_header_and_appends_rows(tmp_path, monkeypatch):
    backup_path = tmp_path / "campaigns.csv"
    monkeypatch.setattr(app, "GROWTH_BACKUP_PATH", str(backup_path))
    row = [
        "2026-12-09 10:00",
        "Example",
        "Ghana",
        "linkedin",
        "https://example.com",
        "A hook, with commas",
    ]

    assert app.save_growth_campaign_backup(row)
    assert app.save_growth_campaign_backup(row)
    with backup_path.open(encoding="utf-8", newline="") as backup:
        assert list(csv.reader(backup)) == [app.GROWTH_HEADERS, row, row]
