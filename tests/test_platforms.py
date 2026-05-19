from vrcmtg_collector.platforms import detect_platform, is_allowed_external_url


def test_excluded_domains_are_rejected():
    assert not is_allowed_external_url("https://vrcmtg.jp/creators2026")
    assert not is_allowed_external_url("https://skeb.jp/@example")
    assert not is_allowed_external_url("https://www.udx.jp/")


def test_allowed_external_urls_are_accepted():
    assert is_allowed_external_url("https://x.com/example")
    assert is_allowed_external_url("https://example.booth.pm/")


def test_x_account_detection_normalizes_twitter_domains():
    assert detect_platform("https://twitter.com/example") == ("x", "example")
    assert detect_platform("https://x.com/example/status/123") == ("x", "example")
