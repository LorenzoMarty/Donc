"""Área de Leitura: tabelas e matriz inicial de habilidades.

Revision ID: 0051_reading
Revises: 0050_referrals
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0051_reading"
down_revision: str | None = "0050_referrals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _now():
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    skills = op.create_table(
        "reading_skills",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(60), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "reading_texts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("genre", sa.String(60), nullable=False),
        sa.Column("universe", sa.String(40), nullable=False),
        sa.Column("source", sa.String(240), nullable=False, server_default=""),
        sa.Column("author", sa.String(160), nullable=False, server_default=""),
        sa.Column("license", sa.String(160), nullable=False, server_default=""),
        _now(),
    )
    op.create_table(
        "reading_challenges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("text_id", sa.Integer(), sa.ForeignKey("reading_texts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("complexity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("estimated_minutes", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("accessibility_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_diagnostic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_reading_challenges_text_id", "reading_challenges", ["text_id"])
    op.create_index("ix_reading_challenges_status", "reading_challenges", ["status"])
    op.create_table(
        "reading_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("challenge_id", sa.Integer(), sa.ForeignKey("reading_challenges.id", ondelete="CASCADE"), nullable=False),
        sa.Column("skill_id", sa.Integer(), sa.ForeignKey("reading_skills.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("correct_key", sa.String(5), nullable=False, server_default=""),
        sa.Column("expected_answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("hint", sa.Text(), nullable=False, server_default=""),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("application", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_reading_questions_challenge_id", "reading_questions", ["challenge_id"])
    op.create_table(
        "reading_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("challenge_id", sa.Integer(), nullable=False),
        sa.Column("challenge_version", sa.Integer(), nullable=False),
        sa.Column("skill_id", sa.Integer(), nullable=False),
        sa.Column("genre", sa.String(60), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_correct", sa.Boolean(), nullable=True),
        sa.Column("used_hint", sa.Boolean(), nullable=False, server_default=sa.false()),
        _now(),
    )
    op.create_index("ix_reading_attempts_user_id", "reading_attempts", ["user_id"])
    op.add_column("users", sa.Column("reading_adult_confirmed_at", sa.DateTime(timezone=True), nullable=True))
    op.bulk_insert(
        skills,
        [
            {"slug": "localizar", "name": "Localizar", "description": "Encontrar informações explícitas e dados.", "order": 1},
            {"slug": "entender", "name": "Entender", "description": "Construir sentidos e fazer inferências.", "order": 2},
            {"slug": "examinar", "name": "Examinar", "description": "Analisar intenções, argumentos, fontes e evidências.", "order": 3},
            {"slug": "relacionar", "name": "Estabelecer relações", "description": "Conectar textos, linguagens e experiências.", "order": 4},
            {"slug": "aplicar", "name": "Expressar e aplicar", "description": "Argumentar e usar o que entendeu em situação nova.", "order": 5},
        ],
    )


def downgrade() -> None:
    op.drop_column("users", "reading_adult_confirmed_at")
    for table in ("reading_attempts", "reading_questions", "reading_challenges", "reading_texts", "reading_skills"):
        op.drop_table(table)
