"""Retenção (#102): `python -m src.scripts.purge_reading_answers`, para rodar em cron diário."""

from src.database.session import SessionLocal
from src.services.reading_service import purge_old_answers


def main() -> None:
    with SessionLocal() as db:
        print(f"Respostas apagadas: {purge_old_answers(db)}")


if __name__ == "__main__":
    main()
