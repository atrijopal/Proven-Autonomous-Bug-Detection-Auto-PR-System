#!/bin/bash
# Run once on Day 1 PM (Person E) to recreate demo repo from scratch.
# The repo is already created in the project — only use this if you need to rebuild.

set -e

DEMO_DIR="demo/buggy_bank_api"
rm -rf "$DEMO_DIR"
mkdir -p "$DEMO_DIR/src/db"
mkdir -p "$DEMO_DIR/tests"
cd "$DEMO_DIR"

git init
git config user.email "ps01@demo.local"
git config user.name "PS-01 Demo"

# --- Commit 1: Initial good code ---
cat > src/calculator.py << 'PYEOF'
def calculate_interest(principal: float, rate: float, months: int) -> float:
    """Calculate monthly interest."""
    if rate <= 0:
        raise ValueError("Rate must be positive")
    return principal * rate / 12 / 100 * months
PYEOF

cat > src/middleware.py << 'PYEOF'
import jwt
import os
from datetime import datetime, timezone


def verify_token(token: str) -> dict:
    """Verify JWT token and return payload."""
    secret = os.environ.get("JWT_SECRET", "dev-secret")
    payload = jwt.decode(
        token, secret, algorithms=["HS256"],
        options={"verify_exp": True}
    )
    return payload
PYEOF

cat > src/db/queries.py << 'PYEOF'
import sqlite3


def get_user(db_path: str, username: str) -> dict | None:
    """Get user by username."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    return {"id": row[0], "username": row[1]} if row else None
PYEOF

cat > requirements.txt << 'PYEOF'
requests==2.28.0
pyjwt==2.8.0
pytest==8.0.0
pytest-timeout==2.3.0
PYEOF

touch src/__init__.py src/db/__init__.py tests/.gitkeep

git add .
git commit -m "Initial implementation: calculator, auth middleware, db queries"

# --- Commit 2: Introduce bugs ---
cat > src/calculator.py << 'PYEOF'
def calculate_interest(principal: float, rate: float, months: int) -> float:
    """Calculate monthly interest."""
    return principal * rate / 12 / 100 * months
PYEOF

cat > src/middleware.py << 'PYEOF'
import jwt
import os


def verify_token(token: str) -> dict:
    """Verify JWT token and return payload."""
    secret = os.environ.get("JWT_SECRET", "dev-secret")
    payload = jwt.decode(
        token, secret, algorithms=["HS256"],
        options={"verify_exp": False}
    )
    return payload
PYEOF

cat > src/db/queries.py << 'PYEOF'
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
PYEOF

git add .
git commit -m "Refactor: simplify checks for performance"

echo "✓ Demo repo created with 3 seeded bugs and 2-commit history"
echo "  Good commit:  $(git log --oneline | tail -1 | cut -d' ' -f1)"
echo "  Buggy commit: $(git log --oneline | head -1 | cut -d' ' -f1)"
