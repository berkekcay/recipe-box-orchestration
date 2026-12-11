import uuid

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_create_and_get_recipe():
    r = client.post(
        "/recipes",
        json={"title": "Pancakes", "ingredients": ["flour", "milk"], "tags": ["breakfast"]},
    )
    assert r.status_code == 200
    rid = r.json()["id"]
    r2 = client.get(f"/recipes/{rid}")
    assert r2.status_code == 200
    assert r2.json()["title"] == "Pancakes"
    assert r2.json()["tags"] == ["breakfast"]


def test_list_recipes():
    client.post("/recipes", json={"title": "Toast"})
    r = client.get("/recipes")
    assert r.status_code == 200
    assert any(rec["title"] == "Toast" for rec in r.json())


def test_unknown_recipe_404():
    r = client.get("/recipes/99999")
    assert r.status_code == 404


def _make(title, ingredients):
    r = client.post("/recipes", json={"title": title, "ingredients": ingredients})
    return r.json()["id"]


def test_shopping_list_merges_and_dedupes():
    a = _make("Omelette", ["eggs", " Milk ", "salt"])
    b = _make("Crepes", ["flour", "milk", "Eggs", "sugar"])
    r = client.get(f"/shopping-list?ids={a},{b}")
    assert r.status_code == 200
    assert r.json()["items"] == ["eggs", "Milk", "salt", "flour", "sugar"]
    assert r.json()["recipe_ids"] == [a, b]


def test_shopping_list_duplicate_ids_count_once():
    a = _make("Tea", ["tea", "water"])
    r = client.get(f"/shopping-list?ids={a},{a}, {a}")
    assert r.status_code == 200
    assert r.json() == {"recipe_ids": [a], "items": ["tea", "water"]}


def test_shopping_list_unknown_id_404():
    a = _make("Soup", ["water"])
    r = client.get(f"/shopping-list?ids={a},99999,99998")
    assert r.status_code == 404
    assert "99999" in r.json()["detail"]
    assert "99998" in r.json()["detail"]


def test_shopping_list_bad_ids_422():
    for query in ["?ids=", "?ids=1,abc", "?ids=1,,2", "?ids=,", ""]:
        r = client.get(f"/shopping-list{query}")
        assert r.status_code == 422, query


def _unique_tag(name: str) -> str:
    # Tests share one SQLite file, so make tags unique per run.
    return f"{name}-{uuid.uuid4().hex[:8]}"


def test_filter_by_tag_match():
    brunch = _unique_tag("brunch")
    a = client.post("/recipes", json={"title": "Waffles", "tags": [brunch, "sweet"]}).json()
    b = client.post("/recipes", json={"title": "Omelette", "tags": [_unique_tag("savory")]}).json()
    r = client.get("/recipes", params={"tag": brunch})
    assert r.status_code == 200
    ids = [rec["id"] for rec in r.json()]
    assert ids == [a["id"]]
    assert b["id"] not in ids


def test_filter_by_tag_no_match():
    r = client.get("/recipes", params={"tag": _unique_tag("does-not-exist")})
    assert r.status_code == 200
    assert r.json() == []


def test_filter_by_tag_case_insensitive_and_trimmed():
    crunchy = _unique_tag("crunchy")
    a = client.post("/recipes", json={"title": "Granola", "tags": [crunchy.upper()]}).json()
    r = client.get("/recipes", params={"tag": f"  {crunchy.title()} "})
    assert r.status_code == 200
    assert [rec["id"] for rec in r.json()] == [a["id"]]


def test_no_tag_or_empty_tag_returns_all():
    client.post("/recipes", json={"title": "Porridge", "tags": [_unique_tag("oats")]})
    everything = client.get("/recipes").json()
    assert any(rec["title"] == "Porridge" for rec in everything)
    assert client.get("/recipes", params={"tag": ""}).json() == everything
    assert client.get("/recipes", params={"tag": "   "}).json() == everything


def test_scaled_doubles_every_quantity_form():
    rid = _make(
        "Bread",
        ["200 g flour", "1.5 cups milk", "1/2 tsp salt", "1 1/2 cups sugar", "200g butter"],
    )
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 2})
    assert r.status_code == 200
    assert r.json() == {
        "id": rid,
        "title": "Bread",
        "ingredients": ["400 g flour", "3 cups milk", "1 tsp salt", "3 cups sugar", "400g butter"],
        "tags": [],
        "factor": 2.0,
    }


def test_scaled_keeps_text_without_leading_quantity():
    items = [
        "salt to taste", "a pinch of pepper", "eggs (2)", "3-4 eggs", "1,5 l water", "1/0 cup",
        "1/2-3/4 cup", "1.5-2 cups",
        # Mixed numbers followed by "-" or "," are left whole, never half-scaled.
        "1 1/2-inch piece ginger", "2 1/2-3 cups stock", "1 3/4-ounce can", "1 1/2, divided",
    ]
    rid = _make("Odds", items)
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 3})
    assert r.json()["ingredients"] == items


def test_scaled_keeps_spacing_and_units_exactly():
    rid = _make("Spacing", ["  200  g  Flour ", "\t2 Eggs"])
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 2})
    assert r.json()["ingredients"] == ["  400  g  Flour ", "\t4 Eggs"]


def test_scaled_rounding_rule():
    rid = _make("Rounding", ["100 ml oil", "1 lemon", "0.1 g saffron", "1/8 cup", "3/8 cup"])
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 1 / 3})
    assert r.json()["ingredients"][:4] == ["33.33 ml oil", "0.33 lemon", "0.03 g saffron", "0.04 cup"]
    # Halfway values always round up: 0.125 -> 0.13 and 0.375 -> 0.38.
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 1})
    assert r.json()["ingredients"][3:] == ["0.13 cup", "0.38 cup"]
    # No float noise: 0.1 * 3 is 0.3, not 0.30000000000000004.
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 3})
    assert r.json()["ingredients"][2] == "0.3 g saffron"


def test_scaled_tiny_quantity_never_becomes_zero():
    rid = _make("Tiny", ["1.5 cups milk"])
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 0.001})
    assert r.json()["ingredients"] == ["0.0015 cups milk"]


def test_scaled_large_factor_is_allowed():
    rid = _make("Feast", ["200 g flour"])
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 5000})
    assert r.status_code == 200
    assert r.json()["ingredients"] == ["1000000 g flour"]


def test_scaled_does_not_change_stored_recipe():
    rid = _make("Rice", ["300 g rice"])
    client.get(f"/recipes/{rid}/scaled", params={"factor": 3})
    assert client.get(f"/recipes/{rid}").json()["ingredients"] == ["300 g rice"]


def test_scaled_unknown_recipe_404():
    # SQLite AUTOINCREMENT ids start at 1, so id 0 can never exist.
    r = client.get("/recipes/0/scaled", params={"factor": 2})
    assert r.status_code == 404


def test_scaled_bad_factor_422():
    rid = _make("Tea", ["1 bag tea"])
    bad = ["", "?factor=", "?factor=0", "?factor=-1", "?factor=abc",
           "?factor=nan", "?factor=inf", "?factor=-inf"]
    for query in bad:
        r = client.get(f"/recipes/{rid}/scaled{query}")
        assert r.status_code == 422, query
