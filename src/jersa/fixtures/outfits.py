from collections.abc import Callable, Iterator

import psycopg
import pytest

from jersa.db.outfits import OwnOutfit, delete_outfit, insert_outfit, outfit_row
from jersa.db.products import OwnProduct, new_slug


@pytest.fixture
def make_outfit(
    db: psycopg.Connection, make_product: Callable[..., OwnProduct]
) -> Iterator[Callable[..., OwnOutfit]]:
    """Fabryka własnych kompletów testu.

    `make_outfit()` wstawia komplet `test-<hex>` z dwóch nowych własnych produktów.
    `make_outfit(parts=[a, b, c], hidden=True)` składa go z podanych produktów. Po teście,
    także nieudanym, komplet znika razem ze swoimi zamówieniami, a części sprząta `make_product`.
    """
    created: list[str] = []

    def _make(
        *, parts: list[OwnProduct] | None = None, hidden: bool = False, name: str | None = None
    ) -> OwnOutfit:
        members = parts if parts is not None else [make_product(), make_product()]
        slug = new_slug()
        row = outfit_row(slug, [part.slug for part in members], name=name, hidden=hidden)
        created.append(slug)
        insert_outfit(db, row)
        return OwnOutfit(
            slug=slug, name=str(row["name"]), image_src=str(row["imageSrc"]), parts=tuple(members)
        )

    yield _make
    for slug in created:
        delete_outfit(db, slug)


@pytest.fixture
def outfit(make_outfit: Callable[..., OwnOutfit]) -> OwnOutfit:
    """Domyślny własny komplet: dwie części po 200 zł, po 5 sztuk rozmiarów 36 i 38."""
    return make_outfit()
