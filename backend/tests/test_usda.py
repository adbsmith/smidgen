"""Reading USDA's files and keeping the database in step with them."""
import json
import threading
import zipfile

import httpx2
import pytest
from sqlalchemy import select

from app import db
from app.models import DiaryEntry, Food
from app.sources import usda

from .conftest import FOUNDATION_FOODS, SR_FOODS, make_survey_zip, make_usda_zip


@pytest.fixture
def by_name(usda_foods):
    return {food["name"]: food for food in usda_foods}


def test_reads_nutrients_per_100_grams(by_name):
    banana = by_name["Bananas, raw"]
    assert banana["ref"] == "sr:9040"
    assert banana["category"] == "Fruits and Fruit Juices"
    assert banana["nutrients"] == {
        "energy": 89, "protein": 1.09, "fat": 0.33, "carbs": 22.84, "fiber": 2.6, "potassium": 358, "vitamin_c": 8.7,
    }


def test_leaves_out_samples_and_foods_without_calories(by_name):
    assert "A laboratory sample" not in by_name
    assert "A food with no calories listed" not in by_name


def test_uses_calculated_calories_when_there_are_no_others(by_name):
    milk = by_name["Milk, whole, 3.25% milkfat, with added vitamin D"]
    assert milk["ref"] == "foundation:100001"
    assert milk["nutrients"]["energy"] == 60.4, "food-specific factors are better than general ones"
    assert milk["nutrients"]["sugars"] == 4.81


def test_carbohydrate_just_below_zero_is_zero(by_name):
    assert by_name["Beef, chuck, roast, cooked"]["nutrients"]["carbs"] == 0


def test_vitamin_d_in_iu_is_converted(by_name):
    assert by_name["Egg, whole, raw, fresh"]["nutrients"]["vitamin_d"] == pytest.approx(2.05)


def test_omega_3_adds_up_the_most_specific_fats(by_name):
    # 0.148 ALA (not the 0.36 that counts every 18:3 fat) + 0.862 EPA + 1.104 DHA
    assert by_name["Fish, salmon, Atlantic, farmed, raw"]["nutrients"]["omega_3"] == pytest.approx(2.114)
    # Only the broader measurement is there
    assert by_name["Oil, olive, salad or cooking"]["nutrients"]["omega_3"] == pytest.approx(0.761)


def test_the_kinds_of_omega_3_are_apart(by_name):
    salmon = by_name["Fish, salmon, Atlantic, farmed, raw"]["nutrients"]
    assert (salmon["ala"], salmon["epa_dha"]) == (0.148, 1966), "in g and mg"
    oil = by_name["Oil, olive, salad or cooking"]["nutrients"]
    assert oil["ala"] == 0.761 and "epa_dha" not in oil, "nobody measured it, which isn't the same as none"


@pytest.mark.parametrize("name, servings", [
    ("Bananas, raw", [('medium (7" to 7-7/8" long)', 118), ("cup, mashed", 225), ("standard serving", 126)]),
    ("Egg, whole, raw, fresh", [("large", 50), ("medium", 44)]),
    ("Garlic, raw", [("clove", 3)]),
    ("Oil, olive, salad or cooking", [("tbsp", 13.5), ("cup", 216)]),
    ("Milk, whole, 3.25% milkfat, with added vitamin D", [("cup", 249), ("standard serving", 240)]),
    ("Beef, chuck, roast, cooked", [
        ("3 oz", 85), ("piece, cooked, excluding refuse (yield from 1 lb raw meat with refuse)", 266),
    ]),
])
def test_likeliest_serving_comes_first(by_name, name, servings):
    found = [(s["label"], s["grams"]) for s in by_name[name]["servings"]]
    if name.startswith("Egg"):
        assert found[0] == servings[0]
    else:
        assert found == servings


@pytest.mark.parametrize("written, label", [
    ("serving 1/2 cup", "serving (1/2 cup)"),
    ("serving ( 3 oz )", "serving (3 oz)"),
    ("can 12 fl oz", "can (12 fl oz)"),
    ("frankfurter 1", "frankfurter"),
    ("cup (8 fl oz)", "cup (8 fl oz)"),
    ("cup, chopped", "cup, chopped"),
    ("medium (2-1/2\" dia)", "medium (2-1/2\" dia)"),
])
def test_measures_read_well_after_an_amount(written, label):
    assert usda._tidy_label(written) == label


def test_loading_again_keeps_ids_and_hides_what_is_gone(session, foods, tmp_path):
    banana, pepper = foods("Bananas"), foods("Pepper")
    changed = [(9040, "Bananas, raw", "9", {"208": 90, "203": 1.1}, [(1, "9999", "", "each", 120)])]
    usda.load_foods(session, usda.read_zip(make_usda_zip(tmp_path / "new.zip", changed, "sr_legacy_food")), "new")

    session.expire_all()
    food = session.get(Food, banana)
    assert food.nutrients == {"energy": 90, "protein": 1.1}
    assert [s.label for s in food.servings] == ["each"]
    assert session.get(Food, pepper).hidden
    assert usda.foods_state(session)["version"] == "new"


# --- The survey, which has dishes ---

@pytest.fixture
def survey(tmp_path):
    return {food["name"]: food for food in usda.read_zip(make_survey_zip(tmp_path / "survey.zip"))}


def test_dishes_have_plain_names(survey):
    assert survey["Pad Thai"]["ref"] == "survey:58137210", "instead of NFS, for “not further specified”"
    assert survey["Pad Thai"]["nutrients"] == {"energy": 154, "protein": 8.13, "fat": 7.5, "carbs": 14.4}
    assert survey["Burrito"]["aliases"] == "chimichanga", "the others say nothing"
    assert len(survey) == 15, "nothing for babies, nothing twice, and nothing without calories"


@pytest.mark.parametrize("name, servings", [
    # The weight that people usually have is the same as one of the measures
    ("Burrito", [("medium", 270, 1), ("small", 160, 1), ("large", 330, 1), ("burrito", 270, 1), ("cup", 175, 1)]),
    # It's a number of them
    ("Sushi roll, California", [("piece", 30, 6), ("cup", 150, 1)]),
    ("Tea, iced, brewed, black, pre-sweetened with sugar", [
        ("fl oz", 31, 12), ("fl oz (no ice)", 31, 1), ("medium drink", 512, 1),
    ]),
    ("Haupia", [("cup", 213, 0.5), ("slice", 23, 1)]),
    # It's none of them
    ("Antipasto", [("typical serving", 100, 1), ("cup", 180, 1)]),
])
def test_a_usual_amount_comes_first(survey, name, servings):
    assert [(s["label"], s["grams"], s.get("amount", 1)) for s in survey[name]["servings"]] == servings


def test_survey_leaves_out_what_other_files_have(session, dishes):
    names = session.scalars(select(Food.name).where(Food.source_ref.startswith("survey:"))).all()
    assert "Pad Thai" in names and "Banana, raw" not in names


def test_survey_names_chains_the_way_people_do():
    foods = [{"ref": "sr:21237", "name": "McDONALD'S, BIG MAC"}, {"ref": "survey:27510", "name": "Big Mac (McDonalds)"}]
    assert usda.without_repeats(foods) == foods


def test_compact_file_gives_the_same_foods(tmp_path, usda_foods):
    out = tmp_path / "foods.json.gz"
    source = make_usda_zip(tmp_path / "sr.zip", SR_FOODS, "sr_legacy_food")
    count = usda.build_bundle([source], out)
    first = out.read_bytes()
    bundle = usda.read_bundle(out)
    assert bundle["version"] == "sr"
    assert len(bundle["foods"]) == count
    assert {f["ref"] for f in bundle["foods"]} == {f["ref"] for f in usda_foods if f["ref"].startswith("sr:")}
    usda.build_bundle([source], out)
    assert out.read_bytes() == first, "building again from the same file should change nothing"


def test_first_start_loads_the_compact_file_once(session, tmp_path, monkeypatch):
    out = tmp_path / "foods.json.gz"
    usda.build_bundle([make_usda_zip(tmp_path / "sr.zip", SR_FOODS, "sr_legacy_food")], out)
    monkeypatch.setattr(usda, "BUNDLE", out)
    usda.ensure_loaded()
    assert usda.foods_state(session)["status"] == "ready"
    assert session.scalar(select(Food).where(Food.name == "Bananas, raw"))

    def fail(*_args):
        raise AssertionError("it's already loaded")

    monkeypatch.setattr(usda, "load_foods", fail)
    usda.ensure_loaded()


def test_failed_download_is_reported_and_can_be_retried(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr(usda, "BUNDLE", tmp_path / "missing")

    def fail(_folder):
        raise OSError("no network")

    monkeypatch.setattr(usda, "download", fail)
    usda.ensure_loaded()
    assert client.get("/api/session").json()["foods"] == {"status": "failed"}

    monkeypatch.setattr(usda, "download", lambda _: [make_usda_zip(tmp_path / "a.zip", SR_FOODS, "sr_legacy_food")])
    usda.ensure_loaded()
    assert client.get("/api/session").json()["foods"]["status"] == "ready"


@pytest.fixture
def usda_site(tmp_path, monkeypatch):
    """A stand-in for the USDA's website. Give it {file name: [one answer per request]}; the last one repeats."""
    answers = {}

    def answer(request):
        waiting = answers[request.url.path.rsplit("/", 1)[-1]]
        status, content = waiting.pop(0) if len(waiting) > 1 else waiting[0]
        return httpx2.Response(status, content=content)

    real_client = httpx2.Client
    monkeypatch.setattr(httpx2, "Client", lambda **options: real_client(transport=httpx2.MockTransport(answer), **options))
    monkeypatch.setattr(usda.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(usda, "BUNDLE", tmp_path / "missing")
    return answers


@pytest.fixture
def files(tmp_path):
    """The files as the USDA sends them, and Foundation Foods without its largest part."""
    sr = make_usda_zip(tmp_path / "sr.zip", SR_FOODS, "sr_legacy_food").read_bytes()
    foundation = make_usda_zip(tmp_path / "foundation.zip", FOUNDATION_FOODS, "foundation_food", first_id=320000)
    with zipfile.ZipFile(foundation) as archive, zipfile.ZipFile(tmp_path / "partial.zip", "w") as partial:
        for name in archive.namelist():
            if not name.endswith("/food.csv"):
                partial.writestr(name, archive.read(name))
    survey = make_survey_zip(tmp_path / "survey.zip")
    return sr, foundation.read_bytes(), (tmp_path / "partial.zip").read_bytes(), survey.read_bytes()


def count_foods(session, dataset):
    return len(session.scalars(select(Food).where(Food.source_ref.startswith(f"{dataset}:"), Food.hidden.is_(False))).all())


def test_incomplete_downloads_are_asked_for_again(session, usda_site, files):
    sr, foundation, partial, survey = files
    usda_site |= {
        usda.DOWNLOADS[0]: [(503, b""), (200, sr)],
        usda.DOWNLOADS[1]: [(200, partial), (200, b"<html>"), (200, foundation)],
        usda.DOWNLOADS[2]: [(200, survey[:-100]), (200, survey)],
    }
    usda.ensure_loaded()
    assert usda.foods_state(session)["version"] == usda.version_of(usda.DOWNLOADS)
    assert count_foods(session, "foundation") == len(FOUNDATION_FOODS)
    assert count_foods(session, "survey")


@pytest.fixture
def waits(monkeypatch):
    """Skips the waits for the next try. Lists how many minutes each would be, and what's there until then."""
    found = []

    class Skipped(threading.Event):
        def wait(self, seconds):
            assert len(found) < 10, "it should have everything by now"
            with db.SessionLocal() as session:
                state = usda.foods_state(session)
            found.append((seconds / 60, state["status"], state.get("count")))

    monkeypatch.setattr(usda, "_ask_now", Skipped())
    return found


def test_what_did_not_come_is_asked_for_later(session, usda_site, files, waits):
    sr, foundation, partial, survey = files
    usda_site |= {
        # What came isn't asked for twice, or that would fail
        usda.DOWNLOADS[0]: [(200, sr), (500, b"")],
        # Each try asks five times
        usda.DOWNLOADS[1]: [(200, partial)] * 12 + [(200, foundation), (500, b"")],
        usda.DOWNLOADS[2]: [(200, survey), (500, b"")],
    }
    usda.keep_loading()
    most = count_foods(session, "sr") + count_foods(session, "survey")
    assert waits == [(1, "ready", most), (5, "ready", most)]
    assert usda.foods_state(session)["version"] == usda.version_of(usda.DOWNLOADS)
    assert count_foods(session, "foundation") == len(FOUNDATION_FOODS)


def test_the_foods_come_once_the_usda_can_be_reached(session, usda_site, files, waits):
    sr, foundation, _, survey = files
    nothing = [(503, b"")] * 5
    usda_site |= {
        usda.DOWNLOADS[0]: [*nothing, (200, sr)],
        usda.DOWNLOADS[1]: [*nothing, *nothing, (200, foundation)],
        usda.DOWNLOADS[2]: [*nothing, (200, survey)],
    }
    usda.keep_loading()
    sr_foods, survey_foods = count_foods(session, "sr"), count_foods(session, "survey")
    assert waits == [(1, "failed", None), (5, "ready", sr_foods), (30, "ready", sr_foods + survey_foods)], (
        "each try should add what it got"
    )
    assert count_foods(session, "foundation") == len(FOUNDATION_FOODS)


def test_it_goes_on_asking_every_few_hours(usda_site, waits):
    usda_site |= {name: [(404, b"")] for name in usda.DOWNLOADS}
    with pytest.raises(AssertionError, match="by now"):
        usda.keep_loading()
    assert [minutes for minutes, *_ in waits] == [1, 5, 30, 120, 360, 360, 360, 360, 360, 360]


def test_try_now_does_not_wait(client, session, usda_site, files):
    sr, foundation, _, survey = files
    usda_site |= {name: [(503, b"")] for name in usda.DOWNLOADS}
    loading = threading.Thread(target=usda.keep_loading, daemon=True)
    loading.start()
    while client.get("/api/session").json()["foods"]["status"] != "failed":
        assert loading.is_alive()

    usda_site |= {name: [(200, file)] for name, file in zip(usda.DOWNLOADS, (sr, foundation, survey), strict=True)}
    assert client.post("/api/load-foods").status_code == 202
    loading.join(timeout=10)
    assert not loading.is_alive()
    assert client.get("/api/session").json()["foods"]["status"] == "ready"


def test_next_start_asks_for_what_did_not_come(session, usda_site, files):
    sr, foundation, partial, survey = files
    usda_site |= {
        usda.DOWNLOADS[0]: [(200, sr)], usda.DOWNLOADS[1]: [(200, partial)], usda.DOWNLOADS[2]: [(200, survey)],
    }
    usda.ensure_loaded()
    assert usda.foods_state(session)["status"] == "ready", "most foods are better than none"
    assert count_foods(session, "sr") and count_foods(session, "survey") and not count_foods(session, "foundation")

    usda_site[usda.DOWNLOADS[1]] = [(200, foundation)]
    usda.ensure_loaded()
    session.expire_all()
    assert count_foods(session, "foundation") == len(FOUNDATION_FOODS)

    # Now that everything's there, it doesn't ask anymore
    usda_site.clear()
    usda.ensure_loaded()


def test_an_update_adds_the_foods_that_came_with_it(session, usda_site, files, monkeypatch):
    sr, foundation, _, survey = files
    everything = usda.DOWNLOADS
    usda_site |= {everything[0]: [(200, sr)], everything[1]: [(200, foundation)], everything[2]: [(200, survey)]}
    # As it was before the app knew about the survey
    monkeypatch.setattr(usda, "DOWNLOADS", everything[:2])
    usda.ensure_loaded()
    banana = session.scalar(select(Food.id).where(Food.source_ref == "sr:9040"))
    assert not count_foods(session, "survey")

    monkeypatch.setattr(usda, "DOWNLOADS", everything)
    usda.ensure_loaded()
    session.expire_all()
    assert count_foods(session, "survey")
    assert session.scalar(select(Food.id).where(Food.source_ref == "sr:9040")) == banana


def test_an_update_adds_nutrients_to_what_is_already_logged(client, session, usda_site, files, monkeypatch):
    sr, foundation, _, survey = files
    usda_site |= {name: [(200, file)] for name, file in zip(usda.DOWNLOADS, (sr, foundation, survey), strict=True)}
    real = usda.to_nutrients
    with monkeypatch.context() as earlier:
        # As it was when the app only knew the total
        earlier.setattr(usda, "EDITION", 1)
        earlier.setattr(usda, "to_nutrients", lambda amounts: {
            key: amount for key, amount in real(amounts).items() if key not in ("ala", "epa_dha")
        })
        usda.ensure_loaded()
    salmon = session.scalar(select(Food.id).where(Food.source_ref == "sr:15236"))
    recipe = client.post("/api/recipes", json={
        "name": "Salmon for two", "servings": 2, "ingredients": [{"food_id": salmon, "amount": 300, "unit": "g"}],
    }).json()
    day = "/api/diary/2026-12-18"
    client.post(f"{day}/entries", json={"meal": "lunch", "food_id": salmon, "amount": 200, "unit": "g"})
    client.post(f"{day}/entries", json={"meal": "dinner", "food_id": recipe["id"], "amount": 1, "unit": "serving"})
    client.post(f"{day}/quick-entries", json={"meal": "snacks", "nutrients": {"energy": 100}})
    before = client.get(day).json()["totals"]
    logged = dict(session.execute(select(DiaryEntry.id, DiaryEntry.updated_at)).all())
    assert before["omega_3"] == pytest.approx(7.399) and "ala" not in before

    usda.ensure_loaded()
    after = client.get(day).json()["totals"]
    assert (after["ala"], after["epa_dha"]) == (pytest.approx(0.518), pytest.approx(6881))
    assert {key: after[key] for key in before} == before, "nothing else changes"
    session.expire_all()
    assert dict(session.execute(select(DiaryEntry.id, DiaryEntry.updated_at)).all()) == logged, (
        "or everything would go to Apple Health again"
    )
    # Once is enough
    usda_site.clear()
    usda.ensure_loaded()


def test_a_release_that_was_taken_down_does_not_take_foods_away(session, usda_site, files, monkeypatch):
    sr, foundation, _, survey = files
    usda_site |= {
        usda.DOWNLOADS[0]: [(200, sr)], usda.DOWNLOADS[1]: [(200, foundation)], usda.DOWNLOADS[2]: [(200, survey)],
    }
    usda.ensure_loaded()

    monkeypatch.setattr(usda, "DOWNLOADS", (usda.DOWNLOADS[0], "newer.zip"))
    usda_site["newer.zip"] = [(404, b"")]
    usda.ensure_loaded()
    session.expire_all()
    assert count_foods(session, "foundation") == len(FOUNDATION_FOODS)


def test_foods_loaded_by_hand_are_left_alone(session, tmp_path, usda_site):
    path = make_usda_zip(tmp_path / "my own.zip", SR_FOODS, "sr_legacy_food")
    assert usda.main(["load", str(path)]) == 0
    usda.ensure_loaded()  # There's no answer for a download
    assert usda.foods_state(session)["version"] == "my own"


def test_a_file_without_foods_is_reported(tmp_path, caplog):
    path = make_usda_zip(tmp_path / "odd.zip", SR_FOODS, "sr_legacy_food")
    with zipfile.ZipFile(path) as archive:
        tables = {name: archive.read(name).decode() for name in archive.namelist()}
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in tables.items():
            archive.writestr(name, text.replace("sr_legacy_food", "renamed"))
    assert usda.read_zip(path) == []
    assert "Found no foods in odd.zip" in caplog.text
    assert f"food.csv lists {{'renamed': {len(SR_FOODS)}, 'sub_sample_food': 1}}" in caplog.text


def test_reads_zips_made_on_windows(tmp_path, usda_foods):
    path = make_usda_zip(tmp_path / "sr.zip", SR_FOODS, "sr_legacy_food")
    with zipfile.ZipFile(path) as archive:
        tables = {name: archive.read(name) for name in archive.namelist()}
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in tables.items():
            archive.writestr(name.replace("/", "\\"), content)
    assert len(usda.read_zip(path)) == sum(food["ref"].startswith("sr:") for food in usda_foods)


def test_check_finds_what_is_missing(session, dishes, tmp_path, monkeypatch, capsys):
    names = tmp_path / "names.json"
    names.write_text(json.dumps([
        {"names": ["banana"], "ref": "sr:9040"}, {"names": ["pepper"], "ref": "sr:1", "cooking": "sr:11944"},
    ]))
    monkeypatch.setattr(usda, "COMMON_FOODS", names)
    helpful = tmp_path / "helpful.json"
    helpful.write_text(json.dumps([
        {"name": "bananas", "ref": "sr:9040", "amount": 1, "unit": "medium"},
        {"name": "cheese", "ref": "sr:1009", "amount": 1, "unit": "slice"},
        {"name": "kale", "ref": "sr:11234", "amount": 1, "unit": "cup"},
    ]))
    monkeypatch.setattr(usda, "HELPFUL_FOODS", helpful)
    assert usda.find_problems(session) == [
        "“pepper” leads to sr:1, which isn't there. Search finds: Pepper, banana, raw (sr:11944)",
        "“cheese” is suggested as sr:1009, which has no slice, but cup, diced, cup, melted, cup, shredded",
        "“kale” is suggested as sr:11234, which isn't there",
    ]
    assert usda.main(["check"]) == 1
    assert "leads to sr:1" in capsys.readouterr().out


def test_everyday_names_point_to_real_foods():
    """If the app ships with foods, every entry in common_foods.json has to be one of them."""
    entries = json.loads((usda.DATA / "common_foods.json").read_text())
    names = [name for entry in entries for name in entry["names"]]
    assert len(names) == len(set(names))
    if not usda.BUNDLE.exists():
        pytest.skip("the app was built without its food file")
    known = {food["ref"] for food in usda.read_bundle()["foods"]}
    missing = [e["names"][0] for e in entries if not {e["ref"], e.get("cooking", e["ref"])} <= known]
    assert not missing
