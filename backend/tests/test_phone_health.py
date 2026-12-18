"""Steps, weight, active calories, and workouts from phones."""
from datetime import datetime, timezone

import pytest

from app.sources.phone_health import read

HOME = "America/Detroit"


@pytest.fixture
def token(client):
    client.put("/api/profile", json={"timezone": HOME})
    return client.post("/api/health/tokens", json={"name": "Phone"}).json()["token"]


@pytest.fixture
def send(anonymous, token):
    def post(data, headers=None):
        # A phone isn't signed in, and doesn't send the app's own header
        headers = {"Authorization": f"Bearer {token}"} if headers is None else headers
        return anonymous.post("/api/health/import", json=data, headers={"X-Requested-With": ""} | headers)

    return post


def activity(client, day="2026-12-17"):
    return client.get(f"/api/diary/{day}").json()["activity"]


HEALTH_CONNECT = {
    "timestamp": "2026-12-17T23:00:00Z", "app_version": "1.9.30", "timezone": "UTC",
    "steps": [
        {"count": 1200, "start_time": "2026-12-17T13:00:00Z", "end_time": "2026-12-17T13:30:00Z",
         "metadata": {"id": "s1", "data_origin": "com.example.steps"}},
        {"count": 800, "start_time": "2026-12-17T18:00:00Z", "end_time": "2026-12-17T18:15:00Z", "metadata": {"id": "s2"}},
        # 11 pm the day before, in Detroit
        {"count": 50, "start_time": "2026-12-17T04:00:00Z", "end_time": "2026-12-17T04:01:00Z", "metadata": {"id": "s3"}},
    ],
    "active_calories": [{"calories": 210.5, "start_time": "2026-12-17T13:00:00Z", "end_time": "2026-12-17T14:00:00Z"}],
    "weight": [{"kilograms": 81.6, "time": "2026-12-17T12:00:00Z", "metadata": {"id": "w1"}}],
    "exercise": [{
        "type": "56", "start_time": "2026-12-17T13:00:00Z", "end_time": "2026-12-17T13:30:00Z",
        "duration_seconds": 1800, "distance_meters": 5000, "metadata": {"id": "e1"},
    }],
    "heart_rate": [{"bpm": 72, "time": "2026-12-17T08:15:00Z"}],
}


def test_health_connect_webhook(client, send):
    response = send(HEALTH_CONNECT)
    assert response.json() == {"received": "3 step counts, 1 active calorie reading, 1 weight, 1 workout"}
    assert activity(client) == {
        "steps": 2000, "active_kcal": 210.5, "weight_kg": 81.6,
        "workouts": [{"id": 1, "name": "Running", "minutes": 30, "energy_kcal": None, "distance_m": 5000}],
    }
    assert activity(client, "2026-12-16")["steps"] == 50, "days are in the person's own time zone"


def test_sending_again_updates_instead_of_adding(client, send):
    send(HEALTH_CONNECT)
    changed = HEALTH_CONNECT | {"steps": [HEALTH_CONNECT["steps"][0] | {"count": 1300}]}
    send(changed)
    assert activity(client)["steps"] == 2100
    assert len(activity(client)["workouts"]) == 1


def test_deleting_on_the_phone_deletes_here(client, send):
    send(HEALTH_CONNECT)
    send({"app_version": "1.9.30", "deleted": [
        {"type": "steps", "id": "s1"}, {"type": "weight", "id": "w1"}, {"type": "exercise", "id": "e1"},
    ]})
    assert activity(client) == {"steps": 800, "active_kcal": 210.5, "weight_kg": None, "workouts": []}


def test_a_whole_day_and_its_parts_are_not_added_together(client, send):
    send(HEALTH_CONNECT)
    send({"app_version": "1.9.30", "steps": [
        {"count": 2450, "start_time": "2026-12-17T00:00:00-05:00", "end_time": "2026-12-18T00:00:00-05:00"},
    ]})
    assert activity(client)["steps"] == 2450


AUTO_EXPORT = {"data": {
    "metrics": [
        {"name": "step_count", "units": "count", "data": [
            {"date": "2026-12-17 08:00:00 -0500", "qty": 900, "source": "iPhone"},
            {"date": "2026-12-17 9:00:00\u202fPM -0500", "qty": 100.4, "source": "iPhone|Watch"},
        ]},
        {"name": "active_energy", "units": "kJ", "data": [{"date": "2026-12-17 08:00:00 -0500", "qty": 418.4}]},
        {"name": "weight_body_mass", "units": "lb", "data": [{"date": "2026-12-17 07:00:00 -0500", "qty": 180}]},
        {"name": "heart_rate", "units": "bpm", "data": [{"date": "2026-12-17 08:00:00 -0500", "Avg": 60}]},
    ],
    "workouts": [{
        "id": "ABC", "name": "Outdoor Walk", "start": "2026-12-17 08:00:00 -0500", "end": "2026-12-17 08:45:00 -0500",
        "duration": 2700, "activeEnergyBurned": {"qty": 200, "units": "kcal"}, "distance": {"qty": 2, "units": "mi"},
    }],
}}


def test_health_auto_export(client, send):
    assert send(AUTO_EXPORT).status_code == 200
    today = activity(client)
    assert today["steps"] == pytest.approx(1000.4)
    assert today["active_kcal"] == pytest.approx(100)
    assert today["weight_kg"] == pytest.approx(81.65, abs=0.01)
    assert today["workouts"][0] | {"id": 0} == {
        "id": 0, "name": "Outdoor Walk", "minutes": 45, "energy_kcal": 200, "distance_m": pytest.approx(3218.7, abs=0.1),
    }


def test_health_auto_export_with_daily_totals(client, send):
    send(AUTO_EXPORT)
    send({"data": {"metrics": [{"name": "step_count", "units": "count", "data": [
        {"date": "2026-12-16 00:00:00 -0500", "qty": 7000}, {"date": "2026-12-17 00:00:00 -0500", "qty": 8000},
    ]}]}})
    assert activity(client)["steps"] == 8000, "the total replaces the hourly counts"
    assert activity(client, "2026-12-16")["steps"] == 7000


def test_the_short_format_for_shortcuts(client, send):
    # Shortcuts sends numbers as text, the way the phone shows them
    body = {"date": "2026-12-17", "steps": "8,234", "active_calories": 410, "weight": "180.0", "weight_unit": "lb"}
    assert send(body).json() == {"received": "1 step count, 1 active calorie reading, 1 weight"}
    send(body | {"steps": 9000})
    assert activity(client) == {"steps": 9000, "active_kcal": 410, "weight_kg": pytest.approx(81.647, abs=0.001),
                                "workouts": []}


def test_the_short_format_is_for_today_unless_it_says_otherwise():
    # Just after midnight in London is still the evening before in Detroit
    now = datetime(2026, 12, 18, 0, 30, tzinfo=timezone.utc)
    assert str(read({"steps": 5}, HOME, now).samples[0].day) == "2026-12-17"
    assert str(read({"steps": 5}, "Europe/London", now).samples[0].day) == "2026-12-18"
    assert str(read({"steps": 5, "date": "2026-12-01T22:00:00-05:00"}, HOME, now).samples[0].day) == "2026-12-01"


@pytest.mark.parametrize("data", [
    {}, [], "hello", 5, {"hello": "world"}, {"steps": 1, "date": "yesterday"},
])
def test_anything_else_is_refused(send, data):
    assert send(data).status_code == 422


@pytest.mark.parametrize("data", [
    {"app_version": "1", "steps": [{"count": "many", "start_time": "2026-12-17T00:00:00Z"}, {"count": 5}, None, 7]},
    {"data": {"metrics": [{"name": "step_count", "data": [{"qty": 5}, {"date": "?", "qty": 5}]}, "x"], "workouts": [{}]}},
    {"data": {"metrics": None}},
])
def test_damaged_records_are_skipped(send, data):
    assert send(data).json() == {"received": "nothing the app uses"}


def test_tokens_work_in_either_header_and_only_while_they_exist(client, send, token):
    assert send({"steps": 1}, {"X-API-Key": token}).status_code == 200
    assert send({"steps": 1}, {"Authorization": token}).status_code == 200
    assert send({"steps": 1}, {"Authorization": "Bearer nt_wrong"}).status_code == 401
    assert send({"steps": 1}, {}).status_code == 401

    listed = client.get("/api/health/tokens").json()
    assert listed[0]["last_summary"] == "1 step count"
    assert "token" not in listed[0]
    assert client.delete(f"/api/health/tokens/{listed[0]['id']}").status_code == 204
    assert send({"steps": 1}).status_code == 401


def test_tokens_belong_to_one_person(client, other, send, token):
    send({"steps": 500, "date": "2026-12-17"})
    assert activity(other)["steps"] is None
    assert other.get("/api/health/tokens").json() == []
    assert other.delete("/api/health/tokens/1").status_code == 404


def test_a_token_cannot_read_anything(anonymous, token):
    headers = {"Authorization": f"Bearer {token}"}
    assert anonymous.get("/api/diary/2026-12-17", headers=headers).status_code == 401
    assert anonymous.get("/api/health/tokens", headers=headers).status_code == 401


def test_targets_use_the_phone(client, send):
    profile = {"sex": "male", "birth_date": "1990-05-01", "height_cm": 178, "weight_kg": 90, "timezone": HOME}
    client.put("/api/profile", json=profile)
    before = client.get("/api/diary/2026-12-17").json()["targets"]["energy"]["target"]
    send({"date": "2026-12-16", "weight": 80})
    send({"date": "2026-12-17", "active_calories": 500})
    saved = client.get("/api/profile").json()
    assert saved["phone_weight_kg"] == 80
    after = client.get("/api/diary/2026-12-17").json()["targets"]["energy"]["target"]
    assert before - after == pytest.approx(10 * 10 * 1.375, abs=10), "the phone's weight replaces the typed one"

    client.put("/api/profile", json=profile | {"use_phone_activity": True})
    with_activity = client.get("/api/diary/2026-12-17").json()["targets"]["energy"]["target"]
    without = client.get("/api/diary/2026-12-16").json()["targets"]["energy"]["target"]
    assert with_activity - without == 500
