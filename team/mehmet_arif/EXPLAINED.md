# The database in plain words

This guide is for someone who presents the project without writing code. It covers the tables and the flow that connects
the team's features.

## The idea

A database is a set of tables, like sheets in a workbook. Each row is one thing, such as one person or one finished
workout. RepQuest School keeps everything in one SQLite file on the phone, so it works without internet.

Every row has an ID. Other tables use that ID to point to the row instead of copying its details. For example, a
workout stores `demo_deniz`, and the name "Deniz (demo)" is kept only in the profiles table.

## The 11 tables

| Table | One row is | Example |
|---|---|---|
| `profiles` | One person | Deniz (demo) |
| `exercises` | One exercise and its main muscle | Squat, legs |
| `exercise_secondary_muscles` | One extra muscle an exercise trains | Squat also trains core |
| `workout_templates` | One ready-made workout | Workout A |
| `template_exercises` | One exercise in a template | Workout A, first: Bench Press, 3 sets |
| `fitness_levels` | One person's level test result | Deniz is a beginner |
| `plan_exercises` | One exercise in a personal weekly plan | Deniz, training day 2: Squat, 3 sets |
| `workouts` | One finished workout | Ece finished Workout A on 2026-12-22 |
| `workout_sets` | One set that was done | Set 1: Bench Press, 40 kg, 10 reps |
| `xp_awards` | The XP one workout gave | 90 XP on 2026-12-22 |
| `friendships` | One friend request between two people | Deniz asked Ece, accepted |

The rows in the examples show the format. A new database contains only the two demo profiles, the three exercises of
Workout A and the Workout A template. Workouts, XP and friendships start empty.

## A template is not a workout

Workout A is like a recipe. Finishing it is like cooking the meal: the recipe stays the same, and each meal is a new
event. So every finished workout gets its own new `workout_id`, even when the same template is used twice in one day.

## What the database refuses

These rules are part of the tables, so a mistake in any screen cannot save a wrong row.

- **XP twice for one workout.** `xp_awards` allows one row per workout.
- **Records that point to nothing**, such as a workout for a person who does not exist.
- **Impossible values**, such as 30 February, 0 reps, a negative weight or an unknown muscle group.
- **Two requests between the same two people.** If Deniz has asked Ece, Ece cannot also ask Deniz. Nobody can befriend
  themselves.
- **Deleting a person who has saved records.** Their history stays safe.

## What is calculated instead of saved

Total XP, game level, avatar stage, streak and the weekly leaderboard have no table. They can be worked out from the
saved workouts and XP. Saving them as well could leave two numbers that disagree.

## Safe to run again

The setup creates only what is missing. Running it again does not add duplicates and does not change saved data.

## What the tables cannot check alone

- A workout without any sets. The code that finishes a workout must save the workout and its sets together.
- An exercise that lists its main muscle again as an extra muscle. The shared `Exercise` type checks this.
- Who accepts a friend request. The friends feature must check that it is the person who was asked.
- Links between tables, if a file is opened without the shared `db.connect()`. That function turns the checks on.

The setup also does not change the columns of a table that already exists.

## The flow

| Step | What happens | Feature owner | Tables used |
|---|---|---|---|
| 1. Level test | The answers give a fitness level | Arda Tözün | `fitness_levels` |
| 2. Plan | Each training day gets its exercises | Arda Tözün | `plan_exercises` |
| 3. Finish a workout | The workout and its sets are saved together | Judith Ilunga | `workouts`, `workout_sets` |
| 4. History | The person's finished workouts, newest first | Judith Ilunga | `workouts`, `workout_sets` |
| 5. XP | The workout gives XP once | Duru Göktaş | `xp_awards` |
| 6. Friends | Deniz asks, Ece accepts | Kelvin Chukwukelu | `friendships` |
| 7. Leaderboard | XP from Monday to Sunday, only you and your friends | Kelvin Chukwukelu | `xp_awards`, `friendships` |

Mehmet Arif Yörük connects the steps, and saves the level and plan.

Example: Deniz and Ece both finish Workout A on Tuesday 2026-12-22. Each workout has 9 sets and gives 90 XP. Both see
the same leaderboard for the week of Monday 2026-12-21: 90 XP each. Asking for XP again for the same workout gives 0.

**Saved together** means all or nothing. If one set is wrong, the workout is not saved either, so history never shows
half a workout.

## Temporary parts

On 2026-12-22 none of the teammates' features was ready. The flow therefore uses simple stand-ins from
`temporary_features.py`. A stand-in is like a cardboard model: it holds the place so the whole can be tested, and it is
not the finished feature.

- The level test always answers "beginner". It has no rules.
- The plan is Workout A on every training day. It is not personal.
- Workout saving, history, friends and the leaderboard work in their simplest form.
- XP is a fixed 10 per set.

When an owner's function is ready, the flow uses it automatically and the stand-in can be deleted.

These features have no stand-in and are reported as "not ready": game level, avatar, streak, exercise list and
exercise search.

The demo flow always uses a new, separate database file, so it cannot change saved data.

## The screen

Open **Training**, then **Database & Integration**. From top to bottom:

1. **Demo flow.** Tap **Run demo flow**. The result appears directly under the button: each person's workout and XP, and
   the weekly leaderboard. The demo uses its own temporary database, which is deleted at the end.
2. **Database.** Shows that the database is ready, and how many rows each of the 11 tables has. The numbers are read
   again each time the screen opens. They do not change after the demo, because the demo uses a separate file.
3. **Team features.** Every feature with its owner and one of three words: "ready" (the owner's code is used),
   "temporary" (a stand-in is used) or "not ready" (nothing is there yet).
4. **Assignment.** What this part of the project had to deliver.

The tables are created when this screen is opened for the first time. If something fails, the screen shows a short error
message and the app stays open.

## Two times in one workout

- `training_date` is the local day. It decides the streak and appears in history.
- `finished_at` is the exact UTC time. It is used only to put two workouts of the same day in the right order.

## Not confirmed by the team yet

- The fitness level and the weekly plan have their own tables. `day_number` means the first, second or third training
  day, not a weekday.
- XP is planned to count on the workout's `training_date`. The tables do not force this.
