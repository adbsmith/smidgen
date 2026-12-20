"""Signing in, and who can do what."""
from datetime import timedelta

from sqlalchemy import select

from app.db import utcnow
from app.models import User, UserSession

from .conftest import PASSWORD, make_client


def test_first_visit_sets_up_an_admin(anonymous):
    assert anonymous.get("/api/session").json()["setup_needed"] is True
    response = anonymous.post("/api/setup", json={"username": " Sam ", "password": PASSWORD})
    assert response.json() == {"id": 1, "username": "Sam", "is_admin": True}
    session = anonymous.get("/api/session").json()
    assert session["setup_needed"] is False
    assert session["user"]["username"] == "Sam"
    assert session["welcomed"] is False


def test_setup_only_works_once(client, anonymous):
    response = anonymous.post("/api/setup", json={"username": "intruder", "password": PASSWORD})
    assert response.status_code == 409


def test_sign_in_and_out(client, anonymous):
    assert anonymous.get("/api/profile").status_code == 401
    # Usernames aren't case-sensitive, so a phone's capital letter doesn't matter
    assert anonymous.post("/api/sign-in", json={"username": "SAM", "password": PASSWORD}).status_code == 200
    assert anonymous.get("/api/profile").status_code == 200
    assert anonymous.post("/api/sign-out").status_code == 204
    assert anonymous.get("/api/profile").status_code == 401
    assert client.get("/api/profile").status_code == 200, "signing out one browser leaves others alone"


def test_wrong_password_and_unknown_user_look_the_same(client, anonymous):
    wrong = anonymous.post("/api/sign-in", json={"username": "sam", "password": "wrong"})
    unknown = anonymous.post("/api/sign-in", json={"username": "nobody", "password": "wrong"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_guessing_passwords_is_limited(client, anonymous):
    for _ in range(10):
        assert anonymous.post("/api/sign-in", json={"username": "sam", "password": "wrong"}).status_code == 401
    response = anonymous.post("/api/sign-in", json={"username": "sam", "password": PASSWORD})
    assert response.status_code == 429
    assert "Retry-After" in response.headers
    assert "Try again in 15 minutes" in response.json()["detail"]


def test_cookie_is_protected(anonymous, session):
    response = anonymous.post("/api/setup", json={"username": "sam", "password": PASSWORD})
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    token = cookie.split("=", 1)[1].split(";")[0]
    stored = session.scalar(select(UserSession))
    assert token not in stored.token_hash, "only a hash is kept"


def test_other_websites_cannot_make_changes(client):
    response = client.post("/api/sign-out", headers={"X-Requested-With": ""})
    assert response.status_code == 403
    assert client.get("/api/profile", headers={"X-Requested-With": ""}).status_code == 200
    assert client.put("/api/targets/iron", json={"target": 5}, headers={"X-Requested-With": ""}).status_code == 403


def test_old_sessions_end(client, session):
    row = session.scalar(select(UserSession))
    row.expires_at = utcnow() - timedelta(seconds=1)
    session.commit()
    assert client.get("/api/profile").status_code == 401
    session.expire_all()
    assert session.scalar(select(UserSession)) is None


def test_using_the_app_keeps_you_signed_in(client, session):
    row = session.scalar(select(UserSession))
    row.expires_at = utcnow() + timedelta(days=5)
    session.commit()
    client.get("/api/profile")
    session.expire_all()
    assert session.scalar(select(UserSession.expires_at)) > utcnow() + timedelta(days=80)


def test_changing_your_password_signs_out_other_browsers(client):
    second = make_client()
    second.post("/api/sign-in", json={"username": "sam", "password": PASSWORD})
    body = {"current_password": "not it", "password": "battery staple"}
    assert client.post("/api/password", json=body).status_code == 422
    assert client.post("/api/password", json=body | {"current_password": PASSWORD}).status_code == 204
    assert client.get("/api/profile").status_code == 200
    assert second.get("/api/profile").status_code == 401
    assert second.post("/api/sign-in", json={"username": "sam", "password": "battery staple"}).status_code == 200


def test_passwords_have_a_sensible_length(anonymous):
    short = anonymous.post("/api/setup", json={"username": "sam", "password": "short"})
    assert short.status_code == 422
    assert "8 characters" in short.json()["detail"]
    assert anonymous.post("/api/setup", json={"username": "sam", "password": "é" * 40}).status_code == 422


def test_admins_manage_accounts(client, other):
    users = client.get("/api/users").json()
    assert [(u["username"], u["is_admin"]) for u in users] == [("alex", False), ("sam", True)]
    alex = users[0]["id"]
    assert client.post("/api/users", json={"username": "Alex", "password": PASSWORD}).status_code == 409

    assert client.post(f"/api/users/{alex}/password", json={"password": "a new password"}).status_code == 204
    assert other.get("/api/profile").status_code == 401, "a reset signs them out"

    assert client.patch(f"/api/users/{alex}", json={"is_admin": True}).json()["is_admin"] is True
    assert client.delete(f"/api/users/{alex}").status_code == 204
    assert len(client.get("/api/users").json()) == 1


def test_admins_cannot_lock_everyone_out(client):
    assert client.delete("/api/users/1").status_code == 409
    assert client.patch("/api/users/1", json={"is_admin": False}).status_code == 409


def test_other_people_cannot_manage_accounts(client, other):
    assert other.get("/api/users").status_code == 403
    assert other.post("/api/users", json={"username": "x", "password": PASSWORD}).status_code == 403
    assert other.delete("/api/users/1").status_code == 403
    assert other.post("/api/load-foods").status_code == 403


def test_deleting_an_account_deletes_its_diary_but_not_its_foods(client, other, session, foods, log):
    log("Bananas", 1, "g", by=other)
    food = other.post("/api/foods", json={"name": "Alex's bread", "nutrients": {"energy": 250}}).json()
    alex = session.scalar(select(User.id).where(User.username == "alex"))
    assert client.delete(f"/api/users/{alex}").status_code == 204
    assert client.get(f"/api/foods/{food['id']}").json()["name"] == "Alex's bread"
    with_diary = session.connection().exec_driver_sql("SELECT count(*) FROM diary_entries").scalar()
    assert with_diary == 0


def test_profile(client):
    assert client.get("/api/profile").json()["energy"] is None
    body = {
        "sex": "female", "birth_date": "1991-03-02", "height_cm": 165, "weight_kg": 62, "activity": "moderate",
        "timezone": "America/Detroit",
    }
    saved = client.put("/api/profile", json=body).json()
    assert saved["energy"]["calories"] > 1500
    assert client.get("/api/session").json()["welcomed"] is True
    assert client.get("/api/profile").json() == saved


def test_profile_preview_saves_nothing(client):
    body = {"sex": "male", "birth_date": "1990-05-01", "height_cm": 178, "weight_kg": 80}
    preview = client.post("/api/profile/preview", json=body).json()
    assert preview["targets"]["energy"]["target"] == preview["energy"]["calories"] == 2390
    assert preview["targets"]["fat"] == {"target": 53, "limit": 93}
    assert client.get("/api/profile").json()["sex"] is None
    assert client.post("/api/profile/preview", json={}).json()["energy"] is None


def test_profile_mistakes_are_explained(client):
    def problem(**changes):
        body = {"sex": "male", "birth_date": "1990-05-01", "height_cm": 178, "weight_kg": 80} | changes
        response = client.put("/api/profile", json=body)
        assert response.status_code == 422
        return response.json()["detail"]

    assert "start at age 14" in problem(birth_date="2020-01-01")
    assert "women from 19 to 50" in problem(life_stage="pregnant")
    assert "100%" in problem(protein_pct=50, carbs_pct=50, fat_pct=30)
    assert problem(height_cm=20).startswith("Height cm:")


def test_targets_set_by_hand(client):
    client.put("/api/profile", json={"sex": "male", "birth_date": "1990-05-01", "height_cm": 178, "weight_kg": 80})

    def iron():
        return next(t for t in client.get("/api/targets").json() if t["nutrient"] == "iron")

    assert (iron()["target"], iron()["basis"]) == (8, "rda")
    assert client.put("/api/targets/iron", json={"target": 15}).status_code == 204
    assert iron() | {"note": None} == {
        "nutrient": "iron", "target": 15, "limit": None, "supplement_limit": None, "basis": "custom", "note": None,
        "calculated": {"target": 8, "limit": 45, "supplement_limit": None},
    }
    assert client.delete("/api/targets/iron").status_code == 204
    assert iron()["target"] == 8

    def both(nutrient):
        target = next(t for t in client.get("/api/targets").json() if t["nutrient"] == nutrient)
        return (target["target"], target["limit"]), (target["calculated"]["target"], target["calculated"]["limit"])

    assert both("fat") == ((53, 93), (53, 93))
    client.put("/api/targets/energy", json={"target": 2000})
    assert both("energy") == ((2000, None), (2390, None))
    assert both("fat") == ((44, 78), (44, 78)), "what it would be follows the calories that were set, too"
    client.put("/api/targets/fat", json={"target": 60, "limit": 70})
    assert both("fat") == ((60, 70), (44, 78))

    assert client.put("/api/targets/kryptonite", json={"target": 1}).status_code == 404
    assert "higher than the least" in client.put("/api/targets/iron", json={"target": 5, "limit": 2}).json()["detail"]
    assert client.put("/api/targets/energy", json={"limit": 2000}).status_code == 422
