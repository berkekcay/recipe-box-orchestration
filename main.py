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
from decimal import ROUND_HALF_UP, Decimal, localcontext
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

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


# A quantity at the very start of an ingredient, after optional leading whitespace.
# Alternatives are tried in order, so "1 1/2" is read as a mixed number, not as "1".
# The final lookahead stops a quantity from being cut out of a longer token: it must
# not be followed by another digit, "/", ".", "," or "-" (so "3-4 eggs" and "1,5 l"
# are left alone), but a unit glued to the number ("200g flour") is fine.
# The dec alternative may not be the whole part of a mixed number ("1" in "1 1/2"),
# so a mixed number that fails the lookahead ("1 1/2-inch", "1 1/2, divided") is
# left unchanged rather than half-scaled.
_QTY_RE = re.compile(
    r"""
    ^(?P<lead>\s*)
    (?P<qty>
        (?P<whole>\d+)\s+(?P<mnum>\d+)/(?P<mden>\d+)   # mixed number: 1 1/2
      | (?P<fnum>\d+)/(?P<fden>\d+)                     # fraction: 1/2
      | (?P<dec>\d+(?:\.\d+)?)(?!\s+\d+/)               # integer or decimal: 200, 1.5
    )
    (?![\d/.,\-])
    """,
    re.VERBOSE,
)

_TWO_PLACES = Decimal("0.01")


def _parse_qty(m: re.Match) -> Decimal | None:
    """Turn a _QTY_RE match into a number; None for a zero denominator like "1/0"."""
    if m["dec"] is not None:
        return Decimal(m["dec"])
    whole = Decimal(m["whole"] or 0)
    num, den = Decimal(m["mnum"] or m["fnum"]), Decimal(m["mden"] or m["fden"])
    if den == 0:
        return None
    return whole + num / den


def _format_qty(value: Decimal) -> str:
    """Round for display, then drop trailing zeros.

    Values of at least 0.01 are rounded to 2 decimal places, half up
    (0.125 -> "0.13", 0.375 -> "0.38", 400.00 -> "400"). Smaller positive values
    keep 2 significant figures instead, so they never collapse to "0"
    (0.0015 -> "0.0015", 0.0001234 -> "0.00012").
    """
    with localcontext() as ctx:
        ctx.prec = max(28, value.adjusted() + 4)
        if value >= _TWO_PLACES:
            step = _TWO_PLACES
        else:
            step = Decimal(1).scaleb(value.adjusted() - 1)
        text = format(value.quantize(step, rounding=ROUND_HALF_UP), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _scale_ingredient(item: str, factor: Decimal) -> str:
    """Scale the leading quantity of one ingredient; everything else stays as written."""
    m = _QTY_RE.match(item)
    if not m:
        return item
    qty = _parse_qty(m)
    if qty is None:
        return item
    return item[: m.start("qty")] + _format_qty(qty * factor) + item[m.end("qty"):]


class ScaledRecipe(BaseModel):
    id: int
    title: str
    ingredients: list[str] = Field(
        description="Ingredients with the leading quantity multiplied by factor and "
        "written as a decimal (\"1/2 cup\" x2 -> \"1 cup\"). Lines without a leading "
        "quantity are returned unchanged."
    )
    tags: list[str]
    factor: float = Field(description="The factor that was applied, echoed back as a float.")


@app.get("/recipes/{recipe_id}/scaled", response_model=ScaledRecipe)
def scaled_recipe(
    recipe_id: int,
    factor: float = Query(..., gt=0, allow_inf_nan=False, description="Finite number > 0"),
):
    """Return the recipe with every leading ingredient quantity multiplied by factor.

    Response: {id, title, ingredients, tags, factor}. Only a quantity at the start of
    an ingredient is rewritten: integers ("200 g"), decimals ("1.5 cups"), fractions
    ("1/2 tsp"), mixed numbers ("1 1/2 cups") and numbers glued to a unit ("200g").
    The new quantity is a decimal rounded as described in _format_qty (factor is a
    float, so a factor like 1/3 is not exact and can shift an exact half). Units,
    spacing and the rest of the text are kept exactly. The stored recipe is not changed.
    """
    recipe = get_recipe(recipe_id)
    exact = Decimal(str(factor))
    recipe["ingredients"] = [_scale_ingredient(i, exact) for i in recipe["ingredients"]]
    recipe["factor"] = factor
    return recipe
