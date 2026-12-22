"""
Connecting AI apps, such as Claude or ChatGPT, which talk to Smidgen over MCP.

An app signs in with OAuth 2.1, the way MCP says to. It either registers
itself, or is known by the address of a document that describes it. It sends
the person to a page in Smidgen that asks whether to connect it, and swaps
the code it gets back for tokens. Apps that can't sign in, like most of the
ones for local models, use a key that the person makes instead.

Every secret is long and random, and only its hash is kept.
"""
import base64
import hashlib
import ipaddress
import re
import secrets
import socket
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Optional
from urllib.parse import unquote_plus, urlencode, urlsplit, urlunsplit

import httpx2
from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import settings
from .db import utcnow
from .models import AssistantClient, AssistantConnection, AssistantRequest, AssistantToken, User
from .security import hash_token

ACCESS_LENGTH = timedelta(hours=1)
REFRESH_LENGTH = timedelta(days=90)
# How long someone has to answer, and how long the app then has to use the code
REQUEST_LENGTH = timedelta(minutes=15)
CODE_LENGTH = timedelta(minutes=5)
# How long an app's description is used before it's read again
DESCRIPTION_AGE = timedelta(days=1)
# Apps that registered and were never connected are forgotten after this
UNUSED_CLIENT_AGE = timedelta(days=7)

# What an app can be allowed: to read, and to make changes
SCOPES = ("read", "write")
AUTH_METHODS = ("none", "client_secret_post", "client_secret_basic")
MAX_REDIRECT_URIS = 10


class OAuthError(Exception):
    """An error OAuth defines, such as invalid_grant, for the app rather than the person"""

    def __init__(self, error: str, description: str, status: int = 400):
        super().__init__(description)
        self.error = error
        self.description = description
        self.status = status

    def body(self) -> dict[str, str]:
        return {"error": self.error, "error_description": self.description}


# --- Where Smidgen is ---

def public_base(request: Request) -> str:
    """
    The address people reach Smidgen at, such as https://food.example.com.

    Behind a reverse proxy the app may see plain HTTP, so a proxy's word that
    the request came over HTTPS is taken too. Getting it wrong could only
    mislead whoever sent the request.
    """
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    secure = settings.force_https or request.url.scheme == "https" or forwarded == "https"
    host = request.headers.get("host") or request.url.netloc
    return f"{'https' if secure else request.url.scheme}://{host}"


def connector_base(request: Request) -> str:
    """Where AI apps reach Smidgen: CONNECTOR_URL, or else wherever the request came to"""
    return settings.connector_url or public_base(request)


def website_base(request: Request) -> str:
    """Where people sign in and say yes to an app: WEBSITE_URL, or else wherever the request came to"""
    return settings.website_url or public_base(request)


def connector_url(request: Request) -> str:
    """The address an AI app connects to"""
    return connector_base(request) + "/mcp"


def is_this_server(resource: str, request: Request) -> bool:
    """
    Whether an app means Smidgen when it says where it'll use its tokens.
    Only the host and path count, since a proxy may hide that it's HTTPS.
    """
    parts = urlsplit(resource)
    ours = urlsplit(connector_base(request))
    return parts.netloc.lower() == ours.netloc.lower() and parts.path.rstrip("/") in ("", "/mcp")


# --- Apps ---

def _secret() -> str:
    return secrets.token_urlsafe(32)


def is_loopback(host: Optional[str]) -> bool:
    return (host or "").lower() in ("localhost", "127.0.0.1", "::1", "[::1]")


def valid_redirect_uri(uri: Any) -> bool:
    """
    Where an app may be sent back to: an HTTPS address, this computer for an
    app that runs on it, or an app's own kind of address like
    com.example.app:/done. Never one that runs code, like javascript:.
    """
    if not isinstance(uri, str) or not uri or len(uri) > 2000 or "#" in uri:
        return False
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    scheme = parts.scheme.lower()
    if scheme == "https":
        return bool(parts.hostname)
    if scheme == "http":
        return is_loopback(parts.hostname)
    # An app's own scheme, which has to have a dot or be a name, like "cursor"
    blocked = ("javascript", "data", "file", "vbscript", "about", "blob", "ftp", "ws", "wss", "mailto", "tel", "sms")
    return bool(re.fullmatch(r"[a-z][a-z0-9+.-]*", scheme)) and scheme not in blocked


def matches_redirect(client: AssistantClient, uri: str) -> bool:
    """
    Whether an app registered this address. One on this computer may use any
    port, because apps that run here pick a free one each time.
    """
    if uri in client.redirect_uris:
        return True
    parts = urlsplit(uri)
    if parts.scheme != "http" or not is_loopback(parts.hostname):
        return False
    for registered in client.redirect_uris:
        other = urlsplit(registered)
        if other.scheme == "http" and is_loopback(other.hostname) and (other.hostname, other.path, other.query) == (
            parts.hostname, parts.path, parts.query
        ):
            return True
    return False


def _text(value: Any, longest: int) -> Optional[str]:
    if not isinstance(value, str):
        return None
    return value.strip()[:longest] or None


def register_client(db: Session, body: Any) -> dict[str, Any]:
    """Let an app register itself (RFC 7591), and say what it's now known by."""
    if not isinstance(body, dict):
        raise OAuthError("invalid_client_metadata", "Send the app's details as JSON.")
    uris = body.get("redirect_uris")
    if not isinstance(uris, list) or not uris or len(uris) > MAX_REDIRECT_URIS:
        raise OAuthError("invalid_redirect_uri", f"Give between 1 and {MAX_REDIRECT_URIS} redirect_uris.")
    if not all(valid_redirect_uri(uri) for uri in uris):
        raise OAuthError("invalid_redirect_uri", "A redirect URI must be HTTPS, this computer, or an app's own scheme.")
    method = body.get("token_endpoint_auth_method") or "client_secret_basic"
    if method not in AUTH_METHODS:
        methods = ", ".join(AUTH_METHODS)
        raise OAuthError("invalid_client_metadata", f"token_endpoint_auth_method must be one of {methods}.")
    grant_types = body.get("grant_types") or ["authorization_code", "refresh_token"]
    if not isinstance(grant_types, list) or "authorization_code" not in grant_types or not set(grant_types) <= {
        "authorization_code", "refresh_token"
    }:
        raise OAuthError("invalid_client_metadata", "grant_types can only be authorization_code and refresh_token.")
    response_types = body.get("response_types") or ["code"]
    if response_types != ["code"]:
        raise OAuthError("invalid_client_metadata", "response_types can only be code.")

    forget_unused_clients(db)
    secret = _secret() if method != "none" else None
    client = AssistantClient(
        id="app_" + secrets.token_urlsafe(16),
        name=_text(body.get("client_name"), 80) or urlsplit(uris[0]).hostname or "An AI app",
        redirect_uris=list(uris), auth_method=method, secret_hash=hash_token(secret) if secret else None,
        website=_text(body.get("client_uri"), 300),
    )
    db.add(client)
    db.commit()
    answer = {
        "client_id": client.id,
        "client_id_issued_at": int(client.created_at.timestamp()),
        "client_name": client.name,
        "redirect_uris": client.redirect_uris,
        "grant_types": grant_types,
        "response_types": ["code"],
        "token_endpoint_auth_method": method,
        "scope": " ".join(SCOPES),
    }
    if client.website:
        answer["client_uri"] = client.website
    if secret:
        answer |= {"client_secret": secret, "client_secret_expires_at": 0}
    return answer


def forget_unused_clients(db: Session) -> None:
    """Apps register each time they're set up, and many never finish. Those are forgotten after a week."""
    old = utcnow() - UNUSED_CLIENT_AGE
    used = select(AssistantConnection.client_id).where(AssistantConnection.client_id.is_not(None))
    db.execute(delete(AssistantClient).where(
        AssistantClient.created_at < old, AssistantClient.described.is_(False), AssistantClient.id.not_in(used)
    ))


def is_description_address(client_id: str) -> bool:
    """Whether an app's ID is the HTTPS address of a document that describes it"""
    parts = urlsplit(client_id)
    return parts.scheme == "https" and bool(parts.hostname) and parts.path not in ("", "/") and not (
        parts.username or parts.password or parts.fragment
    )


def _addresses(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Every address a name points to, IPv4 first, or none if it can't be looked up"""
    try:
        found = {info[4][0].split("%")[0] for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        return sorted((ipaddress.ip_address(address) for address in found), key=lambda ip: (ip.version, ip))
    except (OSError, UnicodeError, ValueError):
        return []


def _public_host(host: str) -> bool:
    """Whether every address a name points to is on the internet, so reading it can't reach this network"""
    addresses = _addresses(host)
    return bool(addresses) and all(address.is_global for address in addresses)


def private_address(host: str) -> Optional[str]:
    """
    The address a name points to if the internet can't reach it, such as
    192.168.1.20 or a VPN's 100.86.238.48. None if it can, or if it's unknown.
    """
    addresses = _addresses(host)
    if not addresses or any(address.is_global for address in addresses):
        return None
    return str(addresses[0])


def read_description(client_id: str) -> dict[str, Any]:
    """
    Read the document at an app's ID (a Client ID Metadata Document). Only
    from the internet, small, and quickly, since anyone can name an address.
    """
    host = urlsplit(client_id).hostname or ""
    if not _public_host(host):
        raise OAuthError("invalid_client", "The app's description isn't on the internet.")
    try:
        response = httpx2.get(client_id, timeout=5, follow_redirects=False, headers={"Accept": "application/json"})
    except httpx2.HTTPError as error:
        raise OAuthError("invalid_client", "The app's description couldn't be read.") from error
    if response.status_code != 200 or len(response.content) > 64 * 1024:
        raise OAuthError("invalid_client", "The app's description couldn't be read.")
    try:
        document = response.json()
    except ValueError as error:
        raise OAuthError("invalid_client", "The app's description isn't JSON.") from error
    if not isinstance(document, dict):
        raise OAuthError("invalid_client", "The app's description isn't JSON.")
    return document


def described_client(db: Session, client_id: str) -> AssistantClient:
    """An app known by its description's address, read again once a day"""
    client = db.get(AssistantClient, client_id)
    if client and utcnow() - client.checked_at < DESCRIPTION_AGE:
        return client
    document = read_description(client_id)
    uris = document.get("redirect_uris")
    if document.get("client_id") != client_id:
        raise OAuthError("invalid_client", "The app's description is for another app.")
    if not isinstance(uris, list) or not uris or len(uris) > MAX_REDIRECT_URIS or not all(
        valid_redirect_uri(uri) for uri in uris
    ):
        raise OAuthError("invalid_client", "The app's description has no usable redirect_uris.")
    if document.get("token_endpoint_auth_method", "none") != "none":
        raise OAuthError("invalid_client", "Smidgen only connects apps described with token_endpoint_auth_method none.")
    if client is None:
        client = AssistantClient(id=client_id, described=True, name="", redirect_uris=[])
        db.add(client)
    client.name = _text(document.get("client_name"), 80) or urlsplit(client_id).hostname or "An AI app"
    client.redirect_uris = list(uris)
    client.website = _text(document.get("client_uri"), 300)
    client.auth_method = "none"
    client.checked_at = utcnow()
    db.commit()
    return client


def find_client(db: Session, client_id: Optional[str]) -> AssistantClient:
    if not client_id or len(client_id) > 2000:
        raise OAuthError("invalid_client", "Say which app this is with client_id.", 401)
    if is_description_address(client_id):
        return described_client(db, client_id)
    client = db.get(AssistantClient, client_id)
    if client is None:
        raise OAuthError("invalid_client", "Smidgen doesn't know that app. Register it first.", 401)
    return client


def authenticate_client(db: Session, request: Request, form: dict[str, str]) -> AssistantClient:
    """The app that sent a request to the token or revocation endpoint, which proves who it is if it has a secret"""
    secret = form.get("client_secret")
    client_id = form.get("client_id")
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "basic":
        try:
            name, _, secret = base64.b64decode(value).decode().partition(":")
        except ValueError as error:
            raise OAuthError("invalid_client", "The Authorization header can't be read.", 401) from error
        # Basic authentication form-encodes the parts (RFC 6749, 2.3.1)
        client_id, secret = unquote_plus(name), unquote_plus(secret)
    client = find_client(db, client_id)
    if client.secret_hash:
        if not secret or not secrets.compare_digest(hash_token(secret), client.secret_hash):
            raise OAuthError("invalid_client", "The app's secret is wrong.", 401)
    return client


# --- Asking someone whether to connect an app ---

def start_request(db: Session, client: AssistantClient, params: dict[str, str], request: Request) -> AssistantRequest:
    """
    Check what an app asks for once it's known where to send it back, and keep
    it while the person decides. Raises an OAuthError to send back to the app.
    """
    if params.get("response_type") != "code":
        raise OAuthError("unsupported_response_type", "Smidgen only gives out codes: use response_type=code.")
    challenge = params.get("code_challenge") or ""
    if params.get("code_challenge_method") != "S256" or not re.fullmatch(r"[A-Za-z0-9_-]{43}", challenge):
        raise OAuthError("invalid_request", "Use PKCE, with a code_challenge and code_challenge_method=S256.")
    resource = params.get("resource")
    if resource and not is_this_server(resource, request):
        raise OAuthError("invalid_target", "The resource isn't this Smidgen server.")
    asked = (params.get("scope") or "").split()
    known = [scope for scope in asked if scope in SCOPES]
    db.execute(delete(AssistantRequest).where(AssistantRequest.created_at < utcnow() - REQUEST_LENGTH))
    row = AssistantRequest(
        id=secrets.token_urlsafe(16), client_id=client.id, redirect_uri=params["redirect_uri"],
        state=params.get("state"), code_challenge=challenge, resource=resource, issuer=connector_base(request),
        # Without a scope it may ask for anything, and the person decides
        wants_changes="write" in known or not known,
    )
    db.add(row)
    db.commit()
    return row


def back_to(uri: str, issuer: str, **params: Optional[str]) -> str:
    """The app's redirect URI with an answer added to it, and who gave it (RFC 9207)"""
    parts = urlsplit(uri)
    answer = urlencode({**{key: value for key, value in params.items() if value is not None}, "iss": issuer})
    query = f"{parts.query}&{answer}" if parts.query else answer
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def open_request(db: Session, request_id: str) -> Optional[AssistantRequest]:
    """A request that hasn't been answered and is still recent"""
    row = db.get(AssistantRequest, request_id)
    if row is None or row.user_id is not None or utcnow() - row.created_at > REQUEST_LENGTH:
        return None
    return row


def answer_request(db: Session, row: AssistantRequest, user: User, allow: bool, can_change: bool) -> str:
    """Where to send the person: back to the app, with a code or with a no"""
    if not allow:
        db.delete(row)
        db.commit()
        return back_to(row.redirect_uri, row.issuer, error="access_denied",
                       error_description="The app wasn't connected.", state=row.state)
    code = _secret()
    row.user_id = user.id
    row.can_change = can_change and row.wants_changes
    row.code_hash = hash_token(code)
    row.code_expires_at = utcnow() + CODE_LENGTH
    db.commit()
    return back_to(row.redirect_uri, row.issuer, code=code, state=row.state)


# --- Tokens ---

def pkce_matches(verifier: str, challenge: str) -> bool:
    if not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier):
        return False
    digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return secrets.compare_digest(digest, challenge)


def _issue(db: Session, connection: AssistantConnection) -> dict[str, Any]:
    access, refresh = "sm_at_" + _secret(), "sm_rt_" + _secret()
    now = utcnow()
    db.execute(delete(AssistantToken).where(
        AssistantToken.connection_id == connection.id, AssistantToken.expires_at < now
    ))
    db.add_all([
        AssistantToken(token_hash=hash_token(access), connection_id=connection.id, kind="access",
                       expires_at=now + ACCESS_LENGTH),
        AssistantToken(token_hash=hash_token(refresh), connection_id=connection.id, kind="refresh",
                       expires_at=now + REFRESH_LENGTH),
    ])
    db.commit()
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": int(ACCESS_LENGTH.total_seconds()),
        "refresh_token": refresh,
        "scope": "read write" if connection.can_change else "read",
    }


def swap_code(db: Session, client: AssistantClient, form: dict[str, str], request: Request) -> dict[str, Any]:
    """Tokens for the code an app got back after a yes"""
    code = form.get("code") or ""
    row = db.scalar(select(AssistantRequest).where(AssistantRequest.code_hash == hash_token(code))) if code else None
    if row is None or row.code_expires_at is None or row.code_expires_at < utcnow() or row.client_id != client.id:
        raise OAuthError("invalid_grant", "That code isn't valid anymore. Connect the app again.")
    # A code works once
    db.delete(row)
    db.commit()
    if form.get("redirect_uri", row.redirect_uri) != row.redirect_uri:
        raise OAuthError("invalid_grant", "The redirect_uri isn't the one the code was asked for with.")
    if not pkce_matches(form.get("code_verifier") or "", row.code_challenge):
        raise OAuthError("invalid_grant", "The code_verifier doesn't match the code_challenge.")
    resource = form.get("resource")
    if resource and not is_this_server(resource, request):
        raise OAuthError("invalid_target", "The resource isn't this Smidgen server.")
    user = db.get(User, row.user_id)
    if user is None:
        raise OAuthError("invalid_grant", "The account that said yes is gone.")
    # Connecting the same app again keeps one connection, with what was just allowed
    connection = db.scalar(select(AssistantConnection).where(
        AssistantConnection.user_id == user.id, AssistantConnection.client_id == client.id
    ))
    if connection is None:
        connection = AssistantConnection(user_id=user.id, client_id=client.id, name=client.name)
        db.add(connection)
    connection.can_change = row.can_change
    connection.name = client.name
    db.flush()
    return _issue(db, connection)


def refresh_tokens(db: Session, client: AssistantClient, form: dict[str, str]) -> dict[str, Any]:
    """New tokens for a refresh token, which can then not be used again"""
    token = form.get("refresh_token") or ""
    found = db.get(AssistantToken, hash_token(token)) if token else None
    connection = db.get(AssistantConnection, found.connection_id) if found else None
    if found is None or found.kind != "refresh" or connection is None or connection.client_id != client.id:
        raise OAuthError("invalid_grant", "That refresh token isn't valid. Connect the app again.")
    if found.expires_at < utcnow():
        db.delete(found)
        db.commit()
        raise OAuthError("invalid_grant", "That refresh token has expired. Connect the app again.")
    db.delete(found)
    return _issue(db, connection)


def revoke(db: Session, client: AssistantClient, token: str) -> None:
    """Forget a token that an app no longer wants (RFC 7009). A refresh token takes its connection's tokens along."""
    found = db.get(AssistantToken, hash_token(token)) if token else None
    connection = db.get(AssistantConnection, found.connection_id) if found else None
    if found is None or connection is None or connection.client_id != client.id:
        return
    if found.kind == "refresh":
        db.execute(delete(AssistantToken).where(AssistantToken.connection_id == connection.id))
    else:
        db.delete(found)
    db.commit()


# --- Who's asking, at the connector ---

@dataclass(frozen=True)
class Caller:
    user_id: int
    connection_id: int
    can_change: bool


def caller_for(db: Session, token: Optional[str]) -> tuple[Optional[Caller], bool]:
    """The connection a token or key belongs to, and whether it was a token that expired"""
    if not token:
        return None, False
    hashed = hash_token(token)
    now = utcnow()
    found = db.get(AssistantToken, hashed)
    if found is not None:
        if found.kind != "access":
            return None, False
        if found.expires_at < now:
            return None, True
        connection = db.get(AssistantConnection, found.connection_id)
    else:
        connection = db.scalar(select(AssistantConnection).where(AssistantConnection.key_hash == hashed))
    if connection is None:
        return None, False
    # Without a write on every request
    if connection.last_used_at is None or now - connection.last_used_at > timedelta(minutes=5):
        connection.last_used_at = now
        db.commit()
    return Caller(connection.user_id, connection.id, connection.can_change), False


# --- What someone sees in Settings ---

def describe_connection(connection: AssistantConnection, client: Optional[AssistantClient]) -> dict[str, Any]:
    website = client.website if client else None
    return {
        "id": connection.id,
        "name": connection.name,
        "kind": "key" if connection.key_hash else "app",
        # Where an app that described itself lives, such as claude.ai
        "from": urlsplit(client.id).hostname if client and client.described else (
            urlsplit(website).hostname if website else None
        ),
        "can_change": connection.can_change,
        "created_at": connection.created_at,
        "last_used_at": connection.last_used_at,
    }


def connections_of(db: Session, user: User) -> list[dict[str, Any]]:
    rows = db.execute(
        select(AssistantConnection, AssistantClient)
        .outerjoin(AssistantClient, AssistantConnection.client_id == AssistantClient.id)
        .where(AssistantConnection.user_id == user.id).order_by(AssistantConnection.created_at)
    ).all()
    return [describe_connection(connection, client) for connection, client in rows]


def make_key(db: Session, user: User, name: str, can_change: bool) -> tuple[AssistantConnection, str]:
    key = "sm_ai_" + _secret()
    connection = AssistantConnection(user_id=user.id, name=name, can_change=can_change, key_hash=hash_token(key))
    db.add(connection)
    db.commit()
    return connection, key

