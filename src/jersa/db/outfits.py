"""Własny komplet testu w tabeli `OutfitRow`: wstawienie, ukrycie i sprzątanie.

Komplet to dwie albo trzy części, czyli produkty ze sklepu. Test składa go z własnych produktów
(`make_product`), a sam komplet dostaje slug `test-<hex>`, jak produkt testu (ADR-012).
"""

import json
from dataclasses import dataclass

import psycopg

from jersa.db.products import OwnProduct, insert_row, lines_pattern, require_own

COVER = "/preview/outfits/3.jpg"


@dataclass(frozen=True)
class OwnOutfit:
    slug: str
    name: str
    image_src: str
    parts: tuple[OwnProduct, ...]

    def part_sizes(self, *sizes: str) -> list[dict[str, str]]:
        """Pole `parts` żądania koszyka: części w kolejności kompletu z podanymi rozmiarami."""
        if len(sizes) != len(self.parts):
            raise ValueError(f"Komplet ma {len(self.parts)} części, podano {len(sizes)} rozmiary")
        return [
            {"productSlug": part.slug, "size": size}
            for part, size in zip(self.parts, sizes, strict=True)
        ]


def outfit_row(
    slug: str, part_slugs: list[str], *, name: str | None = None, hidden: bool = False
) -> dict[str, object]:
    """Wiersz `OutfitRow` jako słownik kolumna → wartość. Kolumny JSON to tekst, jak w sklepie."""
    return {
        "id": slug,
        "slug": slug,
        "name": name or f"Komplet testowy {slug.removeprefix('test-')}",
        "imageSrc": COVER,
        "partSlugs": json.dumps(part_slugs),
        "hidden": hidden,
    }


def insert_outfit(conn: psycopg.Connection, row: dict[str, object]) -> None:
    """Tylko kolumny bez wartości domyślnej: opis, lista zdjęć i data biorą domyślne,
    a sklep bez listy zdjęć pokazuje okładkę `imageSrc`."""
    insert_row(conn, "OutfitRow", row)


def set_outfit_hidden(conn: psycopg.Connection, slug: str, hidden: bool) -> None:
    """Ukrywa albo pokazuje własny komplet (kolumna `hidden`)."""
    require_own(slug, "ukrycia")
    conn.execute('UPDATE "OutfitRow" SET hidden = %s WHERE slug = %s', (hidden, slug))


def delete_outfit(conn: psycopg.Connection, slug: str) -> None:
    """Usuwa własny komplet razem z zamówieniami, w których jest (tylko komplet testu)."""
    require_own(slug, "usunięcia")
    conn.execute('DELETE FROM "OrderRow" WHERE "linesJson" LIKE %s', (lines_pattern(slug),))
    conn.execute('DELETE FROM "OutfitRow" WHERE slug = %s', (slug,))
