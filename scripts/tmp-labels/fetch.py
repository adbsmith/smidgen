"""Temporary: gets photos of real nutrition labels from Open Food Facts, with what people typed in from them."""
import json, pathlib, sys, time, urllib.parse, urllib.request

out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
AGENT = {"User-Agent": "smidgen-label-test/1.0 (https://github.com/adbsmith/smidgen)"}
FIELDS = "code,lang,product_name,brands,serving_size,serving_quantity,nutrition_data_per,nutriments,image_nutrition_url,selected_images,images,categories_tags"
say = lambda *words: print(*words, file=sys.stderr, flush=True)


def get(url, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as answer:
                return answer.read()
        except Exception as error:
            say("  again:", type(error).__name__, error, url[:90])
            time.sleep(6 * (n + 1))


def photo_of(product):
    """The address of the largest copy of a product's nutrition photo"""
    if url := product.get("image_nutrition_url"):
        return url.replace(".400.jpg", ".full.jpg")
    chosen = ((product.get("selected_images") or {}).get("nutrition") or {}).get("display") or {}
    if chosen:
        return (chosen.get("en") or next(iter(chosen.values()))).replace(".400.jpg", ".full.jpg")
    images = product.get("images") or {}
    for name in ("nutrition_en", "nutrition", "nutrition_fr"):
        if rev := (images.get(name) or {}).get("rev"):
            code = product["code"].zfill(13)
            return f"https://images.openfoodfacts.org/images/products/{code[:3]}/{code[3:6]}/{code[6:9]}/{code[9:]}/{name}.{rev}.full.jpg"


found, shown = {}, False
for wanted, query in [
    (110, {"countries_tags_en": "united-states", "states_tags_en": "nutrition-photo-selected"}),
    (70, {"countries_tags_en": "united-states", "categories_tags_en": "dietary-supplements"}),
    (40, {"countries_tags_en": "canada", "states_tags_en": "nutrition-photo-selected"}),
    (25, {"countries_tags_en": "united-kingdom", "states_tags_en": "nutrition-photo-selected"}),
]:
    count = 0
    for page in (1, 2, 3, 4, 5):
        if count >= wanted:
            break
        url = "https://world.openfoodfacts.org/api/v2/search?" + urllib.parse.urlencode(
            {**query, "fields": FIELDS, "page_size": 100, "page": page, "sort_by": "unique_scans_n"})
        data = get(url)
        products = json.loads(data).get("products", []) if data else []
        say(query, "page", page, "has", len(products), "with photo:", sum(bool(photo_of(p)) for p in products))
        if products and not shown:
            shown = True
            say("an example:", json.dumps(products[0])[:3000])
        for product in products:
            if count >= wanted or product["code"] in found:
                continue
            photo = photo_of(product)
            if not photo:
                continue
            picture = get(photo, tries=2)
            time.sleep(0.5)
            if not picture:
                continue
            (out / f"{product['code']}.jpg").write_bytes(picture)
            found[product["code"]] = {
                "kind": "/".join(query.values()), "photo": photo,
                **{k: product.get(k) for k in ("code", "lang", "product_name", "brands", "serving_size", "serving_quantity", "nutrition_data_per")},
                "nutriments": {k: v for k, v in (product.get("nutriments") or {}).items() if k.endswith(("_serving", "_100g", "_unit"))},
            }
            count += 1
        time.sleep(6)
(out / "products.json").write_text(json.dumps(list(found.values())))
say(len(found), "photos")
