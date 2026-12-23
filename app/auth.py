"""Bearer tokens. The token itself is shown once; the database keeps only its hash."""

import hashlib
import secrets
from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg import Connection
from psycopg.rows import DictRow

from app.db import connect
from app.users import User

EVAL_TOKEN_LIFETIME = timedelta(days=7)


def hash_token(token: str) -> str:
    # A fast hash is enough here: the token is 256 random bits, so it cannot be guessed the way
    # a password can.
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(conn: Connection[DictRow], user_id: UUID, lifetime: timedelta) -> str:
    token = secrets.token_urlsafe(32)
    conn.execute(
        "insert into api_tokens (token_hash, user_id, expires_at) values (%s, %s, now() + %s)",
        (hash_token(token), user_id, lifetime),
    )
    return token


def find_user(conn: Connection[DictRow], token: str) -> User | None:
    """Return the token's owner, or None if the token is unknown or expired."""
    row = conn.execute(
        """
        select users.* from api_tokens join users on users.id = api_tokens.user_id
        where token_hash = %s and (expires_at is null or expires_at > now())
        """,
        (hash_token(token),),
    ).fetchone()
    return User.model_validate(row) if row else None


bearer = HTTPBearer(auto_error=False, description="Get one from POST /api/eval/token")


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    """FastAPI dependency: the signed-in user, or a 401."""
    user = None
    if credentials:
        with connect() as conn:
            user = find_user(conn, credentials.credentials)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Missing, invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User, Depends(current_user)]
