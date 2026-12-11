# Week 8 writeup: Agent Orchestration (Recipe Box)

Berke Eren Akçay. Tool: Claude Code (Claude Opus 5.5). One main session acted as the
orchestrator and started separate subagents; each subagent had a fresh context and only
the brief it was given. Full logs: [`docs/agent-logs/`](docs/agent-logs/).

## Part I: two concurrent agents

**Tasks.** Task 1, shopping list (`GET /shopping-list?ids=1,2,3`), and Task 2, tag filter
(`GET /recipes?tag=breakfast`). They are independent: different endpoints, no shared data.

**Worktrees.** `git worktree add ../recipe-task-a -b task-a` and `../recipe-task-b -b task-b`,
both from the starter commit. Both agents were started in the same turn and ran in the
background. Their own timestamps overlap: Agent A worked 09:55:05 to 09:55:28, Agent B
09:55:11 to 09:55:43.

**Keeping them apart.** Each brief named one directory as the only place the agent could
write, and forbade the other worktree, the main checkout, pushing, new branches and git
config. Each worktree has its own `recipes.db` because the database path is relative to
`main.py`. Agent B also made its test data unique, since the suite shares one database file.

**Collisions.** One, and it was predictable: both agents appended tests to the end of
`test_main.py`, so merging the second branch conflicted at the same insertion point.
`main.py` merged cleanly because the edits were in different functions. I resolved it by
keeping both blocks and ran the suite twice (11 passed both times). Agent B avoided a second
likely conflict on its own: it skipped the optional UI change because the other agent might
touch `static/index.html` too. Details: [`concurrent-agents.md`](docs/agent-logs/concurrent-agents.md).

**Risks I see.** Worktrees isolate files, not shared resources: a database, a port, a
cache directory or an external service can still collide. And "append at the end" is the
most common edit an agent makes, so two agents touching the same file almost always
conflict there. The fix is cheap (keep both), but a human has to look at it.

## Part II: generator-critic loop

**Task 3, ingredient scaling** (`GET /recipes/{id}/scaled?factor=2`), in its own worktree.
The critic reviewed against a written rubric ([`rubric.md`](docs/agent-logs/rubric.md):
correctness, validation, tests, clarity), could not edit the code, and had to give a
reproduction for every issue.

| Round | Generator | Critic |
| --- | --- | --- |
| 1 | v1 `1be5ea2`: scaling with a 2-decimal round, factor `<= 1000` | REVISE, 8 issues: nan/inf rejected by accident, undocumented shape and rounding, tiny factors print "0", inconsistent halves, lost spaces, "200g" skipped, unclear regex, test depends on DB state, CRLF rewrite of both files |
| 2 | v2 `855be65`: all 8 fixed (`allow_inf_nan=False`, response model, `Decimal` half-up with 2 significant figures for tiny values, LF) | REVISE, 1 new issue: v2's own lookahead half-scales mixed numbers before "-" or "," (`"1 1/2-inch piece"` to `"2 1/2-inch piece"`) |
| 3 | v3 `1406bc4`: mixed numbers before "-" or "," stay unchanged, with tests | APPROVE: no issues; 20/20 on a fresh export, twice, and each test alone |

Two revision rounds. The full transcript, with every issue and reproduction, is in
[`generator-critic.md`](docs/agent-logs/generator-critic.md).

## Autonomy and supervision

| Agent | Could | Could not | How I supervised |
| --- | --- | --- | --- |
| Agent A, Agent B | Edit and commit in their own worktree; run tests | Touch other directories, push, branch, change git config | Read both reports and diffs, did the merges myself, resolved the conflict, re-ran the suite |
| Generator | Edit and commit in its worktree; run tests | Approve its own work | Its work only counted after the critic's verdict |
| Critic | Read the code, run tests and probe scripts in a scratch folder | Edit the repository | It had to answer in a fixed format with a reproduction per issue, so every claim was checkable |
| Orchestrator (me + main session) | Merge to `main` | Change the agents' code silently | Relayed critic text to the generator unchanged; nothing reached `main` without passing tests |

The agents got high autonomy inside a small box (one directory, one branch, no network
actions) and none outside it. That trade worked: the agents never needed to ask anything,
and nothing they did could damage the main branch.

## What I learned

Running agents in parallel was cheap to set up and fast: two features in about 40 seconds of
agent time. The cost moved to integration, where the predictable conflict landed. Worktrees
solve file isolation but not shared state, so briefs have to name the shared things (the
database here) explicitly. The generator-critic loop was worth more than I expected: the
best catch was a bug the generator introduced while fixing the critic's first round, which
only a second independent review found. A strict written rubric and a "reproduction for
every issue" rule kept the critic concrete instead of vague, and kept its review checkable
by me.
