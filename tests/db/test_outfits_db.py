"""Zamówienie z kompletem sprawdzane w bazie: odpis pozycji, suma i stan każdej części."""

import json

import pytest

from jersa.clients.commerce import SHIPPING_METHODS, checkout_body
from jersa.db.orders import get_order
from jersa.db.products import read_stock

pytestmark = pytest.mark.regression


def _order_outfit(shop, db, outfit, sizes, quantity):
    """Kładzie komplet do koszyka i składa zamówienie przez kasę (Kurier DPD przelew)."""
    added = shop.add_outfit(outfit.slug, outfit.part_sizes(*sizes), quantity=quantity)
    assert added.status_code == 200, added.text
    created = shop.checkout_order(checkout_body(shippingMethodId="kurier-dpd"))
    assert created.status_code == 200, created.text
    assert set(created.json()["order"]) == {"id", "publicToken"}
    row = get_order(db, created.json()["order"]["id"])
    assert row is not None, "zamówienie z odpowiedzi API nie istnieje w bazie"
    return row


def test_outfit_order_line_and_total(db, shop, make_product, make_outfit):
    """D-OUT-01: komplet to jedna pozycja zamówienia: rozmiar „set”, cena sztuki = suma cen
    części, części z rozmiarami; suma zamówienia = cena kompletu + dostawa (poniżej progu
    darmowej dostawy)."""
    dress, jacket = make_product(amount=300, promo_percent=20), make_product(amount=200)
    outfit = make_outfit(parts=[dress, jacket])

    row = _order_outfit(shop, db, outfit, ("36", "38"), quantity=1)

    assert json.loads(row["linesJson"]) == [
        {
            "productSlug": outfit.slug,
            "size": "set",
            "quantity": 1,
            "customFit": False,
            "sizeSurcharge": 0,
            "unitAmount": 440,
            "outfitName": outfit.name,
            "outfitImageSrc": outfit.image_src,
            "parts": [
                {"productSlug": dress.slug, "name": dress.name, "size": "36", "unitAmount": 240},
                {"productSlug": jacket.slug, "name": jacket.name, "size": "38", "unitAmount": 200},
            ],
        }
    ]
    assert row["total"] == 440 + SHIPPING_METHODS["kurier-dpd"]


def test_outfit_order_takes_stock_of_each_part(db, shop, outfit):
    """D-OUT-02: zamówienie kompletu zdejmuje stan rozmiaru każdej części o ilość kompletu."""
    first, second = outfit.parts
    _order_outfit(shop, db, outfit, ("36", "38"), quantity=2)

    assert read_stock(db, first.slug) == {**first.stock, "36": first.stock["36"] - 2}
    assert read_stock(db, second.slug) == {**second.stock, "38": second.stock["38"] - 2}


def test_canceled_outfit_order_returns_stock_of_each_part(db, shop, outfit):
    """D-OUT-03: anulowana płatność zamówienia z kompletem oddaje stan każdej części."""
    row = _order_outfit(shop, db, outfit, ("36", "38"), quantity=1)
    assert shop.notify(row["id"], "CANCELED").status_code == 200

    assert get_order(db, row["id"])["status"] == "cancelled"
    for part in outfit.parts:
        assert read_stock(db, part.slug) == part.stock
