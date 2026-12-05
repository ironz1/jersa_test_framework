"""Komplet jako jedna pozycja koszyka: dodanie, łączenie linii, odrzucenia i przechowalnia."""

import pytest

from jersa.clients.commerce import MADE_TO_MEASURE
from jersa.db.outfits import set_outfit_hidden
from jersa.db.products import set_hidden

pytestmark = pytest.mark.regression


def _lines(response):
    assert response.status_code == 200, response.text
    return response.json()["lines"]


def test_outfit_is_one_cart_line(shop, make_product, make_outfit):
    """A-OUT-01: komplet to jedna pozycja: slug kompletu, rozmiar „set”, bez produktu, a każda
    część ma swój rozmiar i cenę sztuki po promocji."""
    dress, jacket = make_product(amount=300, promo_percent=20), make_product(amount=200)
    outfit = make_outfit(parts=[dress, jacket])

    lines = _lines(shop.add_outfit(outfit.slug, outfit.part_sizes("36", "38")))

    assert len(lines) == 1
    line = lines[0]
    assert {key: line[key] for key in ("productSlug", "size", "quantity", "product")} == {
        "productSlug": outfit.slug,
        "size": "set",
        "quantity": 1,
        "product": None,
    }
    assert line["outfitSlug"] == outfit.slug
    assert line["outfitName"] == outfit.name
    assert line["outfitImageSrc"] == outfit.image_src
    assert line["parts"] == [
        {"productSlug": dress.slug, "name": dress.name, "size": "36", "unitAmount": 240},
        {"productSlug": jacket.slug, "name": jacket.name, "size": "38", "unitAmount": 200},
    ]


def test_same_outfit_and_sizes_increase_quantity(shop, outfit):
    """A-OUT-02: ten sam komplet w tych samych rozmiarach podbija ilość jednej pozycji."""
    shop.add_outfit(outfit.slug, outfit.part_sizes("36", "38"))
    lines = _lines(shop.add_outfit(outfit.slug, outfit.part_sizes("36", "38"), quantity=2))
    assert len(lines) == 1
    assert lines[0]["quantity"] == 3


def test_other_sizes_make_second_line(shop, outfit):
    """A-OUT-03: ten sam komplet w innych rozmiarach to druga pozycja."""
    shop.add_outfit(outfit.slug, outfit.part_sizes("36", "38"))
    lines = _lines(shop.add_outfit(outfit.slug, outfit.part_sizes("38", "38")))
    assert len(lines) == 2
    assert [[part["size"] for part in line["parts"]] for line in lines] == [
        ["36", "38"],
        ["38", "38"],
    ]


def test_three_part_outfit(shop, make_product, make_outfit):
    """A-OUT-04: komplet z trzech części to też jedna pozycja z trzema częściami."""
    outfit = make_outfit(parts=[make_product(), make_product(), make_product()])
    lines = _lines(shop.add_outfit(outfit.slug, outfit.part_sizes("36", "36", "38")))
    assert len(lines) == 1
    assert [part["productSlug"] for part in lines[0]["parts"]] == [p.slug for p in outfit.parts]


def _unknown_slug(db, outfit):
    return "test-nie-ma-takiego", outfit.part_sizes("36", "36")


def _hidden_outfit(db, outfit):
    set_outfit_hidden(db, outfit.slug, True)
    return outfit.slug, outfit.part_sizes("36", "36")


def _hidden_part(db, outfit):
    set_hidden(db, outfit.parts[1].slug, True)
    return outfit.slug, outfit.part_sizes("36", "36")


def _one_part(db, outfit):
    return outfit.slug, outfit.part_sizes("36", "36")[:1]


def _swapped_parts(db, outfit):
    return outfit.slug, outfit.part_sizes("36", "36")[::-1]


def _size_outside_product(db, outfit):
    return outfit.slug, outfit.part_sizes("36", "44")


def _made_to_measure(db, outfit):
    return outfit.slug, outfit.part_sizes(MADE_TO_MEASURE, "36")


@pytest.mark.parametrize(
    ("arrange", "error"),
    [
        pytest.param(_unknown_slug, "Nie znaleziono kompletu", id="nieznany-slug"),
        pytest.param(_hidden_outfit, "Nie znaleziono kompletu", id="ukryty-komplet"),
        pytest.param(_hidden_part, "Nie znaleziono kompletu", id="ukryta-czesc"),
        pytest.param(_one_part, "Nieprawidłowy komplet", id="za-malo-czesci"),
        pytest.param(_swapped_parts, "Nieprawidłowy komplet", id="inna-kolejnosc"),
        pytest.param(_size_outside_product, "Nieprawidłowy rozmiar", id="rozmiar-spoza-listy"),
        pytest.param(_made_to_measure, "Nieprawidłowy rozmiar", id="szycie-na-miare"),
    ],
)
def test_invalid_outfit_is_rejected(db, shop, outfit, arrange, error):
    """A-OUT-05: zły komplet jest odrzucany z komunikatem, a koszyk zostaje pusty."""
    slug, parts = arrange(db, outfit)
    response = shop.add_outfit(slug, parts)
    assert response.status_code == 400
    assert response.json() == {"error": error}
    assert _lines(shop.cart()) == []


def test_outfit_over_part_stock_is_rejected(shop, make_product, make_outfit):
    """A-OUT-06: za mało sztuk jednej części: „Brak stanu: NAZWA ROZMIAR”, także gdy brak
    wychodzi dopiero przy podbiciu ilości istniejącej pozycji."""
    scarce = make_product(stock={"36": 1, "38": 5})
    outfit = make_outfit(parts=[make_product(), scarce])
    expected = {"error": f"Brak stanu: {scarce.name} 36"}

    too_many = shop.add_outfit(outfit.slug, outfit.part_sizes("36", "36"), quantity=2)
    assert too_many.status_code == 400
    assert too_many.json() == expected

    assert len(_lines(shop.add_outfit(outfit.slug, outfit.part_sizes("36", "36")))) == 1
    again = shop.add_outfit(outfit.slug, outfit.part_sizes("36", "36"))
    assert again.status_code == 400
    assert again.json() == expected
    assert [line["quantity"] for line in _lines(shop.cart())] == [1]


def test_outfit_in_wishlist(shop, outfit):
    """A-OUT-07: widoczny komplet trafia do przechowalni: jego slug jest w `slugs`, a w `products`
    go nie ma, bo to nie produkt."""
    response = shop.add_wish(outfit.slug)
    assert response.status_code == 200, response.text
    body = shop.wishlist().json()
    assert body["slugs"] == [outfit.slug]
    assert body["products"] == []
