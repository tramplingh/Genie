"""Entry point. Vercel finds `app` in app/main.py without extra configuration."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.routing import Route

from app.auth import EVAL_TOKEN_LIFETIME, CurrentUser, issue_token
from app.db import connect
from app.mcp_server import mcp, mcp_app
from app.users import EvalProfile, User, create_eval_user


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)

# Both spellings are routes because a redirect from /mcp/ could drop the token on the way.
app.router.routes += [Route("/mcp", mcp_app), Route("/mcp/", mcp_app)]


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report that the process is up. Deliberately does not touch the database."""
    return {"status": "ok"}


@app.post("/api/eval/token")
def eval_token(profile: EvalProfile) -> dict[str, str]:
    """Create a fresh user with this profile and return their bearer token.

    Open to anyone, because the organizers' tests call it. It can only create new, empty users;
    it never returns a token for an existing one.
    """
    # The block commits before the token is returned, so the token works immediately.
    with connect() as conn:
        user_id = create_eval_user(conn, profile)
        token = issue_token(conn, user_id, EVAL_TOKEN_LIFETIME)
    return {"token": token}


@app.get("/api/me")
def me(user: CurrentUser) -> User:
    """The signed-in user's profile."""
    return user
