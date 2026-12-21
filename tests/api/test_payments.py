from uuid import uuid4

import pytest

from jersa.clients.commerce import checkout_body
from jersa.db.orders import get_order

pytestmark = pytest.mark.regression


def _payment_page(order_id: str) -> str:
    return f"/preview/platnosc?order={order_id}"


@pytest.mark.smoke
def test_start_payment_returns_payment_page(shop, placed_order):
    """A-PAY-01: start płatności zwraca adres strony płatności."""
    response = shop.start_payment(placed_order.id)
    assert response.status_code == 200
    assert response.json() == {"ok": True, "redirectUrl": _payment_page(placed_order.id)}


def test_start_payment_twice_returns_same_url(shop, placed_order):
    """A-PAY-02: start płatności dwa razy zwraca ten sam adres."""
    first = shop.start_payment(placed_order.id).json()
    second = shop.start_payment(placed_order.id).json()
    assert first["ok"] is True
    assert second == first


def test_start_payment_for_unknown_order_is_rejected(shop):
    """A-PAY-03: start płatności dla nieistniejącego zamówienia jest odrzucany."""
    response = shop.start_payment(str(uuid4()))
    assert response.status_code == 400
    assert response.json() == {"error": "Nie znaleziono zamówienia"}


def test_start_payment_without_order_id_is_rejected(shop):
    """A-PAY-04: start płatności bez identyfikatora zamówienia jest odrzucany."""
    response = shop.client.post("/api/commerce/payu/start", json={})
    assert response.status_code == 400
    assert response.json() == {"error": "Brak zamówienia"}


@pytest.mark.smoke
def test_completed_payment_leads_to_order_page(shop, placed_order):
    """A-PAY-05: po udanej płatności start płatności prowadzi na stronę zamówienia."""
    notified = shop.notify(placed_order.id, "COMPLETED")
    assert notified.status_code == 200
    assert notified.json() == {"ok": True, "duplicate": False}
    started = shop.start_payment(placed_order.id)
    assert started.json() == {
        "ok": True,
        "redirectUrl": f"/zamowienie/{placed_order.public_token}?paid=1",
    }


def test_second_completed_is_duplicate(shop, placed_order):
    """A-PAY-06: drugie powiadomienie o udanej płatności jest duplikatem."""
    assert shop.notify(placed_order.id, "COMPLETED").json() == {"ok": True, "duplicate": False}
    assert shop.notify(placed_order.id, "COMPLETED").json() == {"ok": True, "duplicate": True}


def test_canceled_payment_makes_order_unavailable(shop, placed_order):
    """A-PAY-07: po anulowaniu płatności zamówienia nie da się opłacić."""
    assert shop.notify(placed_order.id, "CANCELED").status_code == 200
    started = shop.start_payment(placed_order.id)
    assert started.status_code == 200
    assert started.json() == {"ok": False, "reason": "unavailable"}


def test_pending_changes_nothing(shop, placed_order):
    """A-PAY-08: płatność w toku niczego nie zmienia."""
    before = shop.start_payment(placed_order.id).json()
    notified = shop.notify(placed_order.id, "PENDING")
    assert notified.status_code == 200
    assert notified.json() == {"ok": True, "duplicate": False}
    after = shop.start_payment(placed_order.id).json()
    assert before == after == {"ok": True, "redirectUrl": _payment_page(placed_order.id)}


def test_unknown_status_is_rejected(shop, placed_order):
    """A-PAY-09: powiadomienie z nieznanym statusem jest odrzucane."""
    response = shop.notify(placed_order.id, "REFUNDED")
    assert response.status_code == 400
    assert response.json() == {"error": "Nieznany status"}


def test_completed_after_canceled_stays_canceled(shop, placed_order):
    """A-PAY-10: udana płatność po anulowaniu nie zmienia statusu."""
    assert shop.notify(placed_order.id, "CANCELED").status_code == 200
    late = shop.notify(placed_order.id, "COMPLETED")
    assert late.status_code == 200
    assert late.json() == {"ok": True, "duplicate": True}
    assert shop.start_payment(placed_order.id).json() == {"ok": False, "reason": "unavailable"}


def test_canceled_after_completed_stays_paid(shop, placed_order):
    """A-PAY-11: anulowanie po udanej płatności nie zmienia statusu: zamówienie zostaje opłacone."""
    assert shop.notify(placed_order.id, "COMPLETED").status_code == 200
    late = shop.notify(placed_order.id, "CANCELED")
    assert late.status_code == 200
    assert late.json() == {"ok": True, "duplicate": True}
    started = shop.start_payment(placed_order.id)
    assert started.json() == {
        "ok": True,
        "redirectUrl": f"/zamowienie/{placed_order.public_token}?paid=1",
    }


def _checkout_with_code(shop, make_product, make_discount_code):
    """Zamówienie z kasy: produkt 200 zł, kod 10%, Kurier DPD przelew, czyli suma 195 zł."""
    own = make_product(amount=200)
    assert shop.add_to_cart(own.slug, "36").status_code == 200
    assert shop.apply_discount(make_discount_code(kind="percent", value=10).code).status_code == 200
    response = shop.checkout_order(checkout_body(shippingMethodId="kurier-dpd"))
    assert response.status_code == 200, response.text
    return response.json()["order"]["id"]


def test_notify_with_matching_amount_marks_paid(shop, db, make_product, make_discount_code):
    """A-PAY-12: powiadomienie z kwotą w groszach równą sumie zamówienia (z rabatem i dostawą)
    oznacza zamówienie jako opłacone."""
    order_id = _checkout_with_code(shop, make_product, make_discount_code)
    response = shop.notify(order_id, "COMPLETED", total_amount="19500")
    assert response.status_code == 200, response.text
    assert get_order(db, order_id)["status"] == "paid"


@pytest.mark.parametrize("amount", ["19400", "195"], ids=["inna-kwota", "zlote-zamiast-groszy"])
def test_notify_with_wrong_amount_is_rejected(shop, db, make_product, make_discount_code, amount):
    """A-PAY-13: powiadomienie z kwotą inną niż suma zamówienia jest odrzucane; status bez
    zmian."""
    order_id = _checkout_with_code(shop, make_product, make_discount_code)
    response = shop.notify(order_id, "COMPLETED", total_amount=amount)
    assert response.status_code == 400
    assert response.json() == {"error": "Kwota nie zgadza się z zamówieniem"}
    assert get_order(db, order_id)["status"] == "awaiting_payment"


def test_cash_on_delivery_order_has_no_online_payment(shop, db, cod_order):
    """A-PAY-14: start płatności dla zamówienia za pobraniem jest odrzucany („unavailable”);
    zamówienie PayU nie powstaje, status zostaje „za pobraniem”."""
    started = shop.start_payment(cod_order.id)
    assert started.status_code == 200
    assert started.json() == {"ok": False, "reason": "unavailable"}

    row = get_order(db, cod_order.id)
    assert row["status"] == "cash_on_delivery"
    assert row["payuOrderId"] is None
    assert row["payuRedirectUrl"] is None
