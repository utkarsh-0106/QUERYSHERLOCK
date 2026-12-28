import os

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

load_dotenv()

POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")

DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("POSTGRES_USER", "qs_app"),
    password=POSTGRES_PASSWORD,
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=int(os.getenv("POSTGRES_PORT", "5433")),
    database=os.getenv("POSTGRES_DB", "querysherlock"),
)

# Engine creation is lazy: this does not connect to PostgreSQL.
# The public showcase can therefore start without database credentials.
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)


def require_database_config() -> None:
    """Fail clearly when a PostgreSQL operation is requested without credentials."""
    if not POSTGRES_PASSWORD:
        raise RuntimeError(
            "PostgreSQL is not configured. Set POSTGRES_PASSWORD "
            "in the environment or local .env file."
        )


def check_database_connection() -> str:
    """Check PostgreSQL connectivity and return the server version."""
    require_database_config()

    with engine.connect() as connection:
        return connection.execute(
            text("SELECT version()")
        ).scalar_one()
