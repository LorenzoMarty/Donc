from src.config.ai_pricing import IMAGE_MODEL_PRICING, MODEL_PRICING
from src.config.settings import Settings

RETIRED = {"gpt-4o", "gpt-4o-mini", "gpt-image-1"}


def test_default_models_are_not_retired():
    fields = Settings.model_fields
    defaults = {fields[n].default for n in ("openai_model", "openai_fallback_model", "openai_image_model")}
    assert not defaults & RETIRED


def test_default_image_model_has_price():
    assert Settings.model_fields["openai_image_model"].default in IMAGE_MODEL_PRICING


def test_default_text_models_have_a_registered_price():
    settings = Settings(_env_file=None)
    assert {settings.openai_model, settings.openai_fallback_model} <= set(MODEL_PRICING)
