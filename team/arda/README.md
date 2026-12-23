# Fitness Level Test and Personal Workout Plan

**Student:** Arda Tözün
**Folder:** `team/arda/`
**In the app:** **Training → Fitness Level Test**, or **Training → Programs**

A short fitness test that sets the user's fitness level and builds a personal weekly plan.

## Files

| File | Purpose |
|---|---|
| `assignment.py` | Feature name, your name and the assignment texts on the screen. |
| `plan_generator.py` | The questions, the level rules, the plan rules and reading the saved plan. |
| `screen.py` | The screen, `FitnessPlanScreen`: the test, the weekly plan and the assignment. |
| `test_plan_generator.py` | The acceptance test and the tests of the rules. |
| `test_screen.py` | Tests for the screen. They need a desktop window. |
| `README.md` | This file. |

## Expected behavior

- Test questions such as push-up and squat reps, plank time and training days per week.
- A fitness level of beginner, intermediate or advanced. It is separate from the game level that XP gives.
- A weekly plan that uses exercise_id values from the exercise library.

## Level rules

| Answer | 1 point from | 2 points from |
|---|---|---|
| Push-ups without a break | 10 | 25 |
| Squats without a break | 20 | 40 |
| Longest plank | 30 seconds | 90 seconds |

0 or 1 point is beginner, 2 to 4 is intermediate and 5 or 6 is advanced. Training days give no points. The limits are
simple values chosen for this project, not a medical or sports science standard.

## Plan rules

| Level | Exercises per day | Sets | Reps (advice on the screen) |
|---|---|---|---|
| Beginner | 3 | 2 | 12 |
| Intermediate | 4 | 3 | 10 |
| Advanced | 5 | 4 | 8 |

- The plan goes round the muscle groups and continues on the next day where it stopped, so the week is balanced.
- When a group comes up again, its next exercise is used. An exercise is never repeated on the same day.
- Nothing is random: the same answers and the same library always give the same plan.
- The exercises come from the `exercises` table. It now has the three exercises of Workout A, so every day has those
  three. When the exercise library is added to that table, the plans use it without a change here.
- `integration.save_level_and_plan` saves the level and the plan together and replaces the older plan.

## Acceptance example

Entering 20 push-ups, 30 squats, a 60-second plank and 3 training days twice gives the same fitness level and the same plan both times, and every exercise_id in the plan exists in the exercise library.

## How to work

1. Create your branch from the latest `main`:
   `git switch main && git pull && git switch -c feature/arda-<topic>`
2. Run the app on your computer with `python main.py` and open your screen: Training tab → Fitness Level Test.
3. Change files in this folder only. Shared files (`main.py`, `repquest/`, `tests/`, `buildozer.spec`,
   `requirements*.txt`) change only after the team agrees in a pull request.
4. Run `pytest`, push your branch and open a pull request to `main`.
