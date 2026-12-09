import csv
from urllib.parse import parse_qs, urlsplit

import product_growth_agent as app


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


def test_supabase_headers_respect_publishable_and_legacy_key_formats():
    publishable_headers = app._supabase_headers("sb_publishable_test")
    assert publishable_headers["apikey"] == "sb_publishable_test"
    assert "Authorization" not in publishable_headers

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
