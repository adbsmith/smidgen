"""AI apps signing in with OAuth, people connecting and disconnecting them, and keys."""
import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app import assistants, config
from app.config import settings
from app.main import app

CLAUDE = "https://claude.ai/api/mcp/auth_callback"
VERIFIER = "a-verifier-that-is-long-enough-to-be-valid-0123456789"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")
ACCEPT = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}


@pytest.fixture
def apps():
    """Whatever isn't the website: an AI app's own requests, with the app running so /mcp works"""
    with TestClient(app, base_url="https://food.example.com", follow_redirects=False) as c:
        yield c


def register(apps, **details):
    body = {"redirect_uris": [CLAUDE], "client_name": "Claude", "token_endpoint_auth_method": "none", **details}
    answer = apps.post("/oauth/register", json=body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def ask(apps, client_id, **params):
    """An app sends the person to Smidgen. Where it goes next."""
    query = {
        "response_type": "code", "client_id": client_id, "redirect_uri": CLAUDE, "state": "xyz",
        "code_challenge": CHALLENGE, "code_challenge_method": "S256", **params,
    }
    answer = apps.get("/oauth/authorize", params={k: v for k, v in query.items() if v is not None})
    assert answer.status_code == 302
    return answer.headers["location"]


def query_of(location):
    return {key: values[0] for key, values in parse_qs(urlsplit(location).query).items()}


def connect(apps, client, can_change=True, client_id=None, **params):
    """The whole dance: register, ask, say yes, and swap the code for tokens"""
    client_id = client_id or register(apps)["client_id"]
    location = ask(apps, client_id, **params)
    request_id = location.removeprefix("/connect/")
    answer = client.post(f"/api/assistants/requests/{request_id}", json={"allow": True, "can_change": can_change})
    assert answer.status_code == 200, answer.text
    code = query_of(answer.json()["redirect"])["code"]
    tokens = apps.post("/oauth/token", data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": CLAUDE, "client_id": client_id,
        "code_verifier": VERIFIER,
    })
    assert tokens.status_code == 200, tokens.text
    return client_id, tokens.json()


def call(apps, token, tool, arguments=None):
    answer = apps.post("/mcp", headers={"Authorization": f"Bearer {token}", **ACCEPT}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments or {}},
    })
    assert answer.status_code == 200, answer.text
    return answer.json()["result"]


# --- Finding out how to sign in ---

def test_the_documents_that_say_how_to_sign_in(apps):
    resource = apps.get("/.well-known/oauth-protected-resource/mcp").json()
    assert resource["resource"] == "https://food.example.com/mcp"
    assert resource["authorization_servers"] == ["https://food.example.com"]
    assert apps.get("/.well-known/oauth-protected-resource").json() == resource
    server = apps.get("/.well-known/oauth-authorization-server").json()
    assert server["issuer"] == "https://food.example.com"
    assert server["authorization_endpoint"] == "https://food.example.com/oauth/authorize"
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["client_id_metadata_document_supported"] is True
    # Others aren't the website's page
    assert apps.get("/.well-known/openid-configuration").status_code == 404


def test_behind_a_proxy_the_address_is_https(monkeypatch):
    plain = TestClient(app, base_url="http://food.example.com")
    assert plain.get("/.well-known/oauth-authorization-server").json()["issuer"] == "http://food.example.com"
    proxied = plain.get("/.well-known/oauth-authorization-server", headers={"X-Forwarded-Proto": "https"})
    assert proxied.json()["issuer"] == "https://food.example.com"
    monkeypatch.setattr(settings, "force_https", True)
    assert plain.get("/.well-known/oauth-authorization-server").json()["issuer"] == "https://food.example.com"


def test_the_connector_says_how_to_sign_in(apps):
    answer = apps.post("/mcp", headers=ACCEPT, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert answer.status_code == 401
    challenge = answer.headers["www-authenticate"]
    assert 'resource_metadata="https://food.example.com/.well-known/oauth-protected-resource/mcp"' in challenge
    wrong = apps.post("/mcp", headers={"Authorization": "Bearer nonsense", **ACCEPT}, json={})
    assert wrong.status_code == 401 and 'error="invalid_token"' in wrong.headers["www-authenticate"]


def test_apps_in_a_browser_can_reach_it(apps):
    answer = apps.options("/oauth/token", headers={"Origin": "https://inspector.example", "Access-Control-Request-Method": "POST"})
    assert answer.status_code == 204 and answer.headers["access-control-allow-origin"] == "*"
    assert apps.get("/.well-known/oauth-authorization-server").headers["access-control-allow-origin"] == "*"
    # But not the website's own API
    assert "access-control-allow-origin" not in apps.get("/api/session").headers


# --- Registering ---

def test_an_app_registers_itself(apps):
    details = register(apps)
    assert details["client_id"].startswith("app_") and "client_secret" not in details
    assert details["redirect_uris"] == [CLAUDE] and details["token_endpoint_auth_method"] == "none"
    confidential = register(apps, token_endpoint_auth_method="client_secret_post")
    assert confidential["client_secret"]


@pytest.mark.parametrize("body", [
    {"client_name": "No addresses"},
    {"redirect_uris": ["javascript:alert(1)"]},
    {"redirect_uris": ["http://evil.example/callback"]},
    {"redirect_uris": [CLAUDE], "token_endpoint_auth_method": "private_key_jwt"},
    {"redirect_uris": [CLAUDE], "grant_types": ["client_credentials"]},
    {"redirect_uris": [CLAUDE], "response_types": ["token"]},
])
def test_what_an_app_cant_register(apps, body):
    answer = apps.post("/oauth/register", json=body)
    assert answer.status_code == 400 and answer.json()["error"].startswith("invalid_")


def test_apps_on_this_computer_and_with_their_own_scheme(apps):
    details = register(apps, redirect_uris=["http://127.0.0.1:33418/callback", "cursor://anysphere.cursor/oauth"])
    # One on this computer may come back on another port
    location = ask(apps, details["client_id"], redirect_uri="http://127.0.0.1:50211/callback")
    assert location.startswith("/connect/")


def test_registering_has_a_limit(apps):
    for _ in range(20):
        register(apps)
    assert apps.post("/oauth/register", json={"redirect_uris": [CLAUDE]}).status_code == 429


# --- Asking ---

def test_what_smidgen_shows_when_it_cant_send_someone_back(apps):
    assert ask(apps, "app_unknown") == "/connect?problem=unknown-app"
    client_id = register(apps)["client_id"]
    assert ask(apps, client_id, redirect_uri="https://evil.example/callback") == "/connect?problem=wrong-address"


def test_what_an_app_hears_when_it_asks_wrong(apps):
    client_id = register(apps)["client_id"]
    no_pkce = query_of(ask(apps, client_id, code_challenge=None, code_challenge_method=None))
    assert no_pkce["error"] == "invalid_request" and no_pkce["state"] == "xyz"
    assert no_pkce["iss"] == "https://food.example.com"
    assert query_of(ask(apps, client_id, response_type="token"))["error"] == "unsupported_response_type"
    assert query_of(ask(apps, client_id, resource="https://elsewhere.example/mcp"))["error"] == "invalid_target"


def test_the_page_that_asks(apps, client, anonymous):
    client_id = register(apps)["client_id"]
    request_id = ask(apps, client_id, scope="read write").removeprefix("/connect/")
    assert anonymous.get(f"/api/assistants/requests/{request_id}").status_code == 401
    assert client.get(f"/api/assistants/requests/{request_id}").json() == {
        "app": "Claude", "from": None, "website": None, "returns_to": "claude.ai", "wants_changes": True,
        "connected": False,
    }
    reader = ask(apps, client_id, scope="read").removeprefix("/connect/")
    assert client.get(f"/api/assistants/requests/{reader}").json()["wants_changes"] is False
    assert client.get("/api/assistants/requests/nonsense").status_code == 404


def test_saying_no(apps, client):
    client_id = register(apps)["client_id"]
    request_id = ask(apps, client_id).removeprefix("/connect/")
    answer = client.post(f"/api/assistants/requests/{request_id}", json={"allow": False})
    assert query_of(answer.json()["redirect"]) == {
        "error": "access_denied", "error_description": "The app wasn't connected.", "state": "xyz",
        "iss": "https://food.example.com",
    }
    # It can't be answered twice
    assert client.post(f"/api/assistants/requests/{request_id}", json={"allow": True}).status_code == 404


def test_a_yes_can_only_come_from_the_app(apps, client):
    """The page's answer needs the header that only Smidgen's own pages send"""
    request_id = ask(apps, register(apps)["client_id"]).removeprefix("/connect/")
    answer = client.post(f"/api/assistants/requests/{request_id}", json={"allow": True},
                         headers={"X-Requested-With": ""})
    assert answer.status_code == 403


# --- Tokens ---

def test_connecting_an_app(apps, client):
    client_id, tokens = connect(apps, client)
    assert tokens["token_type"] == "Bearer" and tokens["expires_in"] == 3600 and tokens["scope"] == "read write"
    assert tokens["access_token"].startswith("sm_at_") and tokens["refresh_token"].startswith("sm_rt_")
    result = call(apps, tokens["access_token"], "get_targets")
    assert result["isError"] is False and result["structuredContent"]["about_the_user"]["diet"] == "everything"
    listed = client.get("/api/assistants").json()
    assert listed["address"] == "http://testserver/mcp"
    assert [(c["name"], c["kind"], c["can_change"]) for c in listed["connections"]] == [("Claude", "app", True)]
    assert listed["connections"][0]["last_used_at"] is not None


def test_codes_work_once_and_only_with_the_verifier(apps, client):
    client_id = register(apps)["client_id"]
    request_id = ask(apps, client_id).removeprefix("/connect/")
    redirect = client.post(f"/api/assistants/requests/{request_id}", json={"allow": True}).json()["redirect"]
    code = query_of(redirect)["code"]
    swap = {"grant_type": "authorization_code", "code": code, "redirect_uri": CLAUDE, "client_id": client_id}
    wrong = apps.post("/oauth/token", data={**swap, "code_verifier": "x" * 50})
    assert wrong.status_code == 400 and wrong.json()["error"] == "invalid_grant"
    # Even the right verifier is too late now
    again = apps.post("/oauth/token", data={**swap, "code_verifier": VERIFIER})
    assert again.json()["error"] == "invalid_grant"


def test_a_code_is_for_the_app_that_asked(apps, client):
    first, other = register(apps)["client_id"], register(apps)["client_id"]
    request_id = ask(apps, first).removeprefix("/connect/")
    code = query_of(client.post(f"/api/assistants/requests/{request_id}", json={"allow": True}).json()["redirect"])["code"]
    stolen = apps.post("/oauth/token", data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": CLAUDE, "client_id": other,
        "code_verifier": VERIFIER,
    })
    assert stolen.json()["error"] == "invalid_grant"


def test_refreshing(apps, client):
    client_id, tokens = connect(apps, client)
    fresh = apps.post("/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": client_id,
    })
    assert fresh.status_code == 200
    new = fresh.json()
    assert new["access_token"] != tokens["access_token"] and call(apps, new["access_token"], "get_day")["isError"] is False
    # A refresh token works once
    again = apps.post("/oauth/token", data={
        "grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": client_id,
    })
    assert again.json()["error"] == "invalid_grant"


def test_an_expired_token(apps, client, session):
    _, tokens = connect(apps, client)
    from app.models import AssistantToken
    from app.security import hash_token
    row = session.get(AssistantToken, hash_token(tokens["access_token"]))
    row.expires_at = row.expires_at.replace(year=2000)
    session.commit()
    answer = apps.post("/mcp", headers={"Authorization": f"Bearer {tokens['access_token']}", **ACCEPT}, json={})
    assert answer.status_code == 401 and "has expired" in answer.headers["www-authenticate"]


def test_apps_with_a_secret(apps, client):
    details = register(apps, token_endpoint_auth_method="client_secret_basic")
    client_id, secret = details["client_id"], details["client_secret"]
    request_id = ask(apps, client_id).removeprefix("/connect/")
    code = query_of(client.post(f"/api/assistants/requests/{request_id}", json={"allow": True}).json()["redirect"])["code"]
    swap = {"grant_type": "authorization_code", "code": code, "redirect_uri": CLAUDE, "code_verifier": VERIFIER}
    without = apps.post("/oauth/token", data={**swap, "client_id": client_id})
    assert without.status_code == 401 and without.json()["error"] == "invalid_client"
    basic = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
    assert apps.post("/oauth/token", data=swap, headers={"Authorization": f"Basic {basic}"}).status_code == 200


def test_unknown_grants(apps):
    client_id = register(apps)["client_id"]
    answer = apps.post("/oauth/token", data={"grant_type": "password", "client_id": client_id})
    assert answer.json()["error"] == "unsupported_grant_type"
    assert apps.post("/oauth/token", data={"grant_type": "authorization_code"}).json()["error"] == "invalid_client"


def test_an_app_gives_its_tokens_back(apps, client):
    client_id, tokens = connect(apps, client)
    assert apps.post("/oauth/revoke", data={"token": tokens["refresh_token"], "client_id": client_id}).status_code == 200
    assert apps.post("/mcp", headers={"Authorization": f"Bearer {tokens['access_token']}", **ACCEPT}, json={}).status_code == 401
    # Unknown tokens are fine
    assert apps.post("/oauth/revoke", data={"token": "nonsense", "client_id": client_id}).status_code == 200


# --- What people do in Settings ---

def test_connecting_the_same_app_again_keeps_one_connection(apps, client):
    client_id, _ = connect(apps, client, can_change=True)
    connect(apps, client, can_change=False, client_id=client_id)
    connections = client.get("/api/assistants").json()["connections"]
    assert [(c["name"], c["can_change"]) for c in connections] == [("Claude", False)]


def test_an_app_that_may_only_read(apps, client):
    _, tokens = connect(apps, client, can_change=False)
    assert tokens["scope"] == "read"
    result = call(apps, tokens["access_token"], "log_food", {"meal": "lunch", "items": [{"food_id": 1, "amount": 1, "unit": "g"}]})
    assert result["isError"] is True and "without permission to make changes" in result["content"][0]["text"]


def test_disconnecting(apps, client, other):
    _, tokens = connect(apps, client)
    connection = client.get("/api/assistants").json()["connections"][0]
    assert other.delete(f"/api/assistants/{connection['id']}").status_code == 404
    assert client.delete(f"/api/assistants/{connection['id']}").status_code == 204
    assert client.get("/api/assistants").json()["connections"] == []
    assert apps.post("/mcp", headers={"Authorization": f"Bearer {tokens['access_token']}", **ACCEPT}, json={}).status_code == 401


def test_each_person_has_their_own_connections(apps, client, other):
    _, tokens = connect(apps, other)
    assert client.get("/api/assistants").json()["connections"] == []
    other.put("/api/diet", json={"diet": "vegan"})
    assert call(apps, tokens["access_token"], "get_targets")["structuredContent"]["about_the_user"]["diet"] == "vegan"


def test_keys_for_apps_that_cant_sign_in(apps, client):
    made = client.post("/api/assistants/keys", json={"name": "Open WebUI", "can_change": False})
    assert made.status_code == 201
    key = made.json()["key"]
    assert key.startswith("sm_ai_") and made.json()["kind"] == "key"
    assert call(apps, key, "get_day")["isError"] is False
    answer = apps.post("/mcp", headers={"X-API-Key": key, **ACCEPT}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/list",
    })
    assert answer.status_code == 200 and len(answer.json()["result"]["tools"]) == 14
    listed = client.get("/api/assistants").json()["connections"]
    assert [(c["name"], c["kind"]) for c in listed] == [("Open WebUI", "key")] and "key" not in listed[0]
    client.delete(f"/api/assistants/{listed[0]['id']}")
    assert apps.post("/mcp", headers={"Authorization": f"Bearer {key}", **ACCEPT}, json={}).status_code == 401
    assert client.post("/api/assistants/keys", json={"name": " "}).status_code == 422


# --- Apps that describe themselves at their ID's address ---

DESCRIBED = "https://claude.ai/oauth/claude-client-metadata.json"


@pytest.fixture
def described(monkeypatch):
    documents = {DESCRIBED: {"client_id": DESCRIBED, "client_name": "Claude", "redirect_uris": [CLAUDE],
                             "client_uri": "https://claude.ai", "token_endpoint_auth_method": "none"}}
    reads = []

    def read(client_id):
        reads.append(client_id)
        if client_id not in documents:
            raise assistants.OAuthError("invalid_client", "The app's description couldn't be read.")
        return documents[client_id]

    monkeypatch.setattr(assistants, "read_description", read)
    return documents, reads


def test_an_app_that_describes_itself(apps, client, described):
    _, reads = described
    location = ask(apps, DESCRIBED)
    request_id = location.removeprefix("/connect/")
    assert client.get(f"/api/assistants/requests/{request_id}").json()["from"] == "claude.ai"
    connect(apps, client, client_id=DESCRIBED)
    # It's read once a day, not every time
    assert reads == [DESCRIBED]
    assert client.get("/api/assistants").json()["connections"][0]["from"] == "claude.ai"


def test_a_described_app_on_this_computer_isnt_checked(apps, client, described):
    """Like Claude Code, which goes back to whatever port it listens on. Any program could."""
    code = "https://claude.ai/oauth/claude-code-client-metadata"
    described[0][code] = {"client_id": code, "client_name": "Claude Code", "redirect_uris": ["http://localhost/callback"]}
    location = ask(apps, code, redirect_uri="http://localhost:3118/callback")
    asking = client.get(f"/api/assistants/requests/{location.removeprefix('/connect/')}").json()
    assert (asking["app"], asking["from"], asking["returns_to"]) == ("Claude Code", None, "localhost")


@pytest.mark.parametrize("document", [
    {"client_id": "https://elsewhere.example/app.json", "redirect_uris": [CLAUDE]},
    {"client_id": DESCRIBED, "redirect_uris": []},
    {"client_id": DESCRIBED, "redirect_uris": [CLAUDE], "token_endpoint_auth_method": "private_key_jwt"},
])
def test_descriptions_that_dont_count(apps, described, document):
    described[0][DESCRIBED] = document
    assert ask(apps, DESCRIBED) == "/connect?problem=unknown-app"


def test_descriptions_are_only_read_from_the_internet(monkeypatch):
    monkeypatch.setattr(assistants.socket, "getaddrinfo", lambda *_args, **_kwargs: [(2, 1, 6, "", ("192.168.1.5", 443))])
    with pytest.raises(assistants.OAuthError, match="isn't on the internet"):
        assistants.read_description("https://printer.local/app.json")


@pytest.mark.parametrize(("uri", "valid"), [
    ("https://claude.ai/api/mcp/auth_callback", True),
    ("http://localhost:3000/callback", True),
    ("http://[::1]:3000/callback", True),
    ("com.example.app:/oauth", True),
    ("http://example.com/callback", False),
    ("javascript:alert(1)", False),
    ("data:text/html,hi", False),
    ("https://claude.ai/callback#fragment", False),
    ("", False),
    (42, False),
])
def test_where_apps_may_be_sent_back(uri, valid):
    assert assistants.valid_redirect_uri(uri) is valid


def test_who_counts_as_this_server():
    request = Request({
        "type": "http", "scheme": "http", "server": ("food.example.com", 80), "path": "/oauth/token",
        "query_string": b"", "headers": [(b"host", b"food.example.com")],
    })
    assert assistants.is_this_server("https://food.example.com/mcp", request)
    assert assistants.is_this_server("https://food.example.com", request)
    assert not assistants.is_this_server("https://food.example.com/other", request)
    assert not assistants.is_this_server("https://evil.example/mcp", request)


def test_unused_registrations_are_forgotten(apps, client, session):
    from app.models import AssistantClient
    kept = connect(apps, client)[0]
    unused = register(apps)["client_id"]
    for row in session.query(AssistantClient):
        row.created_at = row.created_at.replace(year=2000)
    session.commit()
    register(apps)
    session.expire_all()
    ids = {row.id for row in session.query(AssistantClient)}
    assert kept in ids and unused not in ids


def test_the_app_starts_with_the_connector(client):
    """The test client above runs the app's start-up. Without it, /mcp says to try again."""
    made = client.post("/api/assistants/keys", json={"name": "Goose"}).json()
    answer = TestClient(app).post("/mcp", headers={"Authorization": f"Bearer {made['key']}", **ACCEPT}, json={})
    assert answer.status_code == 503



# --- An address of the connector's own ---

AI = "https://ai.food.example.com"


@pytest.fixture
def apart(apps, monkeypatch):
    """The connector at a public address of its own, and the website at food.example.com, where only people go"""
    monkeypatch.setattr(settings, "connector_url", AI)
    monkeypatch.setattr(settings, "website_url", "https://food.example.com")
    return TestClient(app, base_url=AI, follow_redirects=False)


def test_apps_are_told_the_connectors_own_address(apart):
    resource = apart.get("/.well-known/oauth-protected-resource/mcp").json()
    assert (resource["resource"], resource["authorization_servers"]) == (AI + "/mcp", [AI])
    server = apart.get("/.well-known/oauth-authorization-server").json()
    assert (server["issuer"], server["token_endpoint"], server["registration_endpoint"]) == (
        AI, AI + "/oauth/token", AI + "/oauth/register"
    )
    # People say yes on the website, which the app's servers never need to reach
    assert server["authorization_endpoint"] == "https://food.example.com/oauth/authorize"
    challenge = apart.post("/mcp", headers=ACCEPT, json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert challenge.status_code == 401
    assert f'resource_metadata="{AI}/.well-known/oauth-protected-resource/mcp"' in challenge.headers["www-authenticate"]


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/"), ("GET", "/settings/assistants"), ("GET", "/api/session"), ("POST", "/api/sign-in"),
    ("GET", "/oauth/authorize"), ("GET", "/connect/abc"), ("GET", "/api/docs"), ("OPTIONS", "/api/session"),
])
def test_only_ai_apps_get_answers_at_the_connectors_address(apart, method, path):
    answer = apart.request(method, path)
    assert answer.status_code == 404
    assert answer.text == "Only AI apps connect here. Open Smidgen at its own address."


def test_connecting_at_the_connectors_own_address(apps, apart, client):
    client_id = register(apart)["client_id"]
    location = ask(apps, client_id, resource=AI + "/mcp", scope="read write")
    answer = client.post(f"/api/assistants/requests/{location.removeprefix('/connect/')}",
                         json={"allow": True, "can_change": False})
    back = query_of(answer.json()["redirect"])
    assert back["iss"] == AI
    tokens = apart.post("/oauth/token", data={
        "grant_type": "authorization_code", "code": back["code"], "redirect_uri": CLAUDE, "client_id": client_id,
        "code_verifier": VERIFIER, "resource": AI + "/mcp",
    })
    assert tokens.status_code == 200, tokens.text
    listed = apart.post("/mcp", headers={"Authorization": f"Bearer {tokens.json()['access_token']}", **ACCEPT},
                        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert len(listed.json()["result"]["tools"]) == 14
    # The website's own address isn't where tokens are for
    assert query_of(ask(apps, client_id, resource="https://food.example.com/mcp"))["error"] == "invalid_target"
    page = client.get("/api/assistants").json()
    assert (page["address"], page["apart"]) == (AI + "/mcp", True)


def test_a_connector_address_on_its_own(apps, monkeypatch):
    """Without WEBSITE_URL, the website is at the connector's address too, and all of it answers there"""
    monkeypatch.setattr(settings, "connector_url", AI)
    there = TestClient(app, base_url=AI, follow_redirects=False)
    assert there.get("/api/session").status_code == 200
    assert there.get("/.well-known/oauth-authorization-server").json()["authorization_endpoint"] == (
        AI + "/oauth/authorize"
    )


@pytest.mark.parametrize(("value", "address"), [
    ("https://ai.example.com", "https://ai.example.com"),
    ("https://ai.example.com/", "https://ai.example.com"),
    ("https://ai.example.com/mcp", "https://ai.example.com"),
    ("", ""),
])
def test_reading_an_address_from_the_settings(monkeypatch, value, address):
    monkeypatch.setenv("CONNECTOR_URL", value)
    assert config._address("CONNECTOR_URL") == address


@pytest.mark.parametrize("value", ["ai.example.com", "https://ai.example.com/smidgen", "ftp://ai.example.com"])
def test_settings_that_arent_addresses(monkeypatch, value):
    monkeypatch.setenv("CONNECTOR_URL", value)
    with pytest.raises(ValueError, match="CONNECTOR_URL should be an address such as https://food.example.com"):
        config._address("CONNECTOR_URL")


@pytest.mark.parametrize(("found", "private"), [
    (["100.86.238.48"], "100.86.238.48"),
    (["fd7a:115c:a1e0::1", "192.168.1.20"], "192.168.1.20"),
    (["100.86.238.48", "140.82.114.4"], None),
    ([], None),
])
def test_telling_a_private_address(monkeypatch, found, private):
    def look_up(*_args, **_kwargs):
        if not found:
            raise OSError("Name or service not known")
        return [(2, 1, 6, "", (address, 443)) for address in found]

    monkeypatch.setattr(assistants.socket, "getaddrinfo", look_up)
    assert assistants.private_address("smidgen.example.com") == private


def test_the_page_hears_of_a_private_address(client, monkeypatch):
    monkeypatch.setattr(assistants.socket, "getaddrinfo", lambda *_args, **_kwargs: [(2, 1, 6, "", ("100.86.238.48", 443))])
    page = client.get("/api/assistants").json()
    assert (page["private_address"], page["apart"]) == ("100.86.238.48", False)
