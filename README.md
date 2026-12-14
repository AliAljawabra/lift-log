# Lift Log

Ali's personal training app: a single-page, installable web app with no
backend, served by GitHub Pages from this repository's `main` branch at
https://alialjawabra.github.io/lift-log/. The page is marked noindex.

## Privacy model
- **Workout logs live only on Ali's phone** (localStorage). Nothing is uploaded.
- **The programme is never committed in plain text** (this repo is public).
  The phone makes an ECDH P-256 key pair on first setup. Its private key is
  encrypted with Ali's passcode (PBKDF2 + AES-GCM) and stays on the phone.
  The public key is the **link code** (`LIFTLOG1.…`), shown under More → Link code.
- `tools/publish.py publish` encrypts the programme to that public key
  (ECDH + HKDF-SHA256 + AES-GCM) and writes `p/programme.enc`. Only
  the phone can decrypt it. The app fetches the file whenever it opens.

## Updating Ali's programme (what Claude does)
1. Ali sends a programme, or a "Send to coach" report from the app. The report
   ends with the current programme as JSON, plus recent sessions, maxes and check-ins.
2. Write or edit the programme JSON **outside the repo**, e.g. in the session scratchpad.
3. If `link_code.txt` is missing, or Ali has a new phone, ask Ali for the
   link code and run `python3 tools/publish.py setkey LIFTLOG1.…`. The link code
   is a public key, so it is safe to commit.
4. `python3 tools/publish.py check prog.json`, then `publish prog.json`.
5. Commit `p/programme.enc` (and the link code file) and push to `main`.
   GitHub Pages republishes it within about a minute, and the app fetches it
   when it next opens.
Needs `pip install cryptography`.

## Programme JSON format
```json
{
  "id": "block-1",                 // change it for a new block; completion is tracked per id
  "name": "Strength Block 1",
  "start": "2026-12-15",           // optional: dates days onto a calendar (week of this date = week 1)
  "notes": "Shown at the top of the programme",
  "maxes": {"Back Squat": 140},    // tested 1RMs, used for % loads (Ali can override them in the app)
  "weeks": [
    {"week": 1, "label": "Intro", "notes": "", "days": [
      {"day": 1, "dow": 1, "title": "Lower A", "notes": "Warm-up first",   // dow 1=Mon … 7=Sun (optional)
       "exercises": [
        {"name": "Back Squat", "sets": 4, "reps": 5, "load": "75%", "rest": 180, "tempo": "31X1", "cat": "Legs"},
        {"name": "Pause Squat", "sets": 2, "reps": 3, "load": "65%", "of": "Back Squat"},
        {"name": "Bench Press", "sets": [{"reps": 5, "load": "70%"}, {"reps": 3, "load": "80%"}, {"reps": "1+", "load": "90%"}]},
        {"name": "RDL", "group": "B1", "sets": 3, "reps": "8-10", "load": "+2.5"},
        {"name": "Plank", "group": "B2", "sets": 3, "reps": 45, "type": "t"},
        {"name": "Pull-Up", "sets": 3, "reps": "AMRAP", "type": "r", "notes": "Full hang", "video": "https://…"}
       ]}
    ]}
  ]
}
```
- `load`: `"75%"`, `"70-75%"` (from the max of the exercise, or of `of`),
  `"60kg"`/`"60"`, `"2kg+"` / `"2-3kg+"` (a minimum: suggests the low end, or
  last time's weight if that was heavier), `"+2.5"` (last session's top set plus 2.5), `"bw"`, or any
  text such as `"RPE 8"`, which is shown as a note.
- `type`: `wr` weight × reps (default), `r` reps only, `t` seconds, `d` metres.
- `group`: superset label (A1/A2…). The rest timer starts only after the last exercise in the group.
- Per day, `"date": "YYYY-MM-DD"` pins a session to an exact date. Use it for
  schedules that don't repeat on fixed weekdays, such as every other day. A
  dated session that has passed without being done shows as "Missed", and
  "Up next" moves on to the next date.
- Top-level `"rest": 90` sets the default rest (seconds) for every exercise.
- Top-level `"compare": "last"` makes the "previous" column show the most recent
  session. The default is the same day number in the previous week, which suits
  splits such as Upper/Lower. Use `last` when every session is the same.
- Never write what a programme contains (exercises, injuries, rehab, who set it)
  anywhere in this public repo, commit messages included. It belongs only in the encrypted file.
- Ali rates each exercise's difficulty 1–5 in the app. It appears in the coach export.
- `cat`: Legs, Chest, Back, Shoulders, Arms, Core, Olympic, Conditioning or Other.

