from __future__ import annotations

from collections import Counter

import pytest

from src.middlewares.errors import AppError
from src.scripts.import_reading_drafts import import_drafts
from tests.unit.test_reading_admin import _setup

pytestmark = pytest.mark.unit


def _empty():
    db, service, admin, skill = _setup()
    db.delete(skill)
    db.commit()
    return db, service, admin


def test_imports_thirty_valid_drafts_once():
    db, service, _ = _empty()
    assert import_drafts(db) == 30
    assert import_drafts(db) == 0
    challenges = service.challenges()
    assert Counter(c.text.universe for c in challenges) == dict.fromkeys(
        ["consumo", "informacao", "cultura", "vida-pratica", "ciencia", "argumentos"], 5
    )
    assert {c.status for c in challenges} == {"draft"}
    keys = Counter(q.correct_key for c in challenges for q in c.questions)
    assert set(keys) == {"a", "b", "c"} and max(keys.values()) - min(keys.values()) <= 2
    assert sum(c.is_diagnostic for c in challenges) == 4


def test_drafts_cannot_be_published_without_a_license():
    db, service, admin = _empty()
    import_drafts(db)
    with pytest.raises(AppError) as error:
        service.set_status(service.challenges()[0].id, "published", admin)
    assert error.value.code == "reading_license_required"


def test_rerun_after_rename_or_interruption_creates_no_duplicates():
    db, service, _ = _empty()
    import_drafts(db)
    renamed, orphaned = service.challenges()[:2]
    renamed.title = "Outro título"
    db.delete(orphaned)
    db.commit()
    assert import_drafts(db) == 1
    assert len(service.texts()) == 30
