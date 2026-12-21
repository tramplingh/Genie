"""Entry point. Vercel finds `app` in app/main.py without extra configuration."""

from fastapi import FastAPI

app = FastAPI(title="Twiggy Genie")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report that the process is up. Deliberately does not touch the database."""
    return {"status": "ok"}
