from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_JWT_SECRET = "change-this-secret-before-production"


class Settings(BaseSettings):
    project_name: str = "Donc"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://enem:enem@localhost:5432/enem_redacao"
    database_connect_timeout_seconds: int = 5
    jwt_secret_key: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    # Reduzido de 7 dias (auditoria arquitetural 2026-08-21) agora que existe refresh token —
    # token de acesso de vida curta + refresh revogável em vez de um JWT de vida longa sem
    # revogação server-side.
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30
    auth_rate_limit_per_minute: int = 10
    # Contas novas por IP em 24h (0 desliga). Cadastro em massa e cupom em conta descartavel.
    register_per_ip_per_day: int = 5
    # Confia no X-Forwarded-For (so ligar atras do Caddy; ver utils/client_ip.py).
    trust_forwarded_for: bool = False
    # Cloudflare Turnstile no cadastro e na recuperacao de senha; sem a chave, a checagem e pulada.
    turnstile_secret_key: str | None = None
    # Login com Google (Google Identity Services). Sem GOOGLE_CLIENT_ID a rota responde 503.
    google_client_id: str | None = None
    google_jwks_url: str = "https://www.googleapis.com/oauth2/v3/certs"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o"
    openai_fallback_model: str = "gpt-4o-mini"
    # Jev (TypeSafe System One): pre-triagem barata do EliminationGate. Sem chave = desligado.
    # Jev so pula a chamada GPT quando TODAS as probabilidades de risco ficam abaixo do teto;
    # nunca zera redacao sozinho (qualquer duvida cai no gate GPT).
    jev_api_key: str | None = None
    jev_base_url: str = "https://api.typesafe.ai/v1/systemone"
    jev_model: str = "jev-latest"
    jev_timeout_seconds: int = 10
    # Laya (open source, roda no processo; precisa `pip install -r requirements-laya.txt`). Tem prioridade sobre o Jev.
    laya_enabled: bool = False
    laya_checkpoint: str = "convaiinnovations/laya"
    laya_subfolder: str = "multilingual"  # redacao em pt-BR
    laya_retry_seconds: int = 300  # apos falha de carga, nao tenta carregar/baixar de novo por esse tempo
    laya_max_len: int = 8192  # padrao da lib e 1024 tokens; redacao inteira precisa de mais
    # Teto de risco (qualquer pergunta Noul acima disso manda a redacao pro gate GPT), vale p/ Laya e Jev.
    screening_max_risk: float = 0.15
    openai_image_model: str = "gpt-image-1"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dimensions: int = 1536
    enable_pgvector: bool = False
    redis_url: str = "redis://localhost:6379/0"
    # Nome legado: apesar do nome, e o timeout de TODA chamada OpenAI (base.py), nao so do
    # fallback sincrono — nao renomeado pra nao quebrar env var ja configurada em producao.
    ai_sync_timeout_seconds: int = 45
    # Job async (queued/running) parado por mais tempo que isso e considerado travado (ex.: Redis
    # vivo mas worker Celery morto — enqueue "funciona" mas ninguem consome) e marcado failed no
    # proximo poll/SSE, em vez de ficar preso pra sempre.
    ai_job_stale_seconds: int = 180
    # Teto de correcoes de redacao rodando ao mesmo tempo dentro do threadpool sync do FastAPI
    # (fallback sincrono quando Redis/Celery estao fora) — sem isso, uma corrida de submits
    # concorrentes nesse cenario degradado pode esgotar o threadpool e atrasar outros endpoints
    # (login, dashboard) que tambem dependem dele.
    ai_sync_fallback_max_concurrency: int = 4
    enable_agentos: bool = False
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str | None = None
    ai_cost_cents_per_1k_tokens: float = 0.5  # legado: fallback de linhas antigas sem cost_micro_usd
    usd_brl_fallback_rate: float = 5.40  # usado quando a cotação PTAX/BCB falha
    usd_brl_rate_ttl_hours: int = 6
    ai_rate_limit_per_minute: int = 20
    # P2b — REQ-4/5: quota diaria de custo de IA (micro-USD), reaproveitando AIInteractionLog pra
    # somar o gasto do dia corrente (UTC). 0 desliga o respectivo limite. Default generoso o
    # bastante pra nao atrapalhar uso normal, mas protege contra geracao descontrolada.
    ai_daily_cost_limit_micro_usd_per_user: int = 2_000_000  # ~US$2/dia por usuario
    ai_daily_cost_limit_micro_usd_per_workflow: int = 1_000_000  # ~US$1/dia por usuario+workflow
    # Cota mensal de correcoes de redacao por usuario (mes UTC). 0 = sem limite (valor a definir pelo
    # dono: custo medio por correcao x cota < ~25% do preco do plano).
    essay_monthly_quota: int = 0
    # Área de Leitura (piloto, só adultos). Desligada até haver conteúdo revisado.
    reading_enabled: bool = False
    # Depois desse prazo o texto das respostas abertas é apagado (fica só o resultado).
    reading_answer_retention_days: int = Field(default=365, ge=30, le=365)
    seed_demo_data: bool = False
    seed_admin_password: str = "12345678"  # default só para dev local; sobrescreva via env em qualquer ambiente compartilhado
    frontend_origin: str = "http://localhost:3000"
    environment: str = "development"
    mercadopago_access_token: str | None = None
    mercadopago_webhook_secret: str | None = None
    mercadopago_base_url: str = "https://api.mercadopago.com"
    # Precos de referencia (centavos) dos dois ciclos de assinatura — unica fonte de verdade pro
    # checkout; nao ha tier por feature, so ciclo de cobranca (spec sistema-planos-mercadopago).
    subscription_price_monthly_cents: int = 5_900
    subscription_price_annual_cents: int = 58_800
    subscription_grace_period_days: int = 3
    # Indicacao de amigos: desconto do indicado (percentual, mesmo mecanismo do cupom).
    referral_discount_percent: int = 20


    # Prazo de arrependimento (CDC art. 49): reembolso total pelo admin so dentro desta janela.
    refund_window_days: int = 7
    # E-mail transacional (Resend via HTTP). Sem RESEND_API_KEY o envio vira log-only (dev/testes).
    resend_api_key: str | None = None
    email_from: str = "Donc <nao-responda@donc.com.br>"
    password_reset_token_minutes: int = 60
    email_verification_token_hours: int = 24
    email_verification_resend_cooldown_seconds: int = 60
    sentry_dsn: str | None = None
    # Analytics de produto (PostHog cloud EU, free). Sem a chave vira no-op. Ver docs/analytics.md.
    posthog_api_key: str | None = None
    posthog_host: str = "https://eu.i.posthog.com"
    # Versão vigente dos Termos/Privacidade; gravada em User.terms_version no aceite. Subir ao revisar o texto.
    legal_terms_version: str = "2026-10-12"

    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore")

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value.removeprefix("postgres://")
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value

    @field_validator(
        "openai_api_key",
        "jev_api_key",
        "openai_fallback_model",
        "langfuse_public_key",
        "langfuse_secret_key",
        "langfuse_host",
        "mercadopago_access_token",
        "mercadopago_webhook_secret",
        "resend_api_key",
        "sentry_dsn",
        "posthog_api_key",
        mode="before",
    )
    @classmethod
    def empty_optional_string_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.environment.lower() != "production":
            return self
        if self.jwt_secret_key == DEFAULT_JWT_SECRET or len(self.jwt_secret_key) < 32:
            raise ValueError("JWT_SECRET_KEY precisa ser unico e ter pelo menos 32 caracteres em producao.")
        if self.seed_demo_data:
            raise ValueError("SEED_DEMO_DATA deve ser false em producao.")
        if self.database_url.startswith("sqlite"):
            raise ValueError("DATABASE_URL nao pode usar SQLite em producao.")
        if any("localhost" in origin or "127.0.0.1" in origin for origin in self._configured_cors_origins()):
            raise ValueError("FRONTEND_ORIGIN nao pode apontar para localhost em producao.")
        if self.mercadopago_access_token and not self.mercadopago_webhook_secret:
            # Sem o secret, handle_webhook() processa qualquer payload sem checar x-signature —
            # aceitavel em dev sem credencial nenhuma configurada, mas nao com o checkout real
            # ligado (mercadopago_access_token presente) em producao.
            raise ValueError("MERCADOPAGO_WEBHOOK_SECRET obrigatorio em producao quando MERCADOPAGO_ACCESS_TOKEN esta configurado.")
        return self

    @property
    def cors_origins(self) -> list[str]:
        configured = self._configured_cors_origins()
        if self.environment.lower() == "production":
            return configured
        defaults = ["http://localhost:3000", "http://127.0.0.1:3000"]
        return list(dict.fromkeys([*configured, *defaults]))

    def _configured_cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origin.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
