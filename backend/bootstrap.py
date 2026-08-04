from __future__ import annotations

import os
import time

from sqlalchemy import create_engine, text

from pipeline.load_database import load_pipeline_outputs


DEFAULT_DATABASE_URL = "postgresql+psycopg://postgres:postgres@db:5432/solarparks"


def wait_for_database(database_url: str, retries: int = 40, delay_seconds: int = 2) -> None:
    engine = create_engine(database_url, future=True, pool_pre_ping=True)
    last_error: Exception | None = None

    for _ in range(retries):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return
        except Exception as error:  # pragma: no cover - startup integration
            last_error = error
            time.sleep(delay_seconds)

    raise RuntimeError(f"Database did not become ready: {last_error}") from last_error


def bootstrap() -> None:
    database_url = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    wait_for_database(database_url)
    load_pipeline_outputs(database_url)


if __name__ == "__main__":
    bootstrap()
