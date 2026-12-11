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


def test_scaled_doubles_quantities():
    rid = _make("Bread", ["200 g flour", "1.5 tsp salt", "1/2 cup water", "1 1/2 tbsp oil", "yeast"])
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 2})
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == rid
    assert body["title"] == "Bread"
    assert body["factor"] == 2
    assert body["ingredients"] == ["400 g flour", "3 tsp salt", "1 cup water", "3 tbsp oil", "yeast"]


def test_scaled_fractional_factor_and_rounding():
    rid = _make("Dressing", ["100 ml oil", "1 lemon", "3 cloves garlic"])
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 0.5})
    assert r.status_code == 200
    assert r.json()["ingredients"] == ["50 ml oil", "0.5 lemon", "1.5 cloves garlic"]
    r = client.get(f"/recipes/{rid}/scaled", params={"factor": 1 / 3})
    assert r.json()["ingredients"] == ["33.33 ml oil", "0.33 lemon", "1 cloves garlic"]


def test_scaled_does_not_change_stored_recipe():
    rid = _make("Rice", ["300 g rice"])
    client.get(f"/recipes/{rid}/scaled", params={"factor": 3})
    assert client.get(f"/recipes/{rid}").json()["ingredients"] == ["300 g rice"]


def test_scaled_unknown_recipe_404():
    r = client.get("/recipes/99999/scaled", params={"factor": 2})
    assert r.status_code == 404


def test_scaled_bad_factor_422():
    rid = _make("Tea", ["1 bag tea"])
    for query in ["", "?factor=0", "?factor=-1", "?factor=abc", "?factor=5000"]:
        r = client.get(f"/recipes/{rid}/scaled{query}")
        assert r.status_code == 422, query
