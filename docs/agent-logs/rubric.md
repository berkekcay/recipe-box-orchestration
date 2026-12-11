# Critic rubric: Task 3, ingredient scaling

`GET /recipes/{id}/scaled?factor=2` returns the recipe with ingredient quantities scaled.
The critic signs off only when every item below holds and nothing is left to fix.

## Correctness
- Leading quantities are scaled: integers ("200 g flour"), decimals ("1.5 cups milk"),
  fractions ("1/2 tsp salt") and mixed numbers ("1 1/2 cups sugar").
- Units and the rest of the text stay exactly as written.
- Ingredients without a leading quantity ("salt to taste", "a pinch of pepper") are returned
  unchanged.
- Results read like a recipe: no float noise ("0.30000000000000004"), whole numbers without
  ".0", and a sensible rounding rule that is documented.
- The stored recipe is not changed by a scaled read.

## Validation
- `factor` must be a finite number greater than 0. Zero, negative, non-numeric, `nan` and
  `inf` are rejected with 422. Missing `factor` is 422.
- Unknown recipe id returns 404.

## Tests
- Each rule above has a pytest test. The existing tests still pass. Tests do not depend on
  data left by other tests.

## Clarity
- Small, named functions; no unexplained regular expressions; the code follows the style of
  `main.py`. The response shape is documented (what `factor` and the scaled list look like).
