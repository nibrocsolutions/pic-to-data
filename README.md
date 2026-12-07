# Pictures

A phone-friendly reader for any picture that has data on it. Send a receipt, a label, a form, a whiteboard, a screenshot, or a photo of a page. Pictures reads the text on this machine, files every field it can find in SQLite, and reports on those fields. Open it in the phone's browser. There is no app store install.

Built the same way as Daily: one Python container, SQLite on a Docker volume, and a page served by that same container.

Pictures listens on **port 8084**. The other apps already use 8000 (government-tracker), 8081 (math-facts and trip-planner), 8083 (health-tracker), 8085 (wifi-monitor), 8088 (kinney-aviation), and 8092 (dolf-tracker).

## Quick start (Raspberry Pi or any Docker host)

```bash
git clone https://github.com/nibrocsolutions/pic-to-data.git
cd pic-to-data
docker compose up -d --build
```

On the phone, open port 8084 on this machine. Set `PUBLIC_URL` when you point a name at it, so the shortcut instructions show that address.

Add it to the home screen (Safari: Share → Add to Home Screen, Chrome: menu → Add to Home screen) and it opens like an app.

### Useful commands

```bash
docker compose logs -f
git pull && docker compose up -d --build
docker compose down
```

`docker compose down` keeps the `pictures-data` volume. Add `-v` only when you mean to erase the pictures and the database.

## What you can do

- Read any picture. The type is guessed: receipt, invoice, statement, label, form, table, card, note, or a picture with no text
- Keep a group name, such as Bills or Labs, so reports can look at one pile
- Search the library by a word from the picture, a field name, or the group
- Open Reports. Each repeated number, under the name printed on the picture, shows a count, sum, average, low, and high. Totals, amount due, and balances are added on their own
- Rename a picture, change its type, or remove it
- Download every field as CSV or the whole library as JSON
- On an iPhone, share a picture to a Shortcut that POSTs it to `/share`. The first action has to be Continue Shortcut in App. Get Contents of URL has to be POST. The body is the file, or a form field named picture. Add `?collection=Bills` to file that shortcut's pictures in one group

A date or time printed on the picture is kept. If the picture has no date, the time saved in the photo is used. The JPEG copy and the SQLite database both live on the Docker volume.

## Local development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
sudo apt-get install -y tesseract-ocr tesseract-ocr-eng
mkdir -p data
DATA_DIR=./data uvicorn app.main:app --reload --host 0.0.0.0 --port 8084
```

Tests:

```bash
pytest
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Health check and the share address |
| POST | `/api/pictures` | Read a picture and file what it says. Form field `picture`, optional `collection` |
| POST | `/share` | The shortcut sends a picture here. Raw image body or a form field named picture |
| GET | `/api/captures?q=&kind=&collection=` | Library |
| GET | `/api/captures/{id}` | One picture and its fields |
| PATCH | `/api/captures/{id}` | Title, type, or group |
| DELETE | `/api/captures/{id}` | Remove a picture and its fields |
| GET | `/api/captures/{id}/image` | The stored JPEG |
| GET | `/api/reports/overview?kind=&collection=` | Counts and totals |
| GET | `/api/reports/series?kind=&collection=` | Every numeric field, grouped by the name on the picture |
| GET | `/api/export` | Full library as JSON |
| GET | `/api/export.csv` | Every field as CSV |

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATA_DIR` | `./data` locally, `/data` in Docker | SQLite directory and stored JPEGs |
| `PORT` | `8084` | HTTP port inside the container |
| `PUBLIC_URL` | `http://localhost:8084` | Address shown for the shortcut |
| `DATABASE_URL` | `sqlite:///{DATA_DIR}/pictures.db` | Override the database |

## Notes

- Anyone who can open this address can read and change the library, and anyone who can open the export can download it. There is no password. Keep the port on your own network.
- Reading is done on this machine with Tesseract. The picture is not sent to another service. English text is what the container installs. Add another `tesseract-ocr-*` language pack when you need it.
- The image is the multi-arch `python:3.12-slim` image, so it runs on a 64-bit Raspberry Pi and on a normal PC.

## Project layout

```
├── Dockerfile
├── docker-compose.yml
├── app/
│   ├── main.py
│   ├── api/routes.py
│   ├── extract.py
│   ├── photos.py
│   ├── service.py
│   ├── models.py
│   └── static/
└── tests/
```
