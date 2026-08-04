from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from app.config import settings

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Columns added after the initial release. create_all() only creates missing
# tables, never missing columns, and there is no migration tool in this project.
_ADDED_COLUMNS = {
    "games": {"rulebook_text": "TEXT"},
}


def ensure_schema():
    """Add any columns missing from existing tables. Safe to call repeatedly."""
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    for table, columns in _ADDED_COLUMNS.items():
        if table not in tables:
            continue  # create_all() will build it with every column
        present = {c["name"] for c in insp.get_columns(table)}
        for column, coltype in columns.items():
            if column not in present:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {coltype}"))
