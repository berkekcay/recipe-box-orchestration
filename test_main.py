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
