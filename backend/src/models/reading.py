"""Área de Leitura: habilidades, texto-base, desafio, pergunta e tentativa do aluno."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.session import Base


class ReadingSkill(Base):
    """Habilidade editável (matriz em revisão pedagógica: dado, não enum)."""

    __tablename__ = "reading_skills"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ReadingText(Base):
    __tablename__ = "reading_texts"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    genre: Mapped[str] = mapped_column(String(60), nullable=False)
    universe: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    author: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    license: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    challenges = relationship("ReadingChallenge", back_populates="text")


class ReadingChallenge(Base):
    __tablename__ = "reading_challenges"

    id: Mapped[int] = mapped_column(primary_key=True)
    text_id: Mapped[int] = mapped_column(ForeignKey("reading_texts.id", ondelete="RESTRICT"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    complexity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    accessibility_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_diagnostic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    text = relationship("ReadingText", back_populates="challenges")
    questions = relationship(
        "ReadingQuestion", back_populates="challenge", cascade="all, delete-orphan", order_by="ReadingQuestion.order"
    )


class ReadingQuestion(Base):
    __tablename__ = "reading_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    challenge_id: Mapped[int] = mapped_column(ForeignKey("reading_challenges.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("reading_skills.id", ondelete="RESTRICT"), nullable=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)  # "choice" | "short"
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    # choice: [{"key": "a", "text": "...", "feedback": "..."}]
    options: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    correct_key: Mapped[str] = mapped_column(String(5), nullable=False, default="")
    expected_answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    hint: Mapped[str] = mapped_column(Text, nullable=False, default="")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    application: Mapped[str] = mapped_column(Text, nullable=False, default="")

    challenge = relationship("ReadingChallenge", back_populates="questions")
    skill = relationship("ReadingSkill")


class ReadingAttempt(Base):
    __tablename__ = "reading_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    # Sem FK: editar um desafio recria perguntas; a evidência do aluno precisa sobreviver.
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    challenge_id: Mapped[int] = mapped_column(Integer, nullable=False)
    challenge_version: Mapped[int] = mapped_column(Integer, nullable=False)
    skill_id: Mapped[int] = mapped_column(Integer, nullable=False)
    genre: Mapped[str] = mapped_column(String(60), nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # None = resposta aberta, sem correção automática.
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    used_hint: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
