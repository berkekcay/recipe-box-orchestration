# Starter — Recipe Box

A tiny FastAPI + SQLite service with a static frontend. Your playground for concurrent
agents and a generator–critic loop.

## Setup
```bash
pip install -r requirements.txt
pytest                      # 3 tests should pass
uvicorn main:app --reload   # http://localhost:8000  (UI at /, docs at /docs)
```

## Endpoints
- `POST /recipes` `{ "title": ..., "ingredients": [...], "tags": [...] }`
- `GET /recipes`, `GET /recipes/{id}`
- `GET /recipes?tag=breakfast`: only recipes with that tag (case-insensitive) (Task 2)
- `GET /shopping-list?ids=1,2,3`: merged, de-duplicated ingredients (Task 1)
- `GET /recipes/{id}/scaled?factor=2`: quantities scaled; see `/docs` for the rules (Task 3)

## Week 8 work
- `writeup.md`: concurrency notes, the generator-critic loop, autonomy, what I learned
- `docs/agent-logs/`: the concurrent-agents log, the critic rubric and the full
  generator-critic transcript

## Parallel work with git worktrees
```bash
git worktree add ../recipe-task-a -b task-a
git worktree add ../recipe-task-b -b task-b
```

## Files
- `main.py` — the app
- `static/index.html` — minimal UI
- `test_main.py` — pytest suite
- `docs/TASKS.md` — independent tasks (safe to run in parallel)
