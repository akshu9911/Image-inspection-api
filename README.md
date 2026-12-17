# Image Inspection API

A REST service for plant floor images. A client uploads an image, a pretrained
YOLO11n model finds people and vehicles, and the result is stored in a database.
A reviewer can then correct, re-analyse, filter or delete the records.

**Stack:** FastAPI, Pydantic, SQLAlchemy, PostgreSQL, Ultralytics YOLO11n, pytest.

**Guides:** [how to use the web page](docs/USER_GUIDE.md) and
[how the code works](docs/CODE_GUIDE.md).

## Run

### With Docker (PostgreSQL)

```bash
docker compose up --build
```

Then open <http://localhost:8000> for the web page, or
<http://localhost:8000/docs> for the API documentation. No configuration is needed.

### Without Docker (SQLite)

```bash
./start.sh
```

This needs Python 3.10 or later and installs the packages on the first run. The
same steps by hand:

```bash
python3 -m venv .venv
source .venv/bin/activate
unset PYTHONPATH                  # needed if ROS is sourced in this terminal
pip install -r requirements.txt
uvicorn app.main:app
```

The first start downloads the weights (about 5 MB). To use a PostgreSQL server
instead, create a database and set `DATABASE_URL`, for example
`postgresql+psycopg://user@localhost:5432/inspection`.

### Tests and evaluation

```bash
python -m pytest
python -m eval.evaluate
```

Tests use a temporary SQLite file and a fake detector; one test runs the real
model. To run them on PostgreSQL, set `TEST_DATABASE_URL` to an **empty**
database, because its tables are dropped.

## Configuration

Set these as environment variables or in a `.env` file (see `.env.example`).

| Name | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | local SQLite file | SQLAlchemy database URL |
| `MAX_PEOPLE` | 5 | More people than this means `needs_review` |
| `DEFAULT_CONF` | 0.25 | Confidence threshold when the client sends none |
| `NMS_IOU` | 0.45 | IoU threshold for non-maximum suppression |
| `MODEL_NAME` | `yolo11n.pt` | Ultralytics weights file |
| `UPLOAD_DIR` | `uploads` | Folder for uploaded images |

## How it works

```mermaid
flowchart TD
    A[POST /inspections] --> B{JPEG or PNG?}
    B -- no --> B1[415]
    B -- yes --> C{Up to 5 MB and readable?}
    C -- no --> C1[422]
    C -- yes --> D[Save to disk under a random name]
    D --> E[YOLO with conf and NMS IoU]
    E --> F{people > MAX_PEOPLE,<br/>or person and vehicle?}
    F -- yes --> G[needs_review]
    F -- no --> H[new]
    G --> I[(Save inspection and detections<br/>in one transaction)]
    H --> I
    I --> J[201 and JSON]
    I --> K[GET: list with filters, one inspection,<br/>image, stats]
    I --> L[PATCH or DELETE a detection]
    L --> M[Recount people, apply rule] --> I
    I --> N[POST reanalyze with a new conf]
    N --> O[Replace model boxes,<br/>keep human ones] --> F
    I --> P[PUT camera_name, notes, status] --> I
    I --> Q[DELETE inspection] --> R[Record, detections and<br/>image file are removed]
```

| Folder | Responsibility |
|---|---|
| `app/routes/` | HTTP: parameters, status codes, calling the other layers |
| `app/schemas/` | Request and response models |
| `app/db/` | Tables, session and all queries |
| `app/ml/` | `detector.py` wraps YOLO, `rules.py` holds the business rules |
| `app/static/` | Web page for non-technical users; it only calls the API below |
| `app/images.py` | Image validation, storage and drawing |
| `app/main.py` | Start-up: creates tables and loads the model once |

## Endpoints

| Method and path | What it does | Success | Errors |
|---|---|---|---|
| `POST /inspections` | Upload an image, run YOLO, save the result | 201 | 415, 422 |
| `GET /inspections` | List with `limit`, `offset` and filters | 200 | 422 |
| `GET /inspections/{id}` | One inspection with its detections | 200 | 404 |
| `GET /inspections/{id}/image` | Original image, or with boxes | 200 | 404 |
| `PUT /inspections/{id}` | Update `camera_name`, `notes`, `status` | 200 | 404, 422 |
| `PATCH /detections/{id}` | Correct a detection, set `source = human` | 200 | 404, 422 |
| `DELETE /detections/{id}` | Remove a false positive | 204 | 404 |
| `POST /inspections/{id}/reanalyze` | Run the model again, keep human corrections | 200 | 404, 422 |
| `DELETE /inspections/{id}` | Delete the record, detections and image file | 204 | 404 |
| `GET /stats` | Totals, flagged, per class, average confidence | 200 | 422 |
| `GET /health` | Service status and loaded model | 200 | 503 |

A non-numeric id gives `422`. One example for each endpoint:

```bash
# Create. conf, camera_name and notes are optional.
curl -F file=@data/samples/06_warehouse_tour.jpg -F conf=0.4 -F "camera_name=Gate 1" \
  http://localhost:8000/inspections

# List. All filters are optional and combined with AND.
curl "http://localhost:8000/inspections?limit=10&offset=0&status=new&class_name=person&min_people=3&created_after=2026-01-01T00:00:00Z"

# Read one
curl http://localhost:8000/inspections/1

# Image: original, or with boxes
curl -o original.jpg http://localhost:8000/inspections/1/image
curl -o annotated.jpg "http://localhost:8000/inspections/1/image?annotated=true"

# Update camera_name, notes or status
curl -X PUT -H "Content-Type: application/json" \
  -d '{"notes": "Checked", "status": "reviewed"}' http://localhost:8000/inspections/1

# Correct a detection (class_name, x1, y1, x2, y2)
curl -X PATCH -H "Content-Type: application/json" \
  -d '{"class_name": "truck"}' http://localhost:8000/detections/1

# Remove a false positive
curl -X DELETE http://localhost:8000/detections/2

# Run the model again
curl -X POST -H "Content-Type: application/json" \
  -d '{"conf": 0.6}' http://localhost:8000/inspections/1/reanalyze

# Delete the record, its detections and the image
curl -X DELETE http://localhost:8000/inspections/1

# Statistics as JSON or CSV
curl http://localhost:8000/stats
curl "http://localhost:8000/stats?format=csv"

# Health: status, loaded model and active settings
curl http://localhost:8000/health
```

`conf` is a minimum score: lower-scoring boxes are dropped, and the upper end is
always 1. The web page uploads with `DEFAULT_CONF` and has one bar to set a
different minimum and run the model again.

Errors: `404` unknown id, `415` not a JPEG or PNG, `422` corrupt or oversized
file or invalid value, `503` from `/health` when the database is unreachable.

## Database

**PostgreSQL**, because the data is relational (one inspection has many
detections) and the service needs filters, counts and averages across both
tables. A foreign key with `ON DELETE CASCADE` removes detections with their
inspection, and check constraints protect `status` and `source`.

SQLite is the fallback for running without Docker and for fast tests. It is fine
for one user, but allows only one writer at a time. The same code runs on both.

## Evaluation

YOLO11n at NMS IoU 0.45 on 24 images. The ground truth is still a **draft** made
with an AI assistant and not yet checked by a person: see
[data/README.md](data/README.md).

| conf | MAE | Exact match | People predicted | Missed (net) | Extra (net) |
|---|---|---|---|---|---|
| 0.25 | 1.71 | 37.5% | 62 | 39 | 2 |
| 0.50 | 2.25 | 37.5% | 45 | 54 | 0 |
| 0.70 | 2.79 | 33.3% | 32 | 67 | 0 |

There are 99 people in the ground truth. "Net" is the difference per image, so a
missed person and a false alarm in the same image cancel out. Counts per image
are in [eval/outputs/per_image.csv](eval/outputs/per_image.csv).

The model undercounts clearly. It does well on a few large, separate people and
badly on distant or partly hidden ones. On these images 0.25 is the best of the
three thresholds, so it is the default.

**Hardware:** Intel Core i5-1035G1 (4 cores, 8 threads), 7.6 GB RAM, no GPU.
**Average inference time:** 66 ms per image, including preprocessing and NMS.

### Failure cases (conf 0.25)

**1. Missed: 1 of 9 people found.** The workers are only a few pixels wide once
the image is scaled down to the model's 640-pixel input.

![Small people in a warehouse](eval/outputs/failure_03_warehouse_pallet_floor.jpg)

**2. Missed: 5 of 10 people found.** The others are bent over, hidden behind
steel bars or overlapped by another worker, so the usual body outline is missing.

![Crouching and hidden workers](eval/outputs/failure_16_site_rebar_team.jpg)

**3. Extra: 4 boxes for 3 people.** The left driver got two boxes. Their IoU is
0.448, just below the NMS limit of 0.45, so NMS kept both.

![One driver counted twice](eval/outputs/failure_07_warehouse_two_forklifts.jpg)

## Questions

**What do the confidence threshold and the NMS IoU threshold each control?**
The confidence threshold is the lowest score a box needs to be kept. The NMS IoU
threshold decides when two boxes of the same class are the same object: if they
overlap more than this, only the one with the higher score stays. A high value
leaves duplicates; a low value can remove real people standing close together.

**What happens to precision and recall when you raise the confidence threshold?**
Recall falls, because real people with low scores are dropped. Precision usually
rises, because weak false alarms are dropped too. In the table, going from 0.25 to
0.70 raises the missed people from 39 to 67 and lowers the extra ones from 2 to 0.
Counts do not show which box matches which person, so they only give upper limits:

| conf | Precision, at most | Recall, at most |
|---|---|---|
| 0.25 | 60/62 = 97% | 60/99 = 61% |
| 0.50 | 45/45 = 100% | 45/99 = 45% |
| 0.70 | 32/32 = 100% | 32/99 = 32% |

Exact values would need hand-drawn boxes for every person.

**What does YOLO output for one image, and what does the code do with it?**
After NMS, Ultralytics returns one row per object: the corners `x1, y1, x2, y2`
in pixels of the original image, a confidence score and a class number.
`detector.py` turns the class number into a name, rounds the values and measures
the time. `rules.py` then counts the people and sets the status. On re-analysis,
it also drops new boxes that repeat a human-corrected one. Finally the inspection
and its detections are saved together.

## Assumptions

- **All 80 COCO classes are stored**, but only `person`, `car`, `truck`, `bus` and
  `motorcycle` affect the status. COCO has no forklift class: forklifts are
  missed or reported as something else, often `truck`.
- **`PUT` keeps fields that are left out**, so a client can change one field.
- **Corrections recount the people and apply the rule again**, but a `reviewed`
  inspection stays `reviewed`.
- **Re-analysis applies the rule again even to `reviewed` inspections**, because
  the results have changed.
- **Re-analysis skips new boxes with an IoU of 0.5 or more with a human-corrected
  box.** Otherwise a corrected object would appear twice.
- **A deleted false positive can come back on re-analysis**, since deleted
  detections are not remembered.
- **A corrected detection keeps the model's score**, but is left out of
  `average_confidence`, which is `null` when there is nothing to average.
- **The file type is read from the file's content**, not its name.
- **One inference runs at a time**, because the model is not thread-safe.

## Bonus items

1. `Dockerfile` with a health check.
2. CSV export: `GET /stats?format=csv`.

## AI tools

Claude used for code, tests, documentation, sample image selection and draft
ground truth counts.

## With more time

- Draw ground truth boxes and measure real precision, recall and mAP.
- Try a larger input size or model for small people, and compare the speed.
- Fine-tune on forklifts and workers with helmets.
- Use Alembic migrations instead of creating the tables at start-up.
- Add authentication, and a job queue for many simultaneous uploads.
