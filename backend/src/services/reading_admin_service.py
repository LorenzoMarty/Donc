"""Curadoria de Leitura: textos, desafios, publicação e versionamento."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from src.middlewares.errors import AppError
from src.models import ReadingChallenge, ReadingQuestion, ReadingSkill, ReadingText, User
from src.schemas.reading_admin import ReadingChallengePayload, ReadingSkillPayload, ReadingTextPayload


# Banco novo é criado direto dos models (sem rodar o insert da migration): semeia aqui também.
DEFAULT_SKILLS = (
    ("localizar", "Localizar", "Encontrar informações explícitas e dados."),
    ("entender", "Entender", "Construir sentidos e fazer inferências."),
    ("examinar", "Examinar", "Analisar intenções, argumentos, fontes e evidências."),
    ("relacionar", "Estabelecer relações", "Conectar textos, linguagens e experiências."),
    ("aplicar", "Expressar e aplicar", "Argumentar e usar o que entendeu em situação nova."),
)


def ensure_skills(db: Session) -> list[ReadingSkill]:
    rows = list(db.scalars(select(ReadingSkill).order_by(ReadingSkill.order)))
    if rows:
        return rows
    rows = [ReadingSkill(slug=slug, name=name, description=text, order=index) for index, (slug, name, text) in enumerate(DEFAULT_SKILLS, 1)]
    db.add_all(rows)
    try:
        db.commit()
    except IntegrityError:  # outra requisição semeou no mesmo instante
        db.rollback()
        return list(db.scalars(select(ReadingSkill).order_by(ReadingSkill.order)))
    return rows


class ReadingAdminService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def skills(self) -> list[ReadingSkill]:
        return ensure_skills(self.db)

    def update_skill(self, skill_id: int, payload: ReadingSkillPayload) -> ReadingSkill:
        skill = self._get(ReadingSkill, skill_id, "Habilidade não encontrada.", "reading_skill_not_found")
        skill.name, skill.description = payload.name, payload.description
        self.db.commit()
        return skill

    def texts(self) -> list[ReadingText]:
        return list(self.db.scalars(select(ReadingText).order_by(ReadingText.id.desc())))

    def save_text(self, payload: ReadingTextPayload, text_id: int | None = None) -> ReadingText:
        text = self._text(text_id) if text_id else ReadingText()
        data = payload.model_dump()
        if text_id and any(getattr(text, key) != value for key, value in data.items()):
            if any(c.status == "published" for c in text.challenges) and not (data["source"].strip() and data["license"].strip()):
                raise AppError("Texto em uso por desafio publicado precisa de fonte e licença.", code="reading_license_required")
            # Qualquer mudança no texto invalida a revisão dos desafios que o usam.
            for challenge in text.challenges:
                challenge.version += 1
                if challenge.status == "published":
                    challenge.status, challenge.reviewed_at, challenge.reviewed_by = "draft", None, None
        for key, value in data.items():
            setattr(text, key, value)
        self.db.add(text)
        self.db.commit()
        return text

    def challenges(self) -> list[ReadingChallenge]:
        query = select(ReadingChallenge).options(selectinload(ReadingChallenge.questions)).order_by(ReadingChallenge.id.desc())
        return list(self.db.scalars(query))

    def save_challenge(self, payload: ReadingChallengePayload, challenge_id: int | None = None) -> ReadingChallenge:
        self._text(payload.text_id)
        skill_ids = {skill.id for skill in self.skills()}
        if any(question.skill_id not in skill_ids for question in payload.questions):
            raise AppError("Habilidade inexistente.", code="reading_skill_not_found")
        challenge = self._challenge(challenge_id) if challenge_id else ReadingChallenge()
        if challenge_id:
            current = ReadingChallengePayload.model_validate(challenge, from_attributes=True)
            if current.model_dump() == payload.model_dump():
                return challenge  # salvar sem mudar nada não derruba a revisão
            challenge.version += 1
            # Conteúdo mudou: publicado volta para rascunho até nova revisão; arquivado continua arquivado.
            if challenge.status == "published":
                challenge.status = "draft"
            challenge.reviewed_at, challenge.reviewed_by = None, None
        data = payload.model_dump(exclude={"questions"})
        for key, value in data.items():
            setattr(challenge, key, value)
        challenge.questions = [
            ReadingQuestion(order=index, **question.model_dump()) for index, question in enumerate(payload.questions)
        ]
        self.db.add(challenge)
        self.db.commit()
        return challenge

    def set_status(self, challenge_id: int, status: str, admin: User) -> ReadingChallenge:
        challenge = self._challenge(challenge_id)
        if status == "published":
            text = challenge.text
            if not (text.source.strip() and text.license.strip()):
                raise AppError("Informe fonte e licença do texto antes de publicar.", code="reading_license_required")
            challenge.reviewed_at, challenge.reviewed_by = datetime.now(UTC), admin.id
        challenge.status = status
        self.db.commit()
        return challenge

    def _get(self, model, pk: int, message: str, code: str):
        row = self.db.get(model, pk)
        if row is None:
            raise AppError(message, status_code=404, code=code)
        return row

    def _text(self, text_id: int) -> ReadingText:
        return self._get(ReadingText, text_id, "Texto não encontrado.", "reading_text_not_found")

    def _challenge(self, challenge_id: int) -> ReadingChallenge:
        return self._get(ReadingChallenge, challenge_id, "Desafio não encontrado.", "reading_challenge_not_found")
