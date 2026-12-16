"""Initialize the production PostgreSQL schema before Gunicorn starts."""

from app import demo_mode, init_db


if __name__ == "__main__":
    if demo_mode():
        print("DEMO_MODE=1: skip PostgreSQL initialization.")
    else:
        init_db()
        print("PostgreSQL schema is ready.")
