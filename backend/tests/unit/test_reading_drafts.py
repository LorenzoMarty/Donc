from __future__ import annotations

from collections import Counter

import pytest

from src.scripts.import_reading_drafts import import_drafts
from tests.unit.test_reading_admin import _setup

pytestmark = pytest.mark.unit


def test_imports_thirty_valid_drafts_once():
    db, service, _, skill = _setup()
    db.delete(skill)
    db.commit()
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
