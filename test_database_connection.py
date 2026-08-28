from sqlalchemy import text

from src.database import get_database_engine


engine = get_database_engine()

with engine.connect() as connection:
    result = connection.execute(
        text("SELECT current_database(), current_user;")
    )

    row = result.fetchone()

    print("Database connection successful.")
    print(f"Database: {row[0]}")
    print(f"User: {row[1]}")