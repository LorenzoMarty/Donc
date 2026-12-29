"""Custo de imagem pelo uso informado na resposta (issue #135)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.agents import image_generator
from src.config.ai_pricing import image_generation_cost_micro_usd
from src.config.settings import settings

pytestmark = pytest.mark.unit

MODEL = "gpt-image-2.5-flare"


def test_cost_follows_the_reported_usage():
    small = image_generation_cost_micro_usd(MODEL, text_input_tokens=40, output_tokens=1000)
    large = image_generation_cost_micro_usd(MODEL, text_input_tokens=40, image_input_tokens=100, output_tokens=4000)
    assert (small, large) == (40 * 5 + 1000 * 30, 40 * 5 + 100 * 8 + 4000 * 30)


def test_without_usage_the_flat_value_is_used():
    assert image_generation_cost_micro_usd(MODEL) == 53_000


@pytest.mark.parametrize(
    ("usage", "expected"),
    [
        (
            SimpleNamespace(input_tokens=30, output_tokens=900, input_tokens_details=SimpleNamespace(text_tokens=20, image_tokens=10)),
            (20, 10, 900),
        ),
        (SimpleNamespace(input_tokens=30, output_tokens=900, input_tokens_details=None), (30, 0, 900)),
        (None, (0, 0, 0)),
    ],
)
def test_generator_reports_the_usage(monkeypatch, usage, expected):
    response = SimpleNamespace(data=[SimpleNamespace(b64_json="abc")], usage=usage)
    client = SimpleNamespace(images=SimpleNamespace(generate=lambda **_: response))
    monkeypatch.setattr(settings, "openai_api_key", "test")
    monkeypatch.setattr("openai.OpenAI", lambda **_: client)

    _, meta = image_generator.generate_supporting_image("uma charge")

    assert (meta.text_input_tokens, meta.image_input_tokens, meta.output_tokens) == expected
