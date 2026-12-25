"""Tabela de preços oficial da OpenAI por modelo + cálculo de custo em micro-USD.

Fonte dos preços: https://developers.openai.com/api/docs/pricing (USD por 1M de tokens, tier Standard).
Conferido em 2026-12-24. Mudou preço → editar este arquivo (não há API oficial de pricing).
Não modelados: desconto de cache (superestima um pouco) e a taxa de contexto longo (>272k tokens de
entrada), muito acima do tamanho de uma redação.

Custo é calculado em **micro-USD** (1 USD = 1_000_000 micros) para evitar o
arredondamento-pra-zero que ocorria ao guardar custo por chamada em centavos inteiros.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger("src.ai.pricing")

MICROS_PER_USD = 1_000_000


@dataclass(frozen=True)
class ModelPrice:
    """Preço em USD por 1M de tokens (input/output separados)."""

    input_per_1m: float
    output_per_1m: float


# Preços oficiais OpenAI (USD / 1M tokens). Embeddings não têm custo de output.
MODEL_PRICING: dict[str, ModelPrice] = {
    "gpt-4o": ModelPrice(input_per_1m=2.50, output_per_1m=10.00),
    "gpt-4o-mini": ModelPrice(input_per_1m=0.15, output_per_1m=0.60),
    "gpt-5.5": ModelPrice(input_per_1m=5.00, output_per_1m=30.00),
    "gpt-6-luna": ModelPrice(input_per_1m=0.10, output_per_1m=0.50),
    "laya": ModelPrice(input_per_1m=0.0, output_per_1m=0.0),  # open source, roda local
    "jev": ModelPrice(input_per_1m=0.042, output_per_1m=0.0),  # TypeSafe Jev: saida gratis
    "text-embedding-3-small": ModelPrice(input_per_1m=0.02, output_per_1m=0.0),
    "text-embedding-3-large": ModelPrice(input_per_1m=0.13, output_per_1m=0.0),
}

# Fallback para modelo desconhecido (mistura input/output numa taxa conservadora).
DEFAULT_PRICE = ModelPrice(input_per_1m=2.50, output_per_1m=10.00)


def _resolve_price(model: str | None) -> ModelPrice:
    if not model:
        return DEFAULT_PRICE
    key = model.strip().lower()
    if key in MODEL_PRICING:
        return MODEL_PRICING[key]
    # Match tolerante por prefixo (ex.: "gpt-4o-2024-11-20" → "gpt-4o").
    # O nome mais longo vence: "gpt-4o-mini-..." também começa com "gpt-4o".
    for known in sorted(MODEL_PRICING, key=len, reverse=True):
        if key.startswith(known):
            return MODEL_PRICING[known]
    logger.warning("Modelo de IA sem preço cadastrado: %s — usando DEFAULT_PRICE", model)
    return DEFAULT_PRICE


def cost_micro_usd(model: str | None, input_tokens: int, output_tokens: int) -> int:
    """Custo da chamada em micro-USD a partir do modelo e do split de tokens."""

    price = _resolve_price(model)
    input_cost = (max(0, input_tokens) / 1_000_000) * price.input_per_1m
    output_cost = (max(0, output_tokens) / 1_000_000) * price.output_per_1m
    return int(round((input_cost + output_cost) * MICROS_PER_USD))


@dataclass(frozen=True)
class ImageTokenPrice:
    text_input_per_1m: float
    image_input_per_1m: float
    output_per_1m: float


# Geração de imagem é cobrada por token. Fonte: https://developers.openai.com/api/docs/pricing (2026-12-24).
IMAGE_TOKEN_PRICING: dict[str, ImageTokenPrice] = {
    "gpt-image-2.5-flare": ImageTokenPrice(text_input_per_1m=5.00, image_input_per_1m=8.00, output_per_1m=30.00),
}

# Reserva por imagem (USD), para resposta sem uso informado ou modelo sem preço por token.
IMAGE_MODEL_PRICING: dict[str, float] = {
    "gpt-image-1": 0.04,
    # Uma chamada real 1024x1024 em 2026-12-24: 1756 tokens de saída ≈ US$ 0,053.
    "gpt-image-2.5-flare": 0.053,
}

DEFAULT_IMAGE_PRICE_USD = 0.04


def image_generation_cost_micro_usd(
    model: str | None, *, text_input_tokens: int = 0, image_input_tokens: int = 0, output_tokens: int = 0
) -> int:
    """Custo de uma geração de imagem, em micro-USD: pelo uso quando há, senão o valor de reserva."""

    key = (model or "").strip().lower()
    price = IMAGE_TOKEN_PRICING.get(key)
    if price and output_tokens > 0:
        # US$ por 1M tokens x tokens = micro-USD.
        return int(
            round(
                text_input_tokens * price.text_input_per_1m
                + image_input_tokens * price.image_input_per_1m
                + output_tokens * price.output_per_1m
            )
        )
    return int(round(IMAGE_MODEL_PRICING.get(key, DEFAULT_IMAGE_PRICE_USD) * MICROS_PER_USD))
