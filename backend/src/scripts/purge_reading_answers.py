"""Retenção (#102). O `celery beat` roda isto todo dia; o comando serve para rodar à mão."""

from src.database.session import SessionLocal
from src.services.reading_service import purge_old_answers


def main() -> None:
    with SessionLocal() as db:
        print(f"Respostas apagadas: {purge_old_answers(db)}")


if __name__ == "__main__":
    main()
