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
