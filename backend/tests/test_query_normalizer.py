import pytest

from app.parsers.query_normalizer import detect_category_from_query, expand_query, normalize_query


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Кросовки  Nike! ", "кроссовки nike"),
        ("шины 205 55 r16", "шины 205/55 R16"),
        ("205/55r16", "205/55 R16"),
        ("205/55 r16", "205/55 R16"),
        ("ibys", "шины"),
        ("htpbyf", "резина"),
        ("футболка муж", "мужская футболка"),
        ("футболка мужская", "футболка мужская"),
    ],
)
def test_normalize_query(raw, expected):
    assert normalize_query(raw) == expected


@pytest.mark.parametrize("name", ["hp", "lg", "msi", "ssd", "dell", "xxl"])
def test_latin_names_are_not_converted_to_cyrillic(name):
    assert normalize_query(name) == name


@pytest.mark.parametrize(
    ("query", "category"),
    [
        ("шины 205/55 R16", "tires"),
        ("зимние шины", "tires"),
        ("автошины", "tires"),
        ("нотбук lenovo", "office"),
        ("лазерный принтер", "office"),
        ("куртка зимняя", "clothes"),
        ("стиральная машина", None),
        ("кувшин", None),
    ],
)
def test_detect_category(query, category):
    assert detect_category_from_query(query) == category


def test_expand_query_adds_synonyms_and_keeps_original_first():
    variants = expand_query("резина 205 55 r16", "tires")
    assert variants[0] == "резина 205/55 R16"
    assert "шины 205/55 R16" in variants
    assert len(variants) == len(set(variants)) <= 10


def test_expand_query_does_not_mangle_words():
    assert not any("мужскаяс" in v for v in expand_query("мужские кроссовки", "clothes"))
    assert "футболка мужская" in expand_query("футболка мужская", "clothes")
