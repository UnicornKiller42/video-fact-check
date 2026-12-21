import pytest

import vfc.search as search_mod


# The resolver reads these as IPv4 addresses, as inet_aton does:
# 2130706433, 0x7f000001, 127.1 and 0177.0.0.1 are all 127.0.0.1.
@pytest.mark.parametrize(
    "url",
    [
        "http://2130706433/",
        "http://0x7f000001/",
        "http://127.1/",
        "http://0177.0.0.1/",
        "http://10.1/",
        "http://0xA9FEA9FE/latest/meta-data/",
        "http://2852039166./",
    ],
)
def test_shorthand_private_addresses_are_not_fetchable(url):
    assert not search_mod.is_fetchable_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://134744072/",  # 8.8.8.8
        "https://8.8.8.8/",
        "https://example.com/",
        "https://1password.com/",
        "https://web.123/",
        "https://deadbeef.example/",
    ],
)
def test_public_shorthand_addresses_and_names_stay_fetchable(url):
    assert search_mod.is_fetchable_url(url)
