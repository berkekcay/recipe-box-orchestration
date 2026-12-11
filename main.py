"""Recipe Box — starter app for Week 8.

A tiny FastAPI service for recipes and tags, with a static frontend. Use it as the
playground for concurrent multi-agent work and a generator-critic loop.

Run:
    pip install -r requirements.txt
    uvicorn main:app --reload
    # open http://localhost:8000/
Test:
    pytest
"""
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

BASE = Path(__file__).parent
DB_PATH = BASE / "recipes.db"

app = FastAPI(title="Recipe Box")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(get_db()) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS recipes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                ingredients TEXT NOT NULL,  -- JSON list of strings
                tags        TEXT NOT NULL   -- JSON list of strings
            )"""
        )
        conn.commit()


init_db()


class RecipeIn(BaseModel):
    title: str
    ingredients: list[str] = []
    tags: list[str] = []


def _row_to_recipe(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "ingredients": json.loads(row["ingredients"]),
        "tags": json.loads(row["tags"]),
    }


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


@app.post("/recipes")
def create_recipe(recipe: RecipeIn):
    with closing(get_db()) as conn:
        cur = conn.execute(
            "INSERT INTO recipes (title, ingredients, tags) VALUES (?, ?, ?)",
            (recipe.title, json.dumps(recipe.ingredients), json.dumps(recipe.tags)),
        )
        conn.commit()
        rid = cur.lastrowid
    return {"id": rid, **recipe.model_dump()}


@app.get("/recipes")
def list_recipes(tag: str | None = None):
    with closing(get_db()) as conn:
        rows = conn.execute("SELECT * FROM recipes ORDER BY id").fetchall()
    recipes = [_row_to_recipe(r) for r in rows]
    # Case-insensitive match after trimming; an empty/blank tag means no filter.
    wanted = (tag or "").strip().lower()
    if wanted:
        recipes = [r for r in recipes if wanted in (t.strip().lower() for t in r["tags"])]
    return recipes


@app.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int):
    with closing(get_db()) as conn:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown recipe")
    return _row_to_recipe(row)


def _parse_ids(raw: str) -> list[int]:
    """Parse "1,2,3" into unique ints, keeping first-seen order."""
    parts = [p.strip() for p in raw.split(",")]
    if any(p == "" for p in parts):
        raise HTTPException(status_code=422, detail="ids must be a comma-separated list of integers")
    try:
        ids = [int(p) for p in parts]
    except ValueError:
        raise HTTPException(status_code=422, detail="ids must be a comma-separated list of integers")
    return list(dict.fromkeys(ids))


def _merge_ingredients(recipes: list[dict]) -> list[str]:
    """De-duplicate case-insensitively after trimming; first spelling wins."""
    seen: dict[str, str] = {}
    for recipe in recipes:
        for item in recipe["ingredients"]:
            name = item.strip()
            if name and name.lower() not in seen:
                seen[name.lower()] = name
    return list(seen.values())


@app.get("/shopping-list")
def shopping_list(ids: str):
    recipe_ids = _parse_ids(ids)
    placeholders = ",".join("?" * len(recipe_ids))
    with closing(get_db()) as conn:
        rows = conn.execute(
            f"SELECT * FROM recipes WHERE id IN ({placeholders})", recipe_ids
        ).fetchall()
    by_id = {r["id"]: _row_to_recipe(r) for r in rows}
    missing = [rid for rid in recipe_ids if rid not in by_id]
    if missing:
        raise HTTPException(status_code=404, detail=f"unknown recipe ids: {missing}")
    recipes = [by_id[rid] for rid in recipe_ids]
    return {"recipe_ids": recipe_ids, "items": _merge_ingredients(recipes)}


# Leading quantity: mixed number "1 1/2", fraction "1/2", or decimal "200" / "0.5".
_QTY_RE = re.compile(r"^\s*(?:(\d+)\s+(\d+)/(\d+)|(\d+)/(\d+)|(\d+(?:\.\d+)?))(?=\s|$)")


def _format_qty(value: float) -> str:
    """Round to 2 decimals and drop trailing zeros: 400.0 -> "400", 0.25 -> "0.25"."""
    text = f"{round(value, 2):.2f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _scale_ingredient(item: str, factor: float) -> str:
    """Scale the leading quantity of an ingredient; leave it alone if there is none."""
    m = _QTY_RE.match(item)
    if not m:
        return item
    whole, num, den, fnum, fden, plain = m.groups()
    if whole is not None:
        if int(den) == 0:
            return item
        qty = int(whole) + int(num) / int(den)
    elif fnum is not None:
        if int(fden) == 0:
            return item
        qty = int(fnum) / int(fden)
    else:
        qty = float(plain)
    return _format_qty(qty * factor) + item[m.end():]


@app.get("/recipes/{recipe_id}/scaled")
def scaled_recipe(recipe_id: int, factor: float = Query(..., gt=0, le=1000)):
    recipe = get_recipe(recipe_id)
    recipe["ingredients"] = [_scale_ingredient(i, factor) for i in recipe["ingredients"]]
    recipe["factor"] = factor
    return recipe
