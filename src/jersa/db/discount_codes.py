"""Własne kody rabatowe testu w tabeli `DiscountCode`: wstawienie, zmiana, sprzątanie.

Kody są wspólne dla całego sklepu, więc test dostaje własny kod `test-<hex>` i usuwa go
po ID. Kodów operatora test nie rusza.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import psycopg
from psycopg import sql

OWN_PREFIX = "test-"
WARSAW = ZoneInfo("Europe/Warsaw")


@dataclass(frozen=True)
class OwnDiscountCode:
    id: str
    code: str
    kind: str
    value: int


def new_code() -> str:
    return OWN_PREFIX + uuid.uuid4().hex[:12]


def warsaw_today() -> date:
    """Dzisiejsza data w Warszawie: według niej sklep liczy koniec ważności kodu."""
    return datetime.now(WARSAW).date()


def discount_code_row(
    code: str,
    *,
    kind: str = "percent",
    value: int = 10,
    starts_on: date | None = None,
    ends_on: date | None = None,
    active: bool = True,
) -> dict[str, object]:
    """Wiersz `DiscountCode`. Daty początku i końca sklep czyta jako dzień z czasu UTC, więc
    zapisujemy północ UTC tego dnia. Bez daty początku kolumny `startsOn` w wierszu nie ma:
    kod działa od razu, a wstawianie bez tej kolumny też musi działać."""
    row: dict[str, object] = {
        "id": str(uuid.uuid4()),
        "code": code,
        "kind": kind,
        "value": value,
        "endsOn": utc_midnight(ends_on),
        "active": active,
    }
    if starts_on is not None:
        row["startsOn"] = utc_midnight(starts_on)
    return row


def utc_midnight(day: date | None) -> datetime | None:
    return None if day is None else datetime(day.year, day.month, day.day, tzinfo=UTC)


def insert_discount_code(conn: psycopg.Connection, row: dict[str, object]) -> None:
    query = sql.SQL('INSERT INTO "DiscountCode" ({}) VALUES ({})').format(
        sql.SQL(", ").join(sql.Identifier(column) for column in row),
        sql.SQL(", ").join(sql.Placeholder() * len(row)),
    )
    conn.execute(query, list(row.values()))


def set_code_active(conn: psycopg.Connection, code_id: str, active: bool) -> None:
    conn.execute('UPDATE "DiscountCode" SET active = %s WHERE id = %s', (active, code_id))


def set_code_starts_on(conn: psycopg.Connection, code_id: str, starts_on: date | None) -> None:
    """Przesuwa dzień początku kodu testu (np. na jutro po dodaniu kodu do koszyka)."""
    conn.execute(
        'UPDATE "DiscountCode" SET "startsOn" = %s WHERE id = %s AND lower(code) LIKE %s',
        (utc_midnight(starts_on), code_id, OWN_PREFIX + "%"),
    )


def delete_discount_code(conn: psycopg.Connection, code_id: str) -> None:
    """Usuwa kod po ID, tylko kod testu (prefiks `test-`, bez względu na wielkość liter)."""
    conn.execute(
        'DELETE FROM "DiscountCode" WHERE id = %s AND lower(code) LIKE %s',
        (code_id, OWN_PREFIX + "%"),
    )


def code_ids(conn: psycopg.Connection, code: str) -> list[str]:
    """ID kodów testu o tej treści bez względu na wielkość liter (sprzątanie po panelu)."""
    rows = conn.execute(
        'SELECT id FROM "DiscountCode" WHERE lower(code) = lower(%s) AND lower(code) LIKE %s',
        (code, OWN_PREFIX + "%"),
    ).fetchall()
    return [row["id"] for row in rows]
