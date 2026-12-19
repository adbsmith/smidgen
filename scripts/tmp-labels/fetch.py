"""Temporary: gets photos of real nutrition labels from Open Food Facts, with what people typed in from them."""
import json, pathlib, sys, time, urllib.parse, urllib.request

out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
AGENT = {"User-Agent": "smidgen-label-test/1.0 (https://github.com/adbsmith/smidgen)"}
FIELDS = "code,lang,product_name,serving_size,serving_quantity,nutrition_data_per,nutriments,image_nutrition_url,categories_tags"


def get(url, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as answer:
                return answer.read()
        except Exception as error:
            print("  again:", type(error).__name__, error, file=sys.stderr)
            time.sleep(8 * (n + 1))


found = {}
for wanted, query in [
    (90, {"countries_tags_en": "united-states", "states_tags_en": "nutrition-photo-selected"}),
    (45, {"countries_tags_en": "united-states", "categories_tags_en": "dietary-supplements"}),
    (15, {"countries_tags_en": "canada", "states_tags_en": "nutrition-photo-selected"}),
]:
    count = 0
    for page in range(1, 6):
        if count >= wanted:
            break
        url = "https://world.openfoodfacts.org/api/v2/search?" + urllib.parse.urlencode(
            {**query, "fields": FIELDS, "page_size": 100, "page": page, "sort_by": "unique_scans_n"})
        data = get(url)
        products = json.loads(data).get("products", []) if data else []
        print(query, "page", page, "has", len(products), file=sys.stderr)
        for product in products:
            photo = product.get("image_nutrition_url")
            if not photo or product["code"] in found or count >= wanted:
                continue
            picture = get(photo.replace(".400.jpg", ".full.jpg"), tries=2)
            time.sleep(0.4)
            if not picture:
                continue
            (out / f"{product['code']}.jpg").write_bytes(picture)
            product["kind"] = next(iter(query.values())) + "/" + list(query.values())[1]
            product["nutriments"] = {k: v for k, v in product.get("nutriments", {}).items() if k.endswith(("_serving", "_100g", "_unit"))}
            found[product["code"]] = product
            count += 1
        time.sleep(7)
(out / "products.json").write_text(json.dumps(list(found.values())))
print(len(found), "photos", file=sys.stderr)
