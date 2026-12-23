"""Barcodes, and looking products up by them."""
import httpx2
import pytest

from app import __version__
from app.barcodes import normalize_barcode
from app.config import settings
from app.sources import barcode_lookup

BARS = "0012345678905"


@pytest.mark.parametrize("scanned, stored", [
    ("3017620422003", "3017620422003"),     # EAN-13
    ("012345678905", BARS),                 # UPC-A
    ("0 12345 67890 5", BARS),              # as printed
    ("04963406", "0049000006346"),          # UPC-E
    ("96385074", "96385074"),               # EAN-8
    ("00012345678905", BARS),               # GTIN-14
    ("3017620422004", None),                # the last digit is wrong
    ("12345", None),
    ("0000000000000", None),
    ("not a barcode", None),
    ("٣٠١٧٦٢٠٤٢٢٠٠٣", None),
])
def test_normalizing(scanned, stored):
    assert normalize_barcode(scanned) == stored


def product(**changes):
    """A product the way Open Food Facts' API gives it, with weights in grams."""
    values = {
        "product_name": "Oat bars", "brands": "Field & Mill,Other", "serving_size": "2 bars (42 g)",
        "serving_quantity": "42", "countries_tags": ["en:united-states"],
        "nutriments": {
            "energy-kcal_100g": 452, "energy-kj_100g": 1891, "fat_100g": 16.7, "saturated-fat_100g": 1.9,
            "carbohydrates_100g": 69, "fiber_100g": 4.8, "sugars_100g": 26.2, "proteins_100g": 7.1,
            "sodium_100g": 0.333, "salt_100g": 0.8325, "iron_100g": 0.0024, "vitamin-d_100g": 1e-6,
            "nutrition-score-fr_100g": 14,
        },
    }
    return {"code": BARS, "status": 1, "product": values | changes}


@pytest.fixture
def online(monkeypatch):
    """Stands in for the online databases. Holds the answers to give, and the addresses asked for."""
    class Online:
        answers: dict = {}
        asked: list = []

    Online.answers, Online.asked = {}, []

    def get_json(url, params, api_key=""):
        Online.asked.append((url, params))
        answer = next((a for key, a in Online.answers.items() if key in url), None)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(barcode_lookup, "get_json", get_json)
    return Online


def test_scanning_a_product(client, online):
    online.answers["openfoodfacts"] = product()
    result = client.get("/api/barcode/012345678905").json()
    food = result["food"]
    assert (food["name"], food["brand"], result["barcode"]) == ("Oat bars", "Field & Mill", BARS)
    assert food["units"][0] == {"label": "serving (2 bars)", "grams": 42, "default_amount": 1, "own": True}
    assert food["nutrients"]["energy"] == 452
    assert food["nutrients"]["sodium"] == pytest.approx(333)
    assert food["nutrients"]["iron"] == pytest.approx(2.4)
    assert food["nutrients"]["vitamin_d"] == pytest.approx(1)
    assert "calcium" not in food["nutrients"], "what the label doesn't say isn't zero"


def test_each_product_is_only_looked_up_once(client, online):
    online.answers["openfoodfacts"] = product()
    first = client.get(f"/api/barcode/{BARS}").json()
    assert client.get("/api/barcode/12345678905").json() == first
    assert len(online.asked) == 1
    assert [f["name"] for f in client.get("/api/foods", params={"kind": "scanned"}).json()] == ["Oat bars"]


def test_someone_can_go_over_a_product(client, online):
    online.answers["openfoodfacts"] = product()
    food = client.get(f"/api/barcode/{BARS}").json()["food"]
    assert food["checked"] is False
    # Also when there was nothing to correct
    same = {key: food[key] for key in ("name", "brand", "barcode", "base_unit", "nutrients")}
    same["servings"] = [{"label": "serving (2 bars)", "grams": 42}]
    client.put(f"/api/foods/{food['id']}", json=same)
    assert client.get(f"/api/barcode/{BARS}").json()["food"]["checked"] is True


@pytest.mark.parametrize("changes, carbs", [
    ({}, 69),                                           # a US label already counts the fiber
    ({"countries_tags": ["en:france"]}, 73.8),          # a European one doesn't
])
def test_carbohydrate_means_the_same_everywhere(client, online, changes, carbs):
    online.answers["openfoodfacts"] = product(**changes)
    assert client.get(f"/api/barcode/{BARS}").json()["food"]["nutrients"]["carbs"] == pytest.approx(carbs)


def test_calories_from_kilojoules_and_sodium_from_salt(client, online):
    facts = {"energy_100g": 418.4, "salt_100g": 1, "alcohol_100g": 5}
    online.answers["openfoodfacts"] = product(nutriments=facts, serving_quantity_unit="ml", serving_size="1 can (330 ml)",
                                              serving_quantity=330)
    food = client.get(f"/api/barcode/{BARS}").json()["food"]
    assert food["nutrients"]["energy"] == pytest.approx(100)
    assert food["nutrients"]["sodium"] == pytest.approx(400)
    assert food["nutrients"]["alcohol"] == pytest.approx(3.945)
    assert [u["label"] for u in food["units"]] == ["serving (1 can)", "ml", "fl oz", "cup", "tbsp", "tsp", "l"]


def test_the_kinds_of_omega_3(client, online):
    facts = {"energy-kcal_100g": 190, "omega-3-fat_100g": 2.5, "alpha-linolenic-acid_100g": 0.3,
             "eicosapentaenoic-acid_100g": 0.8, "docosahexaenoic-acid_100g": 1.1}
    online.answers["openfoodfacts"] = product(nutriments=facts)
    nutrients = client.get(f"/api/barcode/{BARS}").json()["food"]["nutrients"]
    assert nutrients == {"energy": 190, "omega_3": 2.5, "ala": 0.3, "epa_dha": 1900}


@pytest.mark.parametrize("answer", [None, {"status": 0}, product(product_name="", nutriments={})])
def test_products_that_are_missing(client, online, answer):
    online.answers["openfoodfacts"] = answer
    assert client.get(f"/api/barcode/{BARS}").json() == {
        "barcode": BARS, "food": None, "known": None, "problem": "not_found",
    }


@pytest.mark.parametrize("changes, name, nutrients", [
    ({"nutriments": {"fiber_100g": 4.8}}, "Oat bars", {"fiber": 4.8}),
    ({"product_name": " ", "nutriments": {"energy-kcal_100g": 452}}, "", {"energy": 452}),
])
def test_what_is_known_about_an_incomplete_product(client, online, changes, name, nutrients):
    online.answers["openfoodfacts"] = product(**changes)
    result = client.get(f"/api/barcode/{BARS}").json()
    assert (result["food"], result["problem"]) == (None, "incomplete")
    known = result["known"]
    assert (known["name"], known["brand"], known["barcode"]) == (name, "Field & Mill", BARS)
    assert (known["nutrients"], known["units"][0]["grams"]) == (nutrients, 42)
    # It isn't a food yet
    assert client.get("/api/foods", params={"kind": "scanned"}).json() == []
    # Someone may have filled it in on Open Food Facts since
    online.answers["openfoodfacts"] = product()
    assert client.get(f"/api/barcode/{BARS}").json()["food"]["name"] == "Oat bars"


def test_usda_is_asked_next_if_there_is_a_key(client, online, monkeypatch):
    monkeypatch.setattr(settings, "fdc_api_key", "secret")
    online.answers["api.nal.usda.gov"] = {"foods": [
        {"gtinUpc": "00999", "description": "WRONG ONE", "foodNutrients": [{"nutrientNumber": "208", "value": 1}]},
        {
            "gtinUpc": "012345678905", "description": "OAT BARS, HONEY", "brandName": "FIELD & MILL",
            "servingSize": 42.0, "servingSizeUnit": "GRM", "householdServingFullText": "2 BARS",
            "foodNutrients": [
                {"nutrientNumber": "208", "value": 452}, {"nutrientNumber": "303", "value": 2.38},
                {"nutrientNumber": "539", "value": 24},
            ],
        },
    ]}
    food = client.get(f"/api/barcode/{BARS}").json()["food"]
    assert (food["name"], food["brand"], food["source"]) == ("Oat bars, honey", "Field & Mill", "usda_branded")
    assert food["nutrients"] == {"energy": 452, "iron": 2.38, "added_sugars": 24}
    assert food["units"][0]["label"] == "serving (2 bars)"


def test_usda_can_have_what_open_food_facts_lacks(client, online, monkeypatch):
    monkeypatch.setattr(settings, "fdc_api_key", "secret")
    online.answers["openfoodfacts"] = product(nutriments={})
    online.answers["api.nal.usda.gov"] = {"foods": [
        {"gtinUpc": "012345678905", "description": "OAT BARS", "foodNutrients": [{"nutrientNumber": "208", "value": 452}]},
    ]}
    assert client.get(f"/api/barcode/{BARS}").json()["food"]["source"] == "usda_branded"


def test_being_offline_is_not_the_same_as_not_found(client, online):
    online.answers["openfoodfacts"] = barcode_lookup.LookupFailed()
    assert client.get(f"/api/barcode/{BARS}").json()["problem"] == "offline"
    online.answers["openfoodfacts"] = product()
    assert client.get(f"/api/barcode/{BARS}").json()["food"], "and it's looked for again next time"


def test_your_own_food_wins_over_the_online_one(client, online):
    online.answers["openfoodfacts"] = product()
    client.get(f"/api/barcode/{BARS}")
    mine = client.post("/api/foods", json={"name": "Corrected", "barcode": "012345678905", "nutrients": {"energy": 440}})
    assert client.get(f"/api/barcode/{BARS}").json()["food"]["id"] == mine.json()["id"]


def test_a_deleted_product_comes_back_when_scanned_again(client, online):
    online.answers["openfoodfacts"] = product()
    food = client.get(f"/api/barcode/{BARS}").json()["food"]
    client.delete(f"/api/foods/{food['id']}")
    assert client.get(f"/api/barcode/{BARS}").json()["food"]["id"] == food["id"]


def test_lookups_can_be_turned_off(client, online, monkeypatch):
    monkeypatch.setattr(settings, "open_food_facts", False)
    assert client.get(f"/api/barcode/{BARS}").json()["problem"] == "not_found"
    assert online.asked == []


def test_bad_barcodes_are_refused(client, online):
    assert client.get("/api/barcode/123").status_code == 422
    assert online.asked == []


def test_the_app_says_who_it_is_and_keeps_the_key_out_of_logs(monkeypatch, caplog):
    seen = {}

    def answer(request):
        seen.update(request.headers, url=str(request.url))
        return httpx2.Response(500)

    real = httpx2.Client
    monkeypatch.setattr(httpx2, "Client", lambda **kw: real(transport=httpx2.MockTransport(answer), **kw))
    monkeypatch.setattr(settings, "contact_email", "me@example.com")
    monkeypatch.setattr(settings, "fdc_api_key", "secret")
    with pytest.raises(barcode_lookup.LookupFailed):
        barcode_lookup.find_in_usda_branded(BARS)
    assert seen["user-agent"] == f"smidgen/{__version__} (me@example.com)"
    assert seen["x-api-key"] == "secret"
    assert "secret" not in seen["url"]
    assert "secret" not in caplog.text


@pytest.mark.parametrize("text, measure", [
    ("2 cookies (28 g)", "2 cookies"), ("1 cup (240ml)", "1 cup"), ("30 g", ""), ("30g (1 oz)", ""),
    ("1 bar | 40 g", "1 bar"), ("0.5 cup (113 g)", "0.5 cup"), ("", ""),
])
def test_reading_serving_sizes(text, measure):
    assert barcode_lookup._measure(text) == measure
