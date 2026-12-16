"""Initialize the production PostgreSQL schema before Gunicorn starts."""

from app import init_db


if __name__ == "__main__":
    init_db()
    print("PostgreSQL schema is ready.")
