"""Importa os rascunhos do piloto: `python -m src.scripts.import_reading_drafts`. Pode rodar de novo."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.content.reading_drafts import DRAFTS
from src.database.session import SessionLocal
from src.models import ReadingChallenge, ReadingText
from src.schemas.reading_admin import ReadingChallengePayload, ReadingQuestionPayload, ReadingTextPayload
from src.services.reading_admin_service import ReadingAdminService

_KEYS = ("a", "b", "c")
# Os 4 primeiros desafios com este flag formam o diagnóstico (8 perguntas, um universo cada).
_DIAGNOSTIC = {"consumo", "informacao", "vida-pratica", "argumentos"}


def _question(spec: tuple, skills: dict[str, int], position: int) -> ReadingQuestionPayload:
    slug, prompt, right, wrong_one, wrong_two, hint, explanation = spec
    options = [wrong_one, wrong_two]
    options.insert(position % 3, right)  # o gabarito não fica sempre na primeira posição
    return ReadingQuestionPayload(
        skill_id=skills[slug],
        kind="choice",
        prompt=prompt,
        options=[{"key": key, "text": text, "feedback": feedback} for key, (text, feedback) in zip(_KEYS, options, strict=True)],
        correct_key=_KEYS[position % 3],
        hint=hint,
        explanation=explanation,
    )


def import_drafts(db: Session) -> int:
    service = ReadingAdminService(db)
    skills = {skill.slug: skill.id for skill in service.skills()}
    existing = set(db.scalars(select(ReadingChallenge.title)))
    # Segunda chave: o corpo do texto (o revisor pode renomear o desafio) e textos de um import interrompido.
    texts = {text.body: text for text in db.scalars(select(ReadingText))}
    created = position = 0
    for universe, items in DRAFTS.items():
        for index, (title, genre, body, application, questions) in enumerate(items):
            payloads = []
            for spec in questions:
                question = _question(spec, skills, position)
                position += 1
                payloads.append(question)
            payloads[-1].application = application
            text = texts.get(body)
            if title in existing or (text is not None and text.challenges):
                continue
            text = text or service.save_text(
                ReadingTextPayload(
                    title=title,
                    body=body,
                    genre=genre,
                    universe=universe,
                    source="Texto original Donc (fictício)",
                    author="Rascunho gerado com IA, pendente de revisão",
                    license="",  # vazio de propósito: publicar exige que quem revisou preencha
                )
            )
            service.save_challenge(
                ReadingChallengePayload(
                    text_id=text.id,
                    title=title,
                    is_diagnostic=index == 0 and universe in _DIAGNOSTIC,
                    questions=payloads,
                )
            )
            created += 1
    return created


def main() -> None:
    with SessionLocal() as db:
        print(f"Rascunhos criados: {import_drafts(db)}. Revise e publique no painel.")


if __name__ == "__main__":
    main()
