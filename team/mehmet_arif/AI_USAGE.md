# AI usage: Database and Integration

This file records what was asked, what the AI produced and what was checked. Two AI tools were used:

- **Claude Code** (Claude Opus 5.6), in the code editor: planned and wrote the files and ran the tests.
- **Claude chat**, a separate conversation: helped to study the project, prepare the prompts and review the results.

## Step 1: database tables (2026-12-22)

### What I asked

1. Check the environment, then plan the tables, their relations, the rules against wrong or repeated rows, the tests
   and the files. No code before my approval.
2. After approving the plan, I asked for two additions: a format check for `finished_at`, and a test that shows two
   workouts of the same day in history from newest to oldest. Claude chat suggested both and I approved them.

### What the AI produced

Claude chat:

- A review of the project with me, before the work started.
- The prompts for Claude Code and my private project notes for it (`CLAUDE.local.md`, not in the repository).
- A review of the plan and of the code.

Claude Code:

- The table design, `schema.py`, `test_schema.py`, `EXPLAINED.md`, this file and the new rows in `README.md`.

### Why this design

- The database itself refuses wrong rows, so every feature gets the same protection.
- `xp_awards` uses `workout_id` as its primary key. This gives the rule "XP once per workout" without extra code.
- `xp_awards` has no `user_id`. The owner comes from the workout, so the two can never disagree.
- Totals, levels, streaks and rankings are calculated, not stored.
- Starting data is read from `repquest/demo_data.py` instead of being copied.
- Only the owner's folder was changed. Changes needed in shared files are proposals for the team.

### Checks the AI ran

Claude Code:

- Before writing the plan, it tried the main rule types in an SQLite database in memory.
- It ran `pytest` after the tables, after the starting data and after the documents.
- It removed single rules in memory to confirm that the tests notice a missing rule.

Claude chat:

- The tests were also run separately while working in the chat.

### What I checked or changed myself

- I approved the plan before any code was written, and I allowed the file changes one by one.
- I read `EXPLAINED.md`.
- I worked through the rule "one workout gives XP once" with examples in Claude chat.
