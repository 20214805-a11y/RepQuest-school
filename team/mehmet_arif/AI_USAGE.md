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

## Step 2: integration flow (2026-12-22)

### What I asked

Connect the features from level test to weekly leaderboard, and keep the scope small: use a teammate's function when it
is ready, otherwise the simplest temporary stand-in. Save a workout and its sets together, give XP once, and count weeks
from Monday to Sunday. Do not build avatar, level rules, exercise search or streaks. Plan first, code after my approval.

### What the AI produced

Claude Code:

- `integration.py`, `temporary_features.py`, `test_integration.py`, `test_end_to_end.py` and the updates to
  `EXPLAINED.md`, `README.md` and this file.

Claude chat:

- Prepared the prompt, reviewed the plan and the code, and ran the tests separately.

### Why this design

- Stand-ins are in one file and have the same names and parameters as the owners' functions, so they are easy to replace.
- The flow checks whether a function is ready without calling it, so the check cannot write data.
- Errors of a ready function are shown. The flow does not switch back to the stand-in and hide them.
- The demo flow refuses an existing database file, so demo workouts cannot mix with saved data.

### Checks the AI ran

Claude Code:

- It ran `pytest` after the flow, after the acceptance test and after the documents.
- It broke eight rules in memory, such as "XP once" and "Monday to Sunday". The tests failed each time, as they should.

### What I checked or changed myself

- I approved the plan.
- I limited the scope to my own task.
- I went through the flow, the temporary parts and the "all or nothing" rule with Claude chat.

## Step 3: Database & Integration screen (2026-12-22)

### What I asked

1. Show the database status with row counts, the status of every team feature and a button that runs the demo flow in a
   temporary database. Keep the assignment details. The app must stay open after an error, a double tap must not start
   two demos, and text must fit on a narrow phone with large text. Plan first, code after my approval.
2. While the code was being written, I asked to move the demo flow to the top, with the result directly under the
   button, so that the presenter sees it without scrolling.

### What the AI produced

Claude Code:

- `screen.py`, `test_screen.py`, two small functions in `integration.py` with tests, and the updates to `EXPLAINED.md`,
  `README.md` and this file.

Claude chat:

- Prepared the prompt, and reviewed the plan and the screen code.
- Suggested moving the demo section to the top. I approved it.

### Why this design

- The screen prepares the tables when it opens, so the start of the app is not slowed down.
- The demo runs in a temporary folder inside the app's private storage, and the folder is always deleted.
- The demo is short and does not run in the background, because the flow selects its database file for the whole app.
- Each status is a word. Color only supports it.

### Checks the AI ran

Claude Code:

- It ran all tests after each part.
- A test showed that the button was not fully visible on a small phone with very large text. The description was moved
  under the button to fix this.
- It ran the desktop app with temporary data and looked at pictures of the screen in two sizes.
- It broke four rules of the screen in memory, such as the double-tap lock. The tests failed each time, as they should.
- The screen was not tested on an Android phone.

### What I checked or changed myself

- I approved the plan.
- I opened the app on my computer, ran the demo myself and checked the result on the screen.
