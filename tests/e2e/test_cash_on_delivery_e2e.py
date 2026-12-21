import pytest
from playwright.sync_api import Page, expect

from jersa.clients.commerce import BUYER, EMAIL, MADE_TO_MEASURE
from jersa.pages.checkout_page import COD_COURIER, COD_COURIER_PRICE, COURIER, CheckoutPage
from jersa.pages.order_page import URL_PATTERN, OrderPage

COD_NOTE = "Za zamówienie zapłacisz kurierowi przy odbiorze paczki, gotówką lub kartą."


def _add_to_cart(page: Page, slug: str, size: str, custom_fit: bool = False) -> None:
    """Koszyk przeglądarki przez API sklepu: drogę od strony produktu sprawdza E-01."""
    body = {"productSlug": slug, "size": size, "quantity": 1, "customFit": custom_fit}
    response = page.request.post("/api/commerce/cart", data=body)
    assert response.status == 200, response.text()


@pytest.mark.regression
def test_guest_orders_cash_on_delivery(page, product):
    """E-06: kasa z pobraniem kończy na stronie zamówienia „za pobraniem” z informacją
    o płatności kurierowi i bez przycisku PayU."""
    _add_to_cart(page, product.slug, "36")
    checkout = CheckoutPage(page)
    checkout.open()
    checkout.fill(EMAIL, BUYER)
    checkout.choose_delivery(COD_COURIER)
    checkout.accept_terms()
    checkout.submit()

    expect(page).to_have_url(URL_PATTERN)
    order = OrderPage(page)
    expect(order.status("Za pobraniem")).to_be_visible()
    expect(page.get_by_text(COD_NOTE)).to_be_visible()
    expect(order.total).to_have_text(f"{product.price + COD_COURIER_PRICE},00 zł")
    expect(order.pay_button).to_have_count(0)


@pytest.mark.regression
def test_cash_on_delivery_disabled_for_made_to_measure(page, product):
    """E-07: z pozycją szytą na miarę w koszyku radio pobrania jest wyłączone, a przelew
    zostaje do wyboru."""
    _add_to_cart(page, product.slug, MADE_TO_MEASURE, custom_fit=True)
    checkout = CheckoutPage(page)
    checkout.open()

    expect(checkout.delivery(COD_COURIER)).to_be_disabled()
    expect(checkout.delivery(COURIER)).to_be_enabled()
