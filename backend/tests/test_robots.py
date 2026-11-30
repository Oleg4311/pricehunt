import pytest

from app.parsers.robots import RobotsRules

TEXT = """
User-agent: other
Disallow: /

User-agent: *
Crawl-delay: 5
Disallow: /search*text=
Disallow: /*.json$
Disallow: /cart   # comment
Allow: /cart/public
"""


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        ("/", True),
        ("/search?lr=213&text=a", False),
        ("/search?q=a", True),
        ("/data/items.json", False),
        ("/data/items.json?page=2", True),
        ("/cart", False),
        ("/cart/public/1", True),
    ],
)
def test_wildcards_and_longest_match(path, allowed):
    assert RobotsRules(TEXT, "PriceHunt").allows(f"https://shop.example.com{path}") is allowed


def test_own_group_replaces_the_default_one():
    rules = RobotsRules(TEXT + "\nUser-agent: pricehunt\nDisallow: /only-this\n", "PriceHunt")
    assert rules.allows("https://shop.example.com/cart")
    assert not rules.allows("https://shop.example.com/only-this")


def test_crawl_delay_and_empty_file():
    assert RobotsRules(TEXT, "PriceHunt").crawl_delay == 5
    assert RobotsRules("", "PriceHunt").allows("https://shop.example.com/search")
