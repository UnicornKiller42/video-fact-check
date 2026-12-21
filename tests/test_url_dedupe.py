"""Search results that point at the same page are fetched once."""

from vfc.search import dedupe_results, normalize_url


def test_http_and_https_are_the_same_page():
    assert normalize_url("http://example.com/a") == normalize_url("https://example.com/a/")
    assert normalize_url("https://example.com:443/a") == normalize_url("http://example.com:80/a")


def test_tracking_parameters_are_ignored():
    plain = normalize_url("https://example.com/a?id=7")
    assert normalize_url("https://example.com/a?utm_source=x&id=7&UTM_Medium=y") == plain
    assert normalize_url("https://example.com/a?id=7&fbclid=abc&gclid=def") == plain
    assert normalize_url("https://example.com/a?utm_campaign=z") == normalize_url(
        "https://example.com/a"
    )


def test_other_query_parameters_still_count():
    assert normalize_url("https://example.com/a?id=7") != normalize_url("https://example.com/a?id=8")
    assert normalize_url("https://example.com/a?page=2&utm_source=x") != normalize_url(
        "https://example.com/a"
    )
    # A name that only contains "utm" is not a tracking parameter.
    assert normalize_url("https://example.com/a?xutm_source=1") != normalize_url(
        "https://example.com/a"
    )


def test_dedupe_keeps_one_copy_and_prefers_https():
    results = [
        {"url": "http://example.com/story?utm_source=feed", "title": "first"},
        {"url": "https://example.org/other", "title": "other"},
        {"url": "https://example.com/story/", "title": "secure"},
        {"url": "https://example.com/story?fbclid=1", "title": "again"},
    ]
    kept = dedupe_results(results, limit=5)
    assert [item["title"] for item in kept] == ["secure", "other"]


def test_dedupe_limit_counts_distinct_pages():
    results = [
        {"url": "http://a.example/x", "title": "a"},
        {"url": "https://a.example/x?utm_medium=y", "title": "a again"},
        {"url": "https://b.example/", "title": "b"},
        {"url": "https://c.example/", "title": "c"},
    ]
    kept = dedupe_results(results, limit=2)
    assert [item["title"] for item in kept] == ["a again", "b"]


def test_query_parameter_order_does_not_matter():
    assert normalize_url("https://example.com/a?id=7&lang=en") == normalize_url(
        "https://example.com/a?lang=en&id=7"
    )
    assert normalize_url("https://example.com/a?lang=en&utm_source=x&id=7#top") == normalize_url(
        "https://example.com/a?id=7&lang=en"
    )
    # Repeated names keep their order: ?tag=a&tag=b may be another list.
    assert normalize_url("https://example.com/a?tag=a&tag=b") != normalize_url(
        "https://example.com/a?tag=b&tag=a"
    )


def test_reordered_parameters_take_one_page_slot():
    results = [
        {"url": "https://example.com/story?id=7&lang=en", "title": "first"},
        {"url": "https://example.com/story?lang=en&id=7&fbclid=1#comments", "title": "again"},
        {"url": "https://example.org/other", "title": "other"},
    ]
    assert [item["title"] for item in dedupe_results(results, limit=2)] == ["first", "other"]


def test_port_is_default_only_for_its_own_scheme():
    # https on 80 or http on 443 is another server, not the default port.
    assert normalize_url("https://example.com:80/a") != normalize_url("https://example.com/a")
    assert normalize_url("http://example.com:443/a") != normalize_url("http://example.com/a")
    assert normalize_url("http://example.com:443/a") == "https://example.com:443/a"
