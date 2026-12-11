# Part I log: two agents at the same time

Orchestrator: one Claude Code session (Claude Opus 5.5). It created the worktrees, started
both agents in the background in the same turn, waited for both, and merged. Agents: two
Claude Code subagents (general-purpose), each with a fresh context and only its brief.

## Setup

```text
$ git worktree add ../recipe-task-a -b task-a
$ git worktree add ../recipe-task-b -b task-b
$ git worktree list
C:/Users/berke.akcay/Desktop/berke-proje/recipe-box-orchestration 7a3306e [main]
C:/Users/berke.akcay/Desktop/berke-proje/recipe-task-a            7a3306e [task-a]
C:/Users/berke.akcay/Desktop/berke-proje/recipe-task-b            7a3306e [task-b]
2026-12-11T09:54:54+03:00
```

Both worktrees share one Python virtual environment (read-only use) but nothing else: each
has its own files, its own branch and its own `recipes.db` (the database path is relative
to `main.py`, so the two test runs never touched the same SQLite file).

## The two briefs (summarised)

Both briefs had the same guard rails:

- "The ONLY directory you may modify" is your worktree; do not read or modify the other
  worktree or the main checkout.
- Do not push, do not create branches, do not touch git config.
- Keep the existing tests passing, do not reformat unrelated code, commit on your branch.
- Report start and end times (`date -Iseconds`), files, behaviour chosen, tests, commit.

| | Agent A | Agent B |
| --- | --- | --- |
| Task | 1. Shopping list: `GET /shopping-list?ids=1,2,3` | 2. Tag filter: `GET /recipes?tag=breakfast` |
| Worktree / branch | `../recipe-task-a` / `task-a` | `../recipe-task-b` / `task-b` |
| Started | 09:55:05 | 09:55:11 |
| Finished | 09:55:28 | 09:55:43 |
| Commit | `30c784f` | `89bce31` |
| Tests | 7 passed (3 old + 4 new) | 7 passed (3 old + 4 new) |

The two runs overlap from 09:55:11 to 09:55:28: they worked at the same time.

## What each agent reported

**Agent A (shopping list).** Added `_parse_ids`, `_merge_ingredients` and the endpoint
(+39 lines in `main.py`, +35 in `test_main.py`). One `SELECT ... WHERE id IN (...)`; repeated
ids count once and keep first-seen order; ingredients are de-duplicated case-insensitively
after trimming, keeping the first spelling (" Milk " and "milk" become "Milk"); blank
ingredients are skipped. Response `{"recipe_ids": [...], "items": [...]}`. Unknown ids give
404 naming all of them; empty or malformed `ids` (`ids=`, `ids=1,abc`, `ids=1,,2`) give 422.

**Agent B (tag filter).** `list_recipes` takes an optional `tag`; rows load as before and
are filtered in Python. Matching ignores case and surrounding spaces on both sides; an
empty or blank `tag=` means no filter; an unknown tag returns `[]`, not 404. Tests add a
random suffix to their tags because the suite shares one database file, and the agent ran
the suite twice to prove it. It left `static/index.html` alone on purpose: "it was
optional, and leaving it alone avoids a merge conflict if Agent A edits the same file."

## Landing both: the one collision

```text
$ git merge --no-ff task-a        # clean
$ git merge --no-ff task-b
Auto-merging main.py
Auto-merging test_main.py
CONFLICT (content): Merge conflict in test_main.py
```

`main.py` merged by itself: A added new functions at the end, B changed the body of
`list_recipes`, different hunks. `test_main.py` conflicted because both agents appended
their tests at the very end of the file, so git saw two different insertions at the same
spot. Resolution: keep both blocks (they are independent), then run the suite twice.

```text
$ pytest -q        # 11 passed
$ pytest -q        # 11 passed (again, to check the shared database)
```

## Risks and how they were handled

| Risk | What happened | Mitigation used |
| --- | --- | --- |
| Agents editing each other's files | Did not happen | Separate worktrees and a hard "only this directory" rule in each brief |
| Shared state (SQLite file) | No clash | Each worktree has its own `recipes.db`; Agent B made its test data unique |
| Same-file edits | `test_main.py` append conflict | Expected for "append at the end" edits; resolved by keeping both, then re-testing |
| Shared UI file | Avoided | Agent B skipped the optional UI change to stay out of a likely conflict |
| An agent pushing or rewriting history | Did not happen | Briefs forbade push, branch creation and git config; the orchestrator did all merges |
