"""The server: the API under /api, and the front end everywhere else."""
import logging
import mimetypes
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.middleware.gzip import GZipMiddleware
from starlette.routing import Route

from . import __version__, connector, db
from .about import ABOUT, fact_sheet
from .config import settings
from .models import User
from .nutrients import GROUPS, NUTRIENTS
from .routes import accounts, assistants, diary, foods, mealie, phone, profile, recipes, shortages, trends
from .security import current_admin, current_user
from .sources import usda

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
# One line for every request to Mealie or a food database is too many
logging.getLogger("httpx2").setLevel(logging.WARNING)
# Nor one for every request from an AI app
logging.getLogger("mcp").setLevel(logging.WARNING)

# Python doesn't know this one, and the Docker image has no list of its own
mimetypes.add_type("font/woff2", ".woff2")

# Requests bigger than this are refused. A phone's first delivery can be large.
MAX_BODY_BYTES = 25 * 1024 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.migrate()
    if settings.load_foods:
        usda.load_in_background()
    async with connector.running():
        yield


app = FastAPI(title="Smidgen", version=__version__, lifespan=lifespan, docs_url="/api/docs",
              openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# The front end only loads its own files. 'wasm-unsafe-eval' lets the barcode
# reader, which is WebAssembly, run; it doesn't allow eval().
CONTENT_SECURITY_POLICY = "; ".join((
    "default-src 'self'",
    "script-src 'self' 'wasm-unsafe-eval'",
    "style-src 'self'",
    "img-src 'self' data: blob:",
    "media-src 'self' blob:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
))


# What AI apps reach from anywhere, including a page in a browser. They sign in
# with tokens, not cookies, so no website can use someone's session through them.
OPEN_TO_ANY_SITE = {
    "/mcp", "/oauth/token", "/oauth/register", "/oauth/revoke", "/.well-known/oauth-authorization-server",
    "/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp",
}
CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Authorization, Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version, "
                                    "Last-Event-ID, X-API-Key",
    "Access-Control-Expose-Headers": "WWW-Authenticate, Mcp-Session-Id, MCP-Protocol-Version",
    "Access-Control-Max-Age": "86400",
}


def only_for_ai_apps(request: Request) -> bool:
    """
    Whether the request came to the connector's own address, where nothing but
    what AI apps need answers. That address can be on the internet while the
    rest of Smidgen isn't.
    """
    return settings.connector_apart and request.url.hostname == urlsplit(settings.connector_url).hostname


@app.middleware("http")
async def protect(request: Request, call_next):
    open_to_all = request.url.path in OPEN_TO_ANY_SITE
    if not open_to_all and only_for_ai_apps(request):
        return PlainTextResponse("Only AI apps connect here. Open Smidgen at its own address.", status_code=404)
    if open_to_all and request.method == "OPTIONS":
        return Response(status_code=204, headers=CORS_HEADERS)
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse({"detail": "That's too much data to send at once."}, status_code=413)
    response = await call_next(request)
    headers = response.headers
    headers.setdefault("X-Content-Type-Options", "nosniff")
    headers.setdefault("Referrer-Policy", "same-origin")
    headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
    # FastAPI's own documentation page loads its scripts from elsewhere
    if request.url.path != "/api/docs":
        headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
    if request.url.path.startswith("/api/"):
        headers.setdefault("Cache-Control", "no-store")
    if settings.force_https:
        headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if open_to_all:
        headers.update(CORS_HEADERS)
    return response


@app.exception_handler(RequestValidationError)
async def explain_invalid_request(_request: Request, error: RequestValidationError) -> JSONResponse:
    """Turn the first problem Pydantic found into a sentence the front end can show."""
    problem = error.errors()[0]
    field = next((str(part) for part in reversed(problem["loc"]) if isinstance(part, str) and part != "body"), "")
    message = problem["msg"].removeprefix("Value error, ")
    message = message[:1].upper() + message[1:]
    label = field.replace("_", " ").capitalize()
    text = message if problem["type"] == "value_error" or not label else f"{label}: {message[:1].lower()}{message[1:]}"
    return JSONResponse({"detail": text.rstrip(".") + ".", "field": field}, status_code=422)


for module in (accounts, profile, foods, recipes, diary, trends, shortages, phone, mealie, assistants):
    app.include_router(module.router)
app.include_router(assistants.oauth)
# The MCP server, which checks each request's token itself
app.router.routes.append(Route("/mcp", endpoint=connector.Connector(), methods=["GET", "POST", "DELETE"]))


@app.get("/api/nutrients", tags=["reference"])
def list_nutrients() -> dict:
    """Every nutrient the app tracks, in the order to show them."""
    return {
        "groups": [{"key": key, "name": name} for key, name in GROUPS],
        "nutrients": [
            {
                "key": n.key, "name": n.name, "unit": n.unit, "group": n.group,
                "parent": n.parent, "daily_value": n.daily_value,
                # What it does, for the panel that opens when it's picked
                "about": ABOUT[n.key], "fact_sheet": fact_sheet(n.key),
            }
            for n in NUTRIENTS
        ],
    }


@app.post("/api/load-foods", status_code=202, tags=["reference"])
def load_foods(_: User = Depends(current_admin)) -> dict:
    """Try again after the USDA foods couldn't be loaded."""
    usda.load_in_background()
    return {"status": "loading"}


@app.api_route("/health", methods=["GET", "HEAD"], include_in_schema=False)
def health() -> PlainTextResponse:
    """For Docker's health check."""
    with db.engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")
    return PlainTextResponse("ok")


@app.get("/api/{path:path}", include_in_schema=False)
def unknown_api_path(path: str, _: User = Depends(current_user)):
    raise HTTPException(404, "There's nothing at that address.")


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def front_end(path: str) -> FileResponse:
    """The front end's files, and its page for every other address, which it handles itself."""
    # Apps look for these, and a page instead of a 404 would confuse them
    if path.startswith((".well-known/", "oauth/", "mcp/")):
        raise HTTPException(404, "Not found.")
    root = settings.static_dir.resolve()
    file = (root / path).resolve()
    if path and file.is_file() and file.is_relative_to(root):
        # Files in assets/ have a hash in their name, so they never change
        forever = path.startswith("assets/")
        return FileResponse(file, headers={
            "Cache-Control": "public, max-age=31536000, immutable" if forever else "no-cache"
        })
    page = root / "index.html"
    if path.startswith("assets/") or not page.is_file():
        raise HTTPException(404, "Not found.")
    return FileResponse(page, headers={"Cache-Control": "no-cache"})
