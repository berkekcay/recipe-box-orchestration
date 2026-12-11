# Part II log: generator-critic loop (Task 3, ingredient scaling)

Two separate Claude Code subagents (Claude Opus 5.5), each with its own context:

- **Generator**: writes and revises the code in worktree `../recipe-task-c` (branch `task-c`).
  It did not get the rubric in round 1, only the task, so the first draft shows what an
  unguided agent produces.
- **Critic**: reviews against [`rubric.md`](rubric.md), may not edit the repository (probes go
  to a scratch folder), runs the tests and its own edge cases, and answers in a fixed format:
  `VERDICT: APPROVE | REVISE`, numbered `ISSUES` with severity and a reproduction, `CHECKED`.
- **Orchestrator** (the main session): relays the critic's text to the generator unchanged,
  and the generator's commit to the critic. It does not edit code itself.

Result: **v1 → REVISE (8 issues) → v2 → REVISE (1 new issue) → v3 → APPROVE**, i.e. two
revision rounds. Commits: `1be5ea2` (v1), `855be65` (v2), `1406bc4` (v3).

---

## Round 0: generator, v1 (`1be5ea2`)

> Scales the leading number of each ingredient: whole numbers and decimals (`200`, `1.5`),
> fractions (`1/2`) and mixed numbers (`1 1/2`). Rounded to 2 decimals with trailing zeros
> dropped. Ingredients with no leading number come back unchanged. `factor` is required,
> `> 0` and `<= 1000`; missing, non-numeric or out-of-range is 422; unknown recipe 404. The
> stored recipe is never changed. Response: the recipe plus `factor`. 16 tests pass.
> Known limits: no unit conversion or plurals; `flour 200 g` not scaled; no unicode
> fractions; `200g flour` not scaled (the number must be followed by a space).

## Round 1: critic on v1 — VERDICT: REVISE

1. **[major] Validation/Tests.** `nan` and `inf` are rejected only by accident, through the
   `le=1000` cap the rubric does not ask for, with a misleading message ("less than or equal
   to 1000"); the cap also rejects valid factors such as 5000. No test covers nan/inf.
   Fix: `Query(..., gt=0, allow_inf_nan=False)`, drop the cap, test nan/inf/-inf.
2. **[major] Clarity.** Response shape and rounding rule are undocumented: no endpoint
   docstring, no response model, the OpenAPI 200 schema is `{}`.
3. **[minor] Rounding.** Positive quantities can become "0" (`factor=0.001` on
   "1.5 cups milk" gives "0 cups milk"); `round()` followed by `:.2f` rounds halves
   inconsistently (0.125 gives "0.12" but 0.375 gives "0.38"). Use one explicit rule.
4. **[minor] Whitespace.** `"  200 g flour"` loses its leading spaces.
5. **[minor] Glued units.** `"200g flour"` is silently not scaled.
6. **[minor] Regex clarity.** The lookahead and six positional groups are unexplained;
   two duplicated zero-denominator branches.
7. **[minor] Test isolation.** The 404 test hardcodes id 99999 against the persistent
   database; the critic inserted id 99999 into a copy and the test failed.
8. **[major] Style.** The commit converted `main.py` and `test_main.py` from LF to CRLF:
   the diff shows +316/-244 for a change that is really +77/-1 (`git diff -w`).

CHECKED: the suite on a fresh database copy (16 passed), all number formats at factor 2,
units and trailing text kept, unchanged lines, no float noise, stored recipe unchanged,
404s, and 422 for zero, negative, `1e-400`, non-numeric and missing factors.

## Round 1: generator, v2 (`855be65`)

> 1. `Query(..., gt=0, allow_inf_nan=False)`, cap removed; the 422 test covers missing,
>    empty, 0, -1, abc, nan, inf, -inf; a new test checks factor=5000 works.
> 2. A `ScaledRecipe` response model; field descriptions and the endpoint docstring document
>    the shape, the float factor, decimals ("1/2" becomes "1") and the rounding rule.
> 3. One rule: `Decimal`, round half up; values of 0.01 or more get 2 decimals (0.125 to
>    "0.13"); smaller values keep 2 significant figures ("0.0015", never "0").
> 4. Only the number is replaced; spacing stays exactly as written.
> 5. "200g butter" now becomes "400g butter"; a number followed by a digit, "/", ".", ","
>    or "-" is left alone, so "3-4 eggs", "1,5 l water" and "1/0 cup" stay unchanged.
> 6. `re.VERBOSE`, named groups, a comment per case; one `_parse_qty` helper.
> 7. The 404 test uses id 0, which SQLite never assigns.
> 8. LF restored: the diff is +174/-2 with and without `-w`.
> 20 tests pass. One limit the critic might raise: a factor like 1/3 arrives as the float
> 0.3333333333333333, so 3/8 × 1/3 shows "0.12", not "0.13".

## Round 2: critic on v2 — VERDICT: REVISE

1. **[major] Correctness.** A mixed number followed by "-" or "," is half-scaled. The new
   lookahead rejects the mixed-number alternative, the regex backtracks to the decimal
   alternative, which takes only the whole part, and only that gets scaled. At factor 2:
   `"1 1/2-inch piece ginger"` gives `"2 1/2-inch piece ginger"`, `"2 1/2-3 cups stock"`
   gives `"4 1/2-3 cups stock"`, `"1 1/2, divided"` gives `"2 1/2, divided"`; at 0.001 the
   first becomes `"0.001 1/2-inch piece ginger"`. Expected: the whole quantity scaled, or
   the line unchanged like `"3-4 eggs"`, never half-scaled. Fix idea: `(?!\s+\d+/)` after
   the decimal group.

CHECKED: all 8 round-1 issues reproduced as fixed (nan/inf/-inf give "Input should be a
finite number", 5000 works, documented model, half-up rounding 0.125 to 0.13 and 2.675 to
2.68, tiny values never 0, spacing kept, "200g flour" scaled, VERBOSE regex, id 0, LF). On
the generator's 1/3 note: not a rubric violation, because the client cannot send exactly
1/3; the documented rule is applied correctly to the float that arrives.

## Round 2: generator, v3 (`1406bc4`)

> The integer/decimal case can no longer match the whole part of a mixed number
> (`(?!\s+\d+/)`, explained in a regex comment). A mixed number followed by "-" or "," is
> returned unchanged, like "3-4 eggs": in "1 1/2-inch piece" the number is a size, not an
> amount, so rewriting it would be wrong. "1,5 l" stays safe. The docstring notes that a
> factor like 1/3 is not exact. New unchanged-cases: "1 1/2-inch piece ginger",
> "2 1/2-3 cups stock", "1 3/4-ounce can", "1 1/2, divided", "1/2-3/4 cup", "1.5-2 cups";
> "1 1/2 cups sugar" still scales fully. 20 tests pass; LF; +12/-3 against v2.

## Round 3: critic on v3 — VERDICT: APPROVE

ISSUES: none.

CHECKED: the round-2 cases now come back unchanged at factors 2, 0.001 and 1000, with
tests. No regressions: mixed numbers still scale (`"1 1/2 cups sugar"` to `"3 cups sugar"`,
`"10 1/2 oz"` to `"21 oz"`, tab-led and double-spaced forms), `"2 12-oz cans"` to
`"4 12-oz cans"`, `"200g flour"` to `"400g flour"`, leading spaces kept; ranges, `"1,5 l"`
and zero denominators unchanged; half-up rounding holds and tiny values never round to 0;
the stored recipe is unchanged; nan, inf, -inf, 1e400, 0, -0, negative, non-numeric and
missing factors give 422, 5000 works, ids 0 and -1 give 404; shape and rounding are
documented; LF line endings. On a fresh `git archive` export the suite passes 20/20, again
on a rerun, and every test passes alone. Non-blocking note: `"4 1/4-inch slices"` is now
left unchanged instead of scaled, which is safe under the rubric.

---

## What the loop caught that a single agent did not

- Two **real bugs**: tiny factors printing "0", and the half-scaled mixed number that v2's
  own fix introduced. The second is the best argument for the loop: the generator's fix for
  round 1 created it, and only a second independent look found it.
- An **accidental guard**: nan/inf were rejected for the wrong reason (a cap nobody asked for).
- A **process problem** invisible in the tests: the CRLF rewrite that hid a 77-line change
  inside a 560-line diff.
