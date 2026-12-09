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
