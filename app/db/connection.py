import os

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

load_dotenv()

DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("POSTGRES_USER", "qs_app"),
    password=os.environ["POSTGRES_PASSWORD"],
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=int(os.getenv("POSTGRES_PORT", "5433")),
    database=os.getenv("POSTGRES_DB", "querysherlock"),
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)


def check_database_connection() -> str:
    with engine.connect() as connection:
        return connection.execute(
            text("SELECT version()")
        ).scalar_one()
