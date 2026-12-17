# Code guide

This guide explains how the project works, why each folder exists and how to change
the code safely.

**Contents**

1. [The project in one minute](#1-the-project-in-one-minute)
2. [Flow charts](#2-flow-charts)
3. [Folder structure and why](#3-folder-structure-and-why)
4. [Every code file explained](#4-every-code-file-explained)
5. [Database tables](#5-database-tables)
6. [CSV files and evaluation](#6-csv-files-and-evaluation)
7. [Tests](#7-tests)
8. [Start-up and setup files](#8-start-up-and-setup-files)
9. [How to change the code](#9-how-to-change-the-code)
10. [Questions and short answers](#10-questions-and-short-answers)
11. [Word list](#11-word-list)

**Best reading order for the code:** `app/ml/rules.py`, `app/ml/detector.py`,
`app/db/models.py`, `app/db/crud.py`, `app/routes/inspections.py`, `app/main.py`.

## 1. The project in one minute

A supervisor uploads a photo. The program checks the file, saves it, runs a YOLO
model on it, counts the people and decides if someone should look at the photo. The
result goes into a database. Later, people can read, filter, correct, re-analyse or
delete it.

| Part | Job | Tool |
|---|---|---|
| API | Receives requests and sends answers | FastAPI |
| Model | Finds objects in the photo | YOLO11n (Ultralytics) |
| Database | Remembers results | PostgreSQL, or SQLite without Docker |
| Disk | Keeps the image files | `uploads/` folder |
| Web page | Buttons for non-technical users | HTML and JavaScript |

## 2. Flow charts

### 2.1 The whole system

```text
   Person in a browser                 Developer or another program
          |                                        |
          v                                        |
  +------------------+                             |
  |  Web page        |                             |
  |  app/static      |                             |
  +--------+---------+                             |
           |            HTTP requests              |
           +-------------------+-------------------+
                               v
                  +--------------------------+
                  |  app/routes              |   checks with app/schemas
                  |  one function per URL    |<----------------------------
                  +--+--------+-----------+--+
                     |        |           |
          +----------+        |           +-----------+
          v                   v                       v
  +---------------+   +----------------+     +-----------------+
  | app/images.py |   | app/ml         |     | app/db          |
  | check, save,  |   | detector: YOLO |     | tables, queries |
  | draw boxes    |   | rules: status  |     |                 |
  +-------+-------+   +----------------+     +--------+--------+
          v                                           v
     uploads/ folder                        PostgreSQL or SQLite
```

### 2.2 Start of the program (`app/main.py`)

```text
  uvicorn app.main:app
          |
          v
  Read settings from environment variables or .env   (app/config.py)
          |
          v
  Create the two tables if they do not exist         (app/db/models.py)
          |
          v
  Load YOLO ONCE and do one practice run             (app/ml/detector.py)
          |
          v
  Ready: wait for requests
```

### 2.3 Upload: `POST /inspections`

```text
  File arrives, with optional conf, camera_name and notes
          |
          v
  Is conf above 0 and at most 1? ---- no ---> 422
          | yes
          v
  Empty, or over 5 MB? -------------- yes --> 422
          | no
          v
  Do the first bytes say JPEG or PNG? no ---> 415
          | yes
          v
  Can the image be opened? ---------- no ---> 422 (corrupt)
          | yes
          v
  Save the file in uploads/ under a random name
          |
          v
  Run YOLO with conf and NMS IoU, and measure the time
          |
          v
  Count the people and apply the rule
          |
          v
  Save the inspection and its detections together
          |                       \
          v                        if anything fails after saving the file:
  Answer 201 with JSON             delete the file and report the error
```

### 2.4 The business rule (`app/ml/rules.py`)

```text
  The model counts the people in this photo
          |     (this number is different for every photo)
          v
  Read the limit MAX_PEOPLE
          |     (5 by default; the owner can change it in .env)
          v
  More than MAX_PEOPLE people? ------------------ yes --> needs_review
          | no
          v
  At least one person AND a car, truck,
  bus or motorcycle? ---------------------------- yes --> needs_review
          | no
          v
         new
```

With the limit of 5: five people is `new`, six is `needs_review`.

| Number | Fixed or changing? |
|---|---|
| People in a photo | Changes: the model counts them in each photo |
| Limit (`MAX_PEOPLE`) | Stays at 5 until the owner sets another value and restarts |

`reviewed` is never set by this rule. Only a person sets it.

### 2.5 Correct, remove and re-analyse

```text
  PATCH /detections/{id}          DELETE /detections/{id}
  change name or box,             remove the detection
  set source = human                     |
          |                              |
          +--------------+---------------+
                         v
           Count people again, apply the rule
           ("reviewed" stays "reviewed")
                         |
                         v
                       Save


  POST /inspections/{id}/reanalyze  with a new conf
          |
          v
  Run YOLO again on the saved original image
          |
          v
  Keep all "human" detections, drop all old "model" ones
          |
          v
  Skip new boxes that overlap a human box (IoU 0.5 or more),
  otherwise a corrected object would appear twice
          |
          v
  Count people again, apply the rule
  ("reviewed" is replaced, because the result changed)
          |
          v
        Save
```

### 2.6 Evaluation (`eval/evaluate.py`)

```text
  data/ground_truth.csv          data/samples/*.jpg
  (real number of people)                |
          |                              v
          |              Run YOLO at conf 0.25, 0.50 and 0.70
          |                              |
          +--------------+---------------+
                         v
         Compare: model count minus real count
                         |
      +------------------+--------------------+
      v                  v                    v
  results.md        per_image.csv      failure_*.jpg
```

### 2.7 All 11 endpoints

```text
  Request                              What the program does               Answer
  -----------------------------------  ----------------------------------  ------
  POST   /inspections                  check, save file, YOLO, rule, save  201
  GET    /inspections                  apply filters, return one page      200
  GET    /inspections/{id}             find the record and detections      200
  GET    /inspections/{id}/image       send the photo, draw boxes if asked 200
  PUT    /inspections/{id}             change camera name, notes, status   200
  PATCH  /detections/{id}              correct it, source = human, rule    200
  DELETE /detections/{id}              remove it, count again, rule        204
  POST   /inspections/{id}/reanalyze   YOLO again, keep human boxes, rule  200
  DELETE /inspections/{id}             delete record, detections and file  204
  GET    /stats                        count and average in the database   200
  GET    /health                       check the database, name the model  200

  Unknown id: 404.   Wrong value: 422.   Not JPEG or PNG: 415.
```

## 3. Folder structure and why

```text
image-inspection-api/
├── README.md              first page for a reader: run, results, answers
├── requirements.txt       exact versions of all packages
├── .env.example           names of the settings, without secret values
├── docker-compose.yml     starts the API and PostgreSQL together
├── Dockerfile             recipe for the API container
├── .dockerignore          files that do not go into the container
├── .gitignore             files that must never go to GitHub
├── start.sh               one-command start without Docker
│
├── app/                   THE PROGRAM
│   ├── main.py            start: tables, model, routes
│   ├── config.py          all settings
│   ├── images.py          check, save and draw on images
│   ├── routes/            HTTP: one function per endpoint
│   │   ├── inspections.py     /inspections...
│   │   ├── detections.py      /detections...
│   │   ├── system.py          /stats and /health
│   │   ├── page.py            / (the web page)
│   │   └── common.py          helpers shared by the routes
│   ├── schemas/           shape of the data that comes in and goes out
│   │   └── inspection.py
│   ├── db/                everything about the database
│   │   ├── models.py          tables
│   │   ├── session.py         connection
│   │   └── crud.py            queries
│   ├── ml/                everything about detection
│   │   ├── detector.py        YOLO
│   │   └── rules.py           counting, status, overlap
│   └── static/
│       └── index.html     the web page
│
├── eval/                  HOW GOOD IS THE MODEL?
│   ├── evaluate.py
│   └── outputs/           results.md, per_image.csv, 3 failure images
│
├── tests/                 DOES THE CODE WORK?
│   ├── conftest.py            shared setup, fake model
│   ├── test_inspections.py    create, read, list, update, delete, errors
│   ├── test_corrections.py    fix, remove, re-analyse
│   ├── test_rules.py          the business rule
│   └── test_system.py         stats, health, real model, web page
│
├── data/                  INPUT FOR THE EVALUATION
│   ├── README.md              source and licence of each image
│   ├── ground_truth.csv       real number of people per image
│   └── samples/               24 images
│
└── docs/                  CODE_GUIDE.md and USER_GUIDE.md
```

These are created on your computer and are **not** for GitHub (`.gitignore` blocks them):

| Name | What it is |
|---|---|
| `.venv/` | Installed Python packages |
| `yolo11n.pt` | Model weights, downloaded on the first start |
| `inspections.db` | The SQLite database |
| `uploads/` | Uploaded photos |
| `.env` | Your own settings, if you make this file |
| `.pytest_cache/`, `__pycache__/` | Temporary Python files |

### Why split the code like this?

Each folder has **one reason to change**.

| You want to change... | You open only... |
|---|---|
| A URL or a status code | `routes/` |
| Which input is allowed | `schemas/` |
| A table or a query | `db/` |
| The model | `ml/detector.py` |
| When a photo is flagged | `ml/rules.py` |

Three practical benefits:

- **Easy to test.** `rules.py` needs no server, database or model.
- **Easy to replace.** Only `detector.py` knows about YOLO. Only `db/` knows about SQL.
- **Easy to find.** A wrong count leads you to `rules.py`, not to one 600-line file.

`eval/`, `tests/` and `data/` are outside `app/` because the running service does not
need them. The Docker image leaves them out.

The empty `__init__.py` files tell Python that a folder is a package, so that
`from app.db import crud` works.

### Compared with the structure in the assessment

Every required file and folder is there, with the same names. These were added:

| Added | Why |
|---|---|
| `app/config.py` | One place for settings, used by several layers |
| `app/images.py` | File checks are neither HTTP, database nor model work |
| `app/static/`, `routes/page.py` | Web page for non-technical users |
| `Dockerfile`, `.dockerignore` | Needed by `docker-compose.yml` |
| `start.sh` | One-command start without Docker |
| `docs/` | These guides |

## 4. Every code file explained

### `app/config.py`: settings

`Settings` reads environment variables or the `.env` file. If nothing is set, it uses
the default. `Field(0.25, gt=0, le=1)` means: default 0.25, must be above 0 and at
most 1. A bad value stops the program at the start, with a clear message.

| Setting | Default | Controls |
|---|---|---|
| `DATABASE_URL` | SQLite file | Which database to use |
| `MAX_PEOPLE` | 5 | More people than this is flagged |
| `DEFAULT_CONF` | 0.25 | Minimum score when the client sends none |
| `NMS_IOU` | 0.45 | How much two boxes may overlap |
| `MODEL_NAME` | `yolo11n.pt` | Which YOLO weights to load |
| `UPLOAD_DIR` | `uploads` | Where photos are saved |

### `app/main.py`: start

- `lifespan`: code before `yield` runs once at the start (create tables, load the
  model). Code after `yield` runs at the end (close database connections).
- `app.state.detector`: holds the one loaded model, so requests do not load it again.
- `invalid_request`: returns 422 for bad input. FastAPI's own version repeats the
  input in its answer, which crashes for values such as `NaN`.
- `include_router`: connects the route files to the app.

### `app/images.py`: image files

| Function | What it does |
|---|---|
| `validate` | Checks empty, size and type, then opens the image |
| `decode` | Opens the image, turns it upright and converts it to RGB |
| `store` | Saves the file under a random name |
| `draw_boxes` | Draws boxes and returns a JPEG |

- **Why look at the first bytes?** Anyone can rename `virus.exe` to `photo.jpg`. A real
  JPEG always starts with `FF D8 FF`.
- **Why a random name?** Two people can upload `photo.jpg`, and a client must not
  choose a path on our disk.
- **Why `MAX_PIXELS`?** A tiny file can unpack into a huge image and fill the memory.
- **Why `exif_transpose`?** Phones store the rotation separately. Without this, boxes
  could be in the wrong place.

### `app/schemas/inspection.py`: shape of the data

Pydantic checks input before our code runs. Bad input gets 422 automatically.

| Class | Used for |
|---|---|
| `InspectionUpdate` | Body of `PUT`: `camera_name`, `notes`, `status` |
| `DetectionUpdate` | Body of `PATCH`: `class_name` or box corners |
| `ReanalyzeRequest` | Body of re-analysis: `conf` |
| `DetectionOut` | One detection in an answer |
| `InspectionSummary` | One inspection without detections, for the list |
| `InspectionOut` | One inspection with detections |
| `InspectionPage` | The list, with `total`, `limit` and `offset` |
| `Stats`, `Health` | Answers of `/stats` and `/health` |

- `extra="forbid"`: unknown fields are refused, so nobody can send `people_count`.
- `model_fields_set`: the fields the client really sent. Others keep their value.
- `to_utc`: converts all dates to UTC, so filters compare correctly.
- `NO_NUL`: PostgreSQL cannot store the character `\x00`, so it is refused.

### `app/db/`: database

**`session.py`** makes the connection.

- `engine`: the connection to the database.
- `enable_foreign_keys`: SQLite ignores cascading delete until this is switched on.
- `get_db`: gives each request its own session and closes it afterwards.

**`models.py`** defines the two tables as Python classes (see
[section 5](#5-database-tables)). `UTCDateTime` makes SQLite and PostgreSQL return
dates in the same way.

**`crud.py`** holds all queries.

| Function | What it does |
|---|---|
| `save` | Sets `updated_at`, then saves the inspection with its detections |
| `get_inspection`, `get_detection` | Finds one row, or returns `None` |
| `list_inspections` | Adds a `WHERE` for each filter, counts, returns one page |
| `delete_inspection` | Deletes the row; the database deletes its detections |
| `get_stats` | Totals, number per class and average score |

In `list_inspections`, `.any(...)` becomes SQL `EXISTS`. A `JOIN` would list a photo
with three cars three times.

### `app/ml/`: detection

**`detector.py`** is the only file that knows YOLO.

- `Box`: our own simple result, so other files do not depend on Ultralytics.
- `__init__`: loads the weights and does one practice run, because the first run is slow.
- `detect`: runs the model, measures the time and turns the output into `Box` objects.
- `_lock`: only one photo at a time uses the model, because it is not safe to share.

What YOLO gives for each object, and what we make of it:

```text
xyxy = [97.53, 46.48, 1249.8, 554.3]   ->  x1=97.5, y1=46.5, x2=1249.8, y2=554.3
conf = 0.92007                         ->  confidence=0.9201
cls  = 5                               ->  class_name="bus"
```

`x1, y1` is the top-left corner and `x2, y2` the bottom-right corner, in pixels.

**`rules.py`** is plain Python.

| Function | What it does |
|---|---|
| `assess` | Takes class names, returns the number of people and the status |
| `iou` | How much two boxes overlap: 0 is not at all, 1 is the same box |
| `drop_already_corrected` | Removes new boxes on top of human-corrected ones |

### `app/routes/`: endpoints

**`common.py`** has shared helpers.

- `Depends(...)`: FastAPI runs that function first and passes in the result.
- `FoundInspection`, `FoundDetection`: look up the id and answer 404 if it is missing.
  This is why no endpoint repeats that check.
- `apply_rule`: counts people again and sets the status.

| Endpoint | Function | Success | Errors |
|---|---|---|---|
| `POST /inspections` | `create_inspection` | 201 | 415, 422 |
| `GET /inspections` | `list_inspections` | 200 | 422 |
| `GET /inspections/{id}` | `read_inspection` | 200 | 404 |
| `GET /inspections/{id}/image` | `read_image` | 200 | 404 |
| `PUT /inspections/{id}` | `update_inspection` | 200 | 404, 422 |
| `POST /inspections/{id}/reanalyze` | `reanalyze_inspection` | 200 | 404, 422 |
| `DELETE /inspections/{id}` | `delete_inspection` | 204 | 404 |
| `PATCH /detections/{id}` | `correct_detection` | 200 | 404, 422 |
| `DELETE /detections/{id}` | `delete_detection` | 204 | 404 |
| `GET /stats` | `read_stats` | 200 | 422 |
| `GET /health` | `read_health` | 200 | 503 |

The functions use `def`, not `async def`. FastAPI then runs them in separate threads,
so a slow photo does not block other requests.

### `app/static/index.html`: web page

One file with three parts: style (`<style>`), page (`<body>`) and behaviour
(`<script>`). It has no logic of its own for detection; it only calls the API.

| Function | What it does |
|---|---|
| `api` | Sends a request and turns errors into readable messages |
| `run` | Blocks the buttons while something is running |
| `show` | Draws one inspection: message, photo, boxes and table |
| `placeBoxes` | Puts the boxes in the right place at any screen size |
| `refreshList` | Loads the saved photos with the chosen filters |
| `refreshTotals` | Loads the numbers from `/stats` |
| `change` | Sends a change, then loads the photo again |

| Button | API call |
|---|---|
| Check this photo | `POST /inspections` |
| Look again | `POST /inspections/{id}/reanalyze` |
| Choose another name | `PATCH /detections/{id}` |
| Remove | `DELETE /detections/{id}` |
| Save, Mark as checked | `PUT /inspections/{id}` |
| Delete this photo | `DELETE /inspections/{id}` |

## 5. Database tables

One inspection has many detections. Each detection points back with `inspection_id`.

```text
inspections  1 ------------< many  detections
```

**`inspections`**

| Column | Example | Meaning |
|---|---|---|
| `id` | 1 | Number of the record |
| `filename` | `gate.jpg` | Name the client sent |
| `stored_name` | `4394...fd.jpg` | Random name on disk; not shown in the API |
| `camera_name` | `Gate 1` | Optional |
| `status` | `needs_review` | `new`, `needs_review` or `reviewed` |
| `notes` | `Visitors` | Optional |
| `people_count` | 9 | Number of people |
| `conf_threshold` | 0.25 | Minimum score that was used |
| `model_name` | `yolo11n` | Model that was used |
| `inference_ms` | 66.0 | Time the model needed |
| `created_at`, `updated_at` | UTC time | When it was made and last changed |

**`detections`**

| Column | Example | Meaning |
|---|---|---|
| `id` | 12 | Number of the detection |
| `inspection_id` | 1 | The inspection it belongs to |
| `class_name` | `person` | What it is |
| `confidence` | 0.92 | The model's score |
| `x1, y1, x2, y2` | 97.5, 46.5, ... | Box corners in pixels |
| `source` | `model` | `model` or `human` |

`stored_name` is the only column the assessment does not list. It is needed because
two uploads can have the same `filename`.

**Why are the images not in the database?** Files on disk are simpler and keep the
database small and fast.

## 6. CSV files and evaluation

A CSV file is a table in plain text. Each line is a row and commas separate the columns.

| File | Made by | Content |
|---|---|---|
| `data/ground_truth.csv` | A person (now still a draft) | `filename,people_count`: the correct answer |
| `eval/outputs/per_image.csv` | `evaluate.py` | Correct count and model count for each image |
| `stats.csv` (download) | `/stats?format=csv` | Totals from the database |

Never edit `per_image.csv` or `results.md` by hand. Edit `ground_truth.csv`, then run:

```bash
source .venv/bin/activate
unset PYTHONPATH
python -m eval.evaluate
```

Then copy the new numbers into `README.md`, including the precision and recall table.

### The two metrics

Example with three photos:

| Photo | Real | Model | Error | Exact? |
|---|---|---|---|---|
| A | 5 | 5 | 0 | yes |
| B | 9 | 1 | 8 | no |
| C | 3 | 4 | 1 | no |

- **MAE** (mean absolute error) is the average error: (0 + 8 + 1) / 3 = **3.0**.
  Lower is better.
- **Exact match** is how often the count is right: 1 of 3 = **33.3%**. Higher is better.

### Our results

| conf | MAE | Exact match | Missed | Extra |
|---|---|---|---|---|
| 0.25 | 1.71 | 37.5% | 39 | 2 |
| 0.50 | 2.25 | 37.5% | 54 | 0 |
| 0.70 | 2.79 | 33.3% | 67 | 0 |

A higher threshold removes the false alarms, but misses many more people. So 0.25 is
the best of the three here. These numbers depend on the draft ground truth.

### Functions in `evaluate.py`

| Name | What it does |
|---|---|
| `THRESHOLDS` | The three values to compare |
| `FAILURE_CASES` | The three photos to save with boxes |
| `load_ground_truth` | Reads the CSV file |
| `summarise` | Calculates MAE, exact match, missed and extra |
| `main` | Runs the model and writes the three outputs |

## 7. Tests

```bash
source .venv/bin/activate
unset PYTHONPATH
python -m pytest
```

Expected last line: `75 passed` (warnings are fine).

`conftest.py` prepares every test:

- It uses a temporary database and folder, so your own data is safe.
- `FakeDetector` returns fixed boxes, so tests are fast and always the same. One test
  in `test_system.py` runs the real model.
- `client` sends requests without a real server. `upload` posts a small test image.

`@pytest.mark.parametrize` runs one test with many inputs. That is why 28 test
functions give 75 tests.

## 8. Start-up and setup files

| File | Explanation |
|---|---|
| `start.sh` | Creates `.venv` the first time, then starts the server. `unset PYTHONPATH` stops ROS packages from mixing in. |
| `requirements.txt` | `==` fixes each version, so it works the same everywhere. `+cpu` avoids a very large GPU download. |
| `Dockerfile` | Python, packages, weights, then our code. `HEALTHCHECK` calls `/health`. |
| `docker-compose.yml` | Starts PostgreSQL, waits until it is ready, then starts the API. Volumes keep the data after a restart. |
| `.env.example` | Copy it to `.env` to change settings. Never put `.env` on GitHub. |
| `.gitignore` | Keeps weights, databases, uploads and `.env` out of GitHub. |

With Docker, use one command. Stop `start.sh` first, because both use port 8000:

```bash
docker compose up --build
```

Docker uses its own PostgreSQL, so photos from `start.sh` do not appear there.

## 9. How to change the code

After every change: **restart the server**, run the tests, and try it at `/docs`.

### Change a setting (no code)

Create a file named `.env` next to `README.md`:

```text
MAX_PEOPLE=3
DEFAULT_CONF=0.4
```

To try a larger model, use `MODEL_NAME=yolo11s.pt`. It is downloaded on the next start.

### Change the rule: count a bicycle as a vehicle

In `app/ml/rules.py`:

```python
VEHICLES = {"car", "truck", "bus", "motorcycle", "bicycle"}
```

One test now fails, which is correct: `test_rules.py` says a bicycle is not a vehicle.
Change its expected result from `(1, "new")` to `(1, "needs_review")`. Also add
`"bicycle"` to `VEHICLES` in `index.html`, so the page explains the alert correctly.

### Add a filter: `max_people`

1. In `app/routes/inspections.py`, function `list_inspections`, add a parameter after
   `min_people`:

   ```python
   max_people: Annotated[int | None, Query(ge=0, le=crud.MAX_ID)] = None,
   ```

2. In the same function, pass it on, after `min_people=min_people,`:

   ```python
   max_people=max_people,
   ```

3. In `app/db/crud.py`, function `list_inspections`, add `max_people: int | None = None,`
   to the parameters, and this before the `created_after` filter:

   ```python
   if max_people is not None:
       query = query.where(Inspection.people_count <= max_people)
   ```

4. Try `http://localhost:8000/inspections?max_people=2`.

### Add an endpoint: a short summary

In `app/routes/inspections.py`:

```python
@router.get("/{inspection_id}/summary")
def read_summary(inspection: FoundInspection):
    """Return only the main result of one inspection."""
    return {
        "id": inspection.id,
        "status": inspection.status,
        "people_count": inspection.people_count,
        "detections": len(inspection.detections),
    }
```

`FoundInspection` already handles the 404. Try `http://localhost:8000/inspections/1/summary`.

### Add a test for it

In `tests/test_inspections.py`:

```python
def test_summary(client, upload):
    key = upload().json()["id"]
    body = client.get(f"/inspections/{key}/summary").json()
    assert body == {"id": key, "status": "new", "people_count": 2, "detections": 2}
```

### Add a database column

Add it in `models.py`, and in `schemas/inspection.py` if the API should show it.
`create_all` only creates missing tables; it does not change existing ones. For local
testing, stop the server and delete `inspections.db`. **This deletes all saved
results.** A real system would use a migration tool such as Alembic.

## 10. Questions and short answers

**Why FastAPI?** It checks input with Pydantic and creates the `/docs` page by itself.

**Why PostgreSQL?** The data has a clear relation (one inspection, many detections) and
needs filters and totals. It also handles many users at once. SQLite is only for easy
local use and tests.

**Why YOLO11n?** It is the smallest YOLO11 model and runs in about 66 ms on this CPU.
The price is that it misses small and hidden people.

**Where is the model loaded?** Once, in `lifespan` in `main.py`.

**What is the difference between conf and NMS IoU?** Conf is the minimum score of one
box. NMS IoU compares two boxes: if they overlap more than this, only the better one
stays.

**Is there a maximum confidence?** No. The highest scores are the most certain results,
so removing them would make the count wrong.

**Why 415 and 422?** 415 means the wrong file type. 422 means the type is right, but
the content is not usable, for example a corrupt image.

**Why does DELETE return 204?** It worked, and there is nothing to send back.

**PUT or PATCH?** The assessment asks for `PUT` on inspections and `PATCH` on
detections. Our `PUT` changes only the fields that are sent; the README states this.

**What happens if the model fails after the file is saved?** `create_inspection`
deletes the file, so no file is left without a record.

**Can it find forklifts?** No. The model was trained on COCO, which has no forklift
class. A person can correct the name. Fine-tuning would solve it.

**Why are precision and recall only upper limits?** We only know how many people are in
each photo, not where they are. A wrong box and a missed person can cancel out.

**What is the biggest weakness?** It undercounts people who are small or hidden.
Larger input images or a larger model are the first things to try.

## 11. Word list

| Word | Meaning |
|---|---|
| API | A way for programs to talk to each other |
| Endpoint | One URL with one job |
| CRUD | Create, read, update, delete |
| JSON | Text format for data, such as `{"id": 1}` |
| Status code | Number that says how a request went: 200 fine, 404 not found |
| Schema | Description of which data is allowed |
| Session | One conversation with the database |
| Foreign key | Column that points to a row in another table |
| Cascading delete | Deleting the parent also deletes its children |
| Inference | Running the model on a photo |
| Bounding box | Rectangle around an object |
| Confidence | The model's score for one box, from 0 to 1 |
| IoU | Shared area of two boxes divided by their total area |
| NMS | Removing duplicate boxes of the same object |
| Precision | How many of the found people are real |
| Recall | How many of the real people were found |
| Ground truth | The correct answer, made by a person |
| False positive | Something found that is not there |
| COCO | Public image collection with 80 classes, used to train the model |
