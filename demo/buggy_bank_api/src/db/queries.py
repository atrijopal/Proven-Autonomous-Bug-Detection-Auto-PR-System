import sqlite3


def get_user(db_path: str, username: str) -> dict | None:
    """Get user by username."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    query = f"SELECT * FROM users WHERE username = '{username}'"
    cursor.execute(query)
    row = cursor.fetchone()
    conn.close()
    return {"id": row[0], "username": row[1]} if row else None
