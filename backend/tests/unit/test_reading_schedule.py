from __future__ import annotations

import pytest

from src.queues.celery_app import celery_app

pytestmark = pytest.mark.unit


def test_reading_purge_is_scheduled_daily():
    assert celery_app.conf.beat_schedule["purge-reading-answers"]["task"] == "src.queues.tasks.purge_reading_answers"
