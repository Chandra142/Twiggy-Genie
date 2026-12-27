from contextlib import asynccontextmanager
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import SessionLocal, init_db
from app.mcp.server import create_authenticated_mcp_asgi, mcp
from app.models import Restaurant
from app.routes import auth, chat, commerce


class NormalizeMCPPathMiddleware:
    """Rewrite /mcp -> /mcp/ without a 307 redirect so POST MCP clients work directly."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path") == "/mcp":
            scope = dict(scope)
            scope["path"] = "/mcp/"
            scope["raw_path"] = b"/mcp/"
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.seed_on_startup:
        with SessionLocal() as db:
            if db.query(Restaurant).count() == 0:
                scripts_dir = str(Path(__file__).resolve().parent.parent / "scripts")
                if scripts_dir not in sys.path:
                    sys.path.insert(0, scripts_dir)
                from seed import seed_database  # noqa: E402

                seed_database(db)

    # Required so FastMCP's Streamable HTTP session manager runs inside FastAPI.
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered safe food ordering API and remote Streamable HTTP MCP server.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)

app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(chat.router)


@app.get("/health", tags=["system"])
def health_check():
    return {
        "status": "ok",
        "service": "twiggy-genie-api",
        "mcp_endpoint": "/mcp",
        "llm_configured": bool(settings.effective_llm_api_key),
        "llm_model": settings.effective_llm_model,
    }


@app.get("/", tags=["system"])
def root():
    return {
        "name": "Twiggy Genie API",
        "docs": "/docs",
        "health": "/health",
        "mcp": "/mcp",
    }


# Mount the real authenticated Streamable HTTP MCP server at /mcp.
app.mount("/mcp", create_authenticated_mcp_asgi())

# Wrap with pure ASGI path normalization so POST /mcp never triggers a 307 redirect.
app.add_middleware(NormalizeMCPPathMiddleware)
