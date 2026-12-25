from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Universe = Literal["consumo", "informacao", "cultura", "vida-pratica", "ciencia", "argumentos"]


class ReadingTextPayload(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    body: str = Field(min_length=10, max_length=12000)
    genre: str = Field(min_length=2, max_length=60)
    universe: Universe
    source: str = Field(default="", max_length=240)
    author: str = Field(default="", max_length=160)
    license: str = Field(default="", max_length=160)


class ReadingTextRead(ReadingTextPayload):
    model_config = ConfigDict(from_attributes=True)

    id: int


class ReadingOption(BaseModel):
    key: str = Field(min_length=1, max_length=5)
    text: str = Field(min_length=1, max_length=600)
    feedback: str = Field(default="", max_length=1200)


class ReadingQuestionPayload(BaseModel):
    skill_id: int
    kind: Literal["choice", "short"]
    prompt: str = Field(min_length=5, max_length=1200)
    options: list[ReadingOption] = Field(default_factory=list, max_length=6)
    correct_key: str = Field(default="", max_length=5)
    expected_answer: str = Field(default="", max_length=2000)
    hint: str = Field(default="", max_length=600)
    explanation: str = Field(min_length=5, max_length=2000)
    application: str = Field(default="", max_length=600)

    @model_validator(mode="after")
    def check_kind(self) -> "ReadingQuestionPayload":
        if self.kind == "choice":
            keys = [option.key for option in self.options]
            if len(keys) < 2 or len(set(keys)) != len(keys) or self.correct_key not in keys:
                raise ValueError("Questão de alternativa precisa de 2+ opções com chaves únicas e gabarito entre elas.")
        elif not self.expected_answer.strip():
            raise ValueError("Resposta curta precisa de resposta esperada.")
        return self


class ReadingChallengePayload(BaseModel):
    text_id: int
    title: str = Field(min_length=3, max_length=180)
    complexity: int = Field(default=1, ge=1, le=3)
    estimated_minutes: int = Field(default=5, ge=1, le=20)
    accessibility_note: str = Field(default="", max_length=600)
    is_diagnostic: bool = False
    questions: list[ReadingQuestionPayload] = Field(min_length=1, max_length=8)


class ReadingQuestionRead(ReadingQuestionPayload):
    model_config = ConfigDict(from_attributes=True)

    id: int


class ReadingChallengeRead(ReadingChallengePayload):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    version: int
    reviewed_at: datetime | None = None
    questions: list[ReadingQuestionRead]


class ReadingSkillRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    description: str
    order: int


class ReadingSkillPayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=600)


class ReadingStatusPayload(BaseModel):
    status: Literal["draft", "published", "archived"]


class ReadingRetention(BaseModel):
    days: int
    eligible: int
    returned: int


class ReadingMetrics(BaseModel):
    confirmed_users: int
    activated_users: int
    users_who_completed: int
    active_users_30d: int
    transfer_users: int
    retention: list[ReadingRetention]
    ai_cost_micro_usd_per_active_user: int
