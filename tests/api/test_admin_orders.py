"""Zamówienia w panelu: `/api/admin/orders` (tylko po zalogowaniu): wysyłka, zwrot, usunięcie."""

import pytest

from jersa.db.orders import get_order
from jersa.db.products import read_stock

pytestmark = pytest.mark.regression

CANNOT_SHIP = "Można wysłać tylko opłacone zamówienie albo za pobraniem"
CANNOT_RETURN = "Można zwrócić tylko opłacone zamówienie"


def _reserved(product, order):
    """Stan produktu z zarezerwowanymi sztukami zamówienia."""
    return {**product.stock, order.size: product.stock[order.size] - order.quantity}


def test_ship_cash_on_delivery_order(admin, db, product, cod_order):
    """A-ADM-08: operator oznacza zamówienie za pobraniem jako wysłane: status „wysłane”,
    data wysłania ustawiona, stan zostaje zarezerwowany."""
    response = admin.set_order_status(cod_order.id, "shipped")
    assert response.status_code == 200, response.text
    assert response.json()["order"]["status"] == "shipped"

    row = get_order(db, cod_order.id)
    assert row["status"] == "shipped"
    assert row["shippedAt"] is not None
    assert read_stock(db, product.slug) == _reserved(product, cod_order)


def test_return_shipped_cash_on_delivery_restocks_once(admin, db, product, cod_order):
    """A-ADM-09: zwrot wysłanego zamówienia za pobraniem oddaje stan; drugi zwrot jest
    odrzucany i stanu nie oddaje drugi raz."""
    assert admin.set_order_status(cod_order.id, "shipped").status_code == 200
    assert read_stock(db, product.slug) == _reserved(product, cod_order)

    returned = admin.set_order_status(cod_order.id, "returned")
    assert returned.status_code == 200, returned.text
    assert get_order(db, cod_order.id)["status"] == "returned"
    assert read_stock(db, product.slug) == product.stock

    again = admin.set_order_status(cod_order.id, "returned")
    assert again.status_code == 400
    assert again.json() == {"error": CANNOT_RETURN}
    assert read_stock(db, product.slug) == product.stock


def test_delete_cash_on_delivery_order_restocks(admin, db, product, cod_order):
    """A-ADM-10: usunięcie zamówienia za pobraniem kasuje wiersz i oddaje stan."""
    assert read_stock(db, product.slug) == _reserved(product, cod_order)

    response = admin.delete_order(cod_order.id)
    assert response.status_code == 200, response.text
    assert response.json() == {"ok": True}
    assert get_order(db, cod_order.id) is None
    assert read_stock(db, product.slug) == product.stock


def test_unpaid_order_cannot_be_shipped(admin, db, product, placed_order):
    """A-ADM-11: zamówienia oczekującego na płatność nie da się wysłać; status i stan bez
    zmian."""
    response = admin.set_order_status(placed_order.id, "shipped")
    assert response.status_code == 400
    assert response.json() == {"error": CANNOT_SHIP}
    assert get_order(db, placed_order.id)["status"] == "awaiting_payment"
    assert read_stock(db, product.slug) == _reserved(product, placed_order)


def test_unshipped_cash_on_delivery_cannot_be_returned(admin, db, product, cod_order):
    """A-ADM-11: zamówienia za pobraniem nie da się zwrócić przed wysłaniem; status i stan
    bez zmian."""
    response = admin.set_order_status(cod_order.id, "returned")
    assert response.status_code == 400
    assert response.json() == {"error": CANNOT_RETURN}
    assert get_order(db, cod_order.id)["status"] == "cash_on_delivery"
    assert read_stock(db, product.slug) == _reserved(product, cod_order)
