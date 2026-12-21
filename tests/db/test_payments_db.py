"""Płatność i wygasanie zamówienia sprawdzane w bazie: status i stan magazynowy."""

import pytest

from jersa.clients.commerce import checkout_body
from jersa.db.orders import backdate_expiry, get_order
from jersa.db.products import read_stock

pytestmark = pytest.mark.regression


def test_completed_payment_marks_order_paid(db, shop, product, placed_order):
    """D-PAY-01: udana płatność ustawia status „paid” i nie zmienia stanu."""
    assert shop.notify(placed_order.id, "COMPLETED").status_code == 200

    assert get_order(db, placed_order.id)["status"] == "paid"
    stock = read_stock(db, product.slug)
    assert stock["36"] == product.stock["36"] - placed_order.quantity
    assert stock["38"] == product.stock["38"]


def test_canceled_payment_returns_stock(db, shop, product, placed_order):
    """D-PAY-02: anulowana płatność ustawia status „cancelled” i zwraca stan."""
    assert read_stock(db, product.slug)["36"] == product.stock["36"] - placed_order.quantity
    assert shop.notify(placed_order.id, "CANCELED").status_code == 200

    assert get_order(db, placed_order.id)["status"] == "cancelled"
    assert read_stock(db, product.slug) == product.stock


def test_expired_order_is_cancelled_and_restocked(db, shop, product, placed_order):
    """D-EXP-01: zamówienie po terminie zostaje anulowane, a stan wraca."""
    backdate_expiry(db, placed_order.id)
    started = shop.start_payment(placed_order.id)
    assert started.status_code == 200
    assert started.json() == {"ok": False, "reason": "unavailable"}

    assert get_order(db, placed_order.id)["status"] == "cancelled"
    assert read_stock(db, product.slug) == product.stock


def test_canceled_after_paid_keeps_order_paid(db, shop, product, placed_order):
    """D-PAY-03: anulowanie po udanej płatności nie zmienia statusu ani stanu."""
    assert shop.notify(placed_order.id, "COMPLETED").status_code == 200
    stock_after_payment = read_stock(db, product.slug)
    late = shop.notify(placed_order.id, "CANCELED")
    assert late.status_code == 200
    assert late.json() == {"ok": True, "duplicate": True}

    assert get_order(db, placed_order.id)["status"] == "paid"
    assert read_stock(db, product.slug) == stock_after_payment


def test_cash_on_delivery_order_does_not_expire(db, make_shop, product, cod_order):
    """D-EXP-02: zamówienie za pobraniem po terminie nie wygasa: status i zarezerwowany stan
    zostają, a nieopłacone zamówienie PayU po terminie obok zostaje anulowane."""
    other = make_shop()
    assert other.add_to_cart(product.slug, "38").status_code == 200
    created = other.checkout_order(checkout_body())
    assert created.status_code == 200, created.text
    payu_order_id = created.json()["order"]["id"]
    backdate_expiry(db, cod_order.id)
    backdate_expiry(db, payu_order_id)

    # Start płatności najpierw wygasza nieopłacone zamówienia sklepu. Anulowane zamówienie PayU
    # dowodzi, że wygaszanie się wykonało; bez niego test przeszedłby też bez wygaszania.
    started = other.start_payment(payu_order_id)
    assert started.json() == {"ok": False, "reason": "unavailable"}
    assert get_order(db, payu_order_id)["status"] == "cancelled"

    assert get_order(db, cod_order.id)["status"] == "cash_on_delivery"
    stock = read_stock(db, product.slug)
    assert stock["36"] == product.stock["36"] - cod_order.quantity
    assert stock["38"] == product.stock["38"]
