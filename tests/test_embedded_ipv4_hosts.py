import pytest

import vfc.search as search_mod


# NAT64 (64:ff9b::/96) and IPv4-compatible (::a.b.c.d) addresses carry an
# IPv4 address in their last 32 bits, and a NAT64 gateway or dual stack
# reaches that address. They are judged by the address they carry.
@pytest.mark.parametrize(
    "url",
    [
        "http://[64:ff9b::7f00:1]/",
        "http://[64:ff9b::127.0.0.1]/",
        "http://[64:ff9b::a00:1]/",
        "http://[64:ff9b::a9fe:a9fe]/latest/meta-data/",
        "http://[::127.0.0.1]/",
        "http://[::7f00:1]/",
        "http://[::10.0.0.1]/",
        "http://[::192.168.1.1]:8080/",
    ],
)
def test_ipv6_hosts_embedding_local_addresses_are_not_fetchable(url):
    assert not search_mod.is_fetchable_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://[64:ff9b::808:808]/",
        "https://[2606:4700:4700::1111]/",
    ],
)
def test_ipv6_hosts_with_public_addresses_stay_fetchable(url):
    assert search_mod.is_fetchable_url(url)
