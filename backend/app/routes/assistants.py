"""
Where AI apps sign in, and where people connect them.

The OAuth endpoints and discovery documents are at the addresses MCP clients
look for. The website's API lists connected apps, disconnects them, makes keys
for apps that can't sign in, and answers an app's request to be connected.
"""
import json
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import assistants
from ..assistants import AUTH_METHODS, SCOPES, OAuthError, connector_base, connector_url, website_base
from ..config import settings
from ..db import get_db
from ..models import AssistantClient, AssistantConnection, User
from ..schemas import AssistantAnswer, AssistantKeyIn
from ..security import client_address, current_user, rate_limits

DOCS = "https://github.com/adbsmith/smidgen/blob/release/docs/ai-assistants.md"
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

oauth = APIRouter(tags=["ai assistants"], include_in_schema=False)
router = APIRouter(prefix="/api/assistants", tags=["ai assistants"])


def oauth_error(error: OAuthError) -> JSONResponse:
    return JSONResponse(error.body(), status_code=error.status, headers=NO_STORE)


# --- Discovery ---

@oauth.get("/.well-known/oauth-protected-resource")
@oauth.get("/.well-known/oauth-protected-resource/mcp")
def resource_metadata(request: Request) -> JSONResponse:
    """What the connector is and who gives out its tokens (RFC 9728)"""
    base = connector_base(request)
    return JSONResponse({
        "resource": base + "/mcp",
        "authorization_servers": [base],
        "scopes_supported": list(SCOPES),
        "bearer_methods_supported": ["header"],
        "resource_name": "Smidgen",
        "resource_documentation": DOCS,
    })


@oauth.get("/.well-known/oauth-authorization-server")
def server_metadata(request: Request) -> JSONResponse:
    """How to sign in (RFC 8414). People say yes on the website, which may be at another address than the rest."""
    base = connector_base(request)
    return JSONResponse({
        "issuer": base,
        "authorization_endpoint": website_base(request) + "/oauth/authorize",
        "token_endpoint": base + "/oauth/token",
        "registration_endpoint": base + "/oauth/register",
        "revocation_endpoint": base + "/oauth/revoke",
        "scopes_supported": list(SCOPES),
        "response_types_supported": ["code"],
        "response_modes_supported": ["query"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "token_endpoint_auth_methods_supported": list(AUTH_METHODS),
        "revocation_endpoint_auth_methods_supported": list(AUTH_METHODS),
        "code_challenge_methods_supported": ["S256"],
        "client_id_metadata_document_supported": True,
        "authorization_response_iss_parameter_supported": True,
        "service_documentation": DOCS,
    })


# --- OAuth ---

async def read_form(request: Request) -> dict[str, str]:
    """A form, as OAuth sends it. Some apps send JSON instead, which is taken too."""
    body = (await request.body()).decode(errors="replace")
    if "json" in request.headers.get("content-type", ""):
        try:
            data = json.loads(body)
        except ValueError:
            return {}
        return {key: str(value) for key, value in data.items() if isinstance(value, (str, int))} if isinstance(
            data, dict
        ) else {}
    return dict(parse_qsl(body, keep_blank_values=True))


@oauth.post("/oauth/register")
async def register(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    """An app registers itself (RFC 7591)"""
    limiter = rate_limits["register"]
    address = client_address(request)
    limiter.check(address)
    limiter.record(address)
    try:
        body = await request.json()
    except ValueError:
        body = None
    try:
        return JSONResponse(assistants.register_client(db, body), status_code=201, headers=NO_STORE)
    except OAuthError as error:
        return oauth_error(error)


@oauth.get("/oauth/authorize")
def authorize(request: Request, db: Session = Depends(get_db)) -> RedirectResponse:
    """
    An app sends someone here to ask whether to connect it. Until it's clear
    where the app can be sent back to, problems are shown on Smidgen's page.
    """
    params = dict(request.query_params)
    try:
        client = assistants.find_client(db, params.get("client_id"))
    except OAuthError:
        return RedirectResponse("/connect?problem=unknown-app", status_code=302)
    redirect_uri = params.get("redirect_uri") or (client.redirect_uris[0] if len(client.redirect_uris) == 1 else "")
    if not redirect_uri or not assistants.matches_redirect(client, redirect_uri):
        return RedirectResponse("/connect?problem=wrong-address", status_code=302)
    params["redirect_uri"] = redirect_uri
    try:
        row = assistants.start_request(db, client, params, request)
    except OAuthError as error:
        back = assistants.back_to(redirect_uri, connector_base(request), error=error.error,
                                  error_description=error.description, state=params.get("state"))
        return RedirectResponse(back, status_code=302)
    return RedirectResponse(f"/connect/{row.id}", status_code=302)


@oauth.post("/oauth/token")
async def token(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    """Tokens for a code, or for a refresh token"""
    form = await read_form(request)
    try:
        client = assistants.authenticate_client(db, request, form)
        grant = form.get("grant_type")
        if grant == "authorization_code":
            tokens = assistants.swap_code(db, client, form, request)
        elif grant == "refresh_token":
            tokens = assistants.refresh_tokens(db, client, form)
        else:
            raise OAuthError("unsupported_grant_type", "Use authorization_code or refresh_token.")
    except OAuthError as error:
        return oauth_error(error)
    return JSONResponse(tokens, headers=NO_STORE)


@oauth.post("/oauth/revoke")
async def revoke(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    """An app gives up a token (RFC 7009). Unknown tokens are fine too."""
    form = await read_form(request)
    try:
        client = assistants.authenticate_client(db, request, form)
    except OAuthError as error:
        return oauth_error(error)
    assistants.revoke(db, client, form.get("token") or "")
    return JSONResponse({}, headers=NO_STORE)


# --- The website ---

@router.get("")
def list_connections(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """The address to connect apps to, and the apps and keys someone has connected"""
    address = connector_url(request)
    return {
        "address": address,
        # Whether the connector has an address of its own, set by whoever runs Smidgen
        "apart": settings.connector_apart,
        # So the page can say that Claude's servers can't reach a private address. Not for an address set on
        # purpose: inside a VPN, a name can point to a private address that the internet sees another way.
        "private_address": None if settings.connector_apart else assistants.private_address(
            urlsplit(address).hostname or ""
        ),
        "connections": assistants.connections_of(db, user),
    }


@router.delete("/{connection_id}", status_code=204)
def disconnect(connection_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    """Disconnect an app or delete a key. Its tokens go with it."""
    row = db.get(AssistantConnection, connection_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "That app isn't connected anymore.")
    db.delete(row)
    db.commit()


@router.post("/keys", status_code=201)
def make_key(body: AssistantKeyIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """A key for an app that can't sign in. It's shown this once."""
    connection, key = assistants.make_key(db, user, body.name, body.can_change)
    return {**assistants.describe_connection(connection, None), "key": key}


def _request(db: Session, request_id: str) -> Any:
    row = assistants.open_request(db, request_id)
    if row is None:
        raise HTTPException(404, "This request to connect an app has expired. Go back to the app and connect again.")
    return row


@router.get("/requests/{request_id}")
def read_request(request_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """What an app that wants to be connected is, for the page that asks"""
    row = _request(db, request_id)
    client = db.get(AssistantClient, row.client_id)
    connected = db.scalar(select(AssistantConnection.id).where(
        AssistantConnection.user_id == user.id, AssistantConnection.client_id == row.client_id
    ))
    returns_to = urlsplit(row.redirect_uri)
    # Where an app that describes itself lives says who it is, if the answer goes to a web address. Any program on a
    # computer can wait at a local address, or at an app's own scheme, and say it's that app.
    checked = client.described and returns_to.scheme == "https"
    return {
        "app": client.name,
        "from": urlsplit(client.id).hostname if checked else None,
        "website": client.website,
        "returns_to": returns_to.hostname or f"{returns_to.scheme}:",
        "wants_changes": row.wants_changes,
        "connected": connected is not None,
    }


@router.post("/requests/{request_id}")
def answer_request(
    request_id: str, body: AssistantAnswer, user: User = Depends(current_user), db: Session = Depends(get_db),
) -> dict:
    """Yes or no. The answer is where to send the browser: back to the app."""
    row = _request(db, request_id)
    return {"redirect": assistants.answer_request(db, row, user, body.allow, body.can_change)}
