"""Operacje panelu admina na API `/api/admin/*`: jedna metoda na endpoint.

Metody zwracają surową odpowiedź i nie sprawdzają statusu: status sprawdza test.
"""

import requests

from jersa.clients.api_client import ApiClient

ADMIN_COOKIE = "jersa_admin"
_CODES = "/api/admin/discount-codes"
_ORDERS = "/api/admin/orders"


class AdminApi:
    """Klient panelu. Pamięta treść kodów, o których utworzenie prosił, żeby fixture mogła je
    po teście usunąć z bazy (panel umie kod tylko wyłączyć)."""

    def __init__(self, client: ApiClient) -> None:
        self.client = client
        self.created_codes: list[str] = []

    def codes(self) -> requests.Response:
        return self.client.get(_CODES)

    def create_code(
        self,
        code: str,
        kind: str,
        value: int,
        ends_on: str | None = None,
        starts_on: str | None = None,
    ) -> requests.Response:
        """Daty jako `YYYY-MM-DD`. Bez daty początku pola `startsOn` w żądaniu nie ma,
        jak w panelu sprzed tej zmiany: kod działa od razu."""
        self.created_codes.append(code)
        body: dict[str, object] = {"code": code, "kind": kind, "value": value, "endsOn": ends_on}
        if starts_on is not None:
            body["startsOn"] = starts_on
        return self.client.post(_CODES, json=body)

    def disable_code(self, code_id: str) -> requests.Response:
        return self.client.post(_CODES, json={"id": code_id, "active": False})

    def set_order_status(self, order_id: str, status: str) -> requests.Response:
        """Zmiana statusu zamówienia w panelu: `shipped` (Wysłane) albo `returned` (Zwrócone)."""
        return self.client.patch(_ORDERS, json={"id": order_id, "status": status})

    def delete_order(self, order_id: str) -> requests.Response:
        return self.client.delete(_ORDERS, json={"id": order_id})
