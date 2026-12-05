import json

import pytest

from jersa.db.outfits import COVER, OwnOutfit, delete_outfit, outfit_row, set_outfit_hidden
from jersa.db.products import OwnProduct


def _part(slug):
    return OwnProduct(slug, "n", 200, 0, {"36": 5})


def test_outfit_row_defaults():
    row = outfit_row("test-abc", ["test-a", "test-b"])
    assert row["id"] == row["slug"] == "test-abc"
    assert row["name"] == "Komplet testowy abc"
    assert row["imageSrc"] == COVER
    # Kolumny z wartością domyślną (opis, lista zdjęć) zostają przy domyślnych.
    assert "imagesJson" not in row
    assert json.loads(row["partSlugs"]) == ["test-a", "test-b"]
    assert row["hidden"] is False


def test_part_sizes_follow_outfit_order():
    outfit = OwnOutfit("test-o", "n", COVER, (_part("test-a"), _part("test-b")))
    assert outfit.part_sizes("36", "38") == [
        {"productSlug": "test-a", "size": "36"},
        {"productSlug": "test-b", "size": "38"},
    ]


def test_part_sizes_refuse_wrong_count():
    outfit = OwnOutfit("test-o", "n", COVER, (_part("test-a"), _part("test-b")))
    with pytest.raises(ValueError, match="2 części"):
        outfit.part_sizes("36")


class NoSql:
    def execute(self, *args, **kwargs):
        raise AssertionError("SQL nie może się wykonać")


def test_delete_outfit_refuses_slug_without_test_prefix():
    with pytest.raises(ValueError, match="komplet-lato"):
        delete_outfit(NoSql(), "komplet-lato")


def test_hide_outfit_refuses_slug_without_test_prefix():
    with pytest.raises(ValueError, match="komplet-lato"):
        set_outfit_hidden(NoSql(), "komplet-lato", True)
