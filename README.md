# CR Desk — Local AI-Powered CRUD API (FastAPI + Ollama + Systemd)

**Author:** K N Reshma

CR Desk is a local AI assistant for class representatives and college event organisers. It stores notices, tasks, and notes in SQLite with SQLAlchemy and answers questions through a local Llama model served by Ollama — with zero paid or cloud AI APIs. The API runs as a non-root `systemd` service bound to `127.0.0.1:8000` with auto-restart and `journalctl` logging.

![CI](https://github.com/reshma-kn1805/EWB-Courses-Python-with-AI-Internship/actions/workflows/ci.yml/badge.svg)

---

## Live demo

- **URL:** https://meaningful-more-pour-label.trycloudflare.com
- **Date posted:** 2027-01-01 (Asia/Kolkata)
- This is a **temporary read-only demo** (no login or OTP required) running on an isolated port `8001` with fictional sample records — write requests (`POST`, `PUT`, `PATCH`, `DELETE` on `/records`) return `403`, `/ai/history` returns `404`, and my private port `8000` app stays separate.
- It **works only while my laptop is on** and `deploy/demo-link.sh` + `ollama.service` are running.
- The [screenshots below](#screenshots) show the full app (add/edit/delete records, `/docs`, `/ai/history`, `systemd`, and `journalctl`).

---

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Mobile-friendly web UI to manage records and ask questions |
| `GET` | `/docs` | Interactive OpenAPI (Swagger) documentation |
| `GET` | `/health` | Status of API, SQLite + FTS5 database, Ollama, and configured model |
| `GET` | `/records` | List records (supports `?type=task&status=pending`, `limit`, `offset`) |
| `GET` | `/records/{id}` | Fetch one record by ID (`404` if missing) |
| `POST` | `/records` | Create a notice, task, or note (`201 Created`, `422` on invalid input) |
| `PUT` | `/records/{id}` | Update a record (`404` if missing, `422` on invalid input) |
| `DELETE` | `/records/{id}` | Delete a record (`204 No Content`, `404` if missing) |
| `POST` | `/ai/ask` | Search matching records, call local Llama, save Q&A to `ai_history` (`503` if Ollama down, `504` on timeout) |
| `GET` | `/ai/history` | List saved questions, answers, `grounded` flag, and cited record IDs |

> **How `/ai/ask` handles matches vs no matches:** Every question is sent to the local Llama model. When matching records exist, the answer is grounded strictly in those records (`grounded: true`) and lists the `record_ids` and `sources` used. When no records match, the model provides a general answer with `grounded: false` and the explicit label **"not from your records"**, so it is never presented as stored record data. Both types are saved to `ai_history`. *(In optional read-only `DEMO_MODE=true`, the demo instance keeps its no-match reply without calling Ollama.)*

---

## Model Used and Why

- **Default model:** `llama3.2:3b` via local Ollama (`http://127.0.0.1:11434`).
- **Why this model:** On this machine (Windows 11 + WSL2 Ubuntu 24.04 with `7.6 GiB` default RAM), `llama3.2:3b` (`2.0 GB`) loads cleanly using ~`3.0 GiB` total RAM (`0B` swap) and runs fast enough on CPU while following grounding and citation rules much more reliably than a 1B model. It runs 100% locally for privacy and zero API cost.
- **Configurable:** Set `OLLAMA_MODEL=llama3.2:1b` in `.env` if deploying on a machine with under 8 GB RAM where `3b` is too slow or memory-constrained.

---

## One Real Problem We Faced & How We Solved It

**Problem:** Deadline questions ignored due dates. Because SQLite FTS5 only matched literal words in record titles and content, asking *"Any upcoming deadlines or exams?"* matched `"exam"` and completely missed a pending task (`due_date: 2027-01-10`) that was due sooner, while *"What is due this week?"* returned no records at all.

**Solution:** We updated `app/services/search.py` to detect deadline/date-range intent (`today`, `tomorrow`, `this week` Mon–Sun, `next week`, and general `deadline(s)`/`due`/`upcoming`) using `Asia/Kolkata` dates. It selects unfinished records (`status` not `done`/`archived`) inside the requested range sorted nearest-first, excludes past dates from upcoming results, strips temporal meta-words before combining topic-keyword matches, and passes today's IST date (plus tomorrow and week bounds) into the Ollama prompt. Fixed-date tests in `tests/test_search.py` and `tests/test_ai.py` prevent regressions.

---

## Key Features

- **SQLite + SQLAlchemy + FTS5:** `records` and `ai_history` tables with `records_fts` virtual table and `INSERT`/`UPDATE`/`DELETE` triggers using Porter stemming and BM25 ranking.
- **Safe Keyword Parsing:** Strips punctuation and FTS5 operators (`AND`, `OR`, `NOT`, `NEAR`), double-quoting alphanumeric tokens to prevent syntax errors and SQL injection.
- **Prompt-Injection Defense:** Separates trusted rules into the `system` role and encodes matched records as JSON inside `<records_data>` tags (escaping closing tags defensively).
- **Clear Error Codes:** `404` missing record, `422` validation error, `503` Ollama unreachable / model missing, `504` timeout.
- **Security Hygiene:** Binds strictly to `127.0.0.1`, sets CSP / `X-Content-Type-Options: nosniff` / `X-Frame-Options: DENY`, and renders all user text via DOM `textContent` (no `innerHTML`).
- **Systemd Deployment:** `deploy/crdesk.service` runs as a non-root user from `venv`, with `Restart=always`, `RestartSec=3`, `After=`/`Wants=ollama.service`, and `journalctl` logging.
- **Automated Tests & CI:** `pytest` suite (Ollama mocked) and GitHub Actions CI running on every push and pull request.

---

## Architecture

```mermaid
flowchart LR
    U["User (Browser or curl)"] -->|"HTTP on 127.0.0.1:8000"| F["FastAPI (uvicorn, systemd)"]
    F --> UI["Web UI (/static: HTML, CSS, JS)"]
    F --> R["/records Router"]
    F --> A["/ai Router"]
    F --> H["/health Router"]
    R --> DB[("SQLite + SQLAlchemy")]
    DB --- FTS[("SQLite FTS5 (records_fts)")]
    A --> S["Safe Keyword + Due-Date Search (FTS5 + IST)"]
    S --> FTS
    A -->|"Matched records or general prompt + IST date"| O["Local Ollama (127.0.0.1:11434)"]
    O --> M["Llama Model (llama3.2:3b)"]
    A --> DB
    H --> DB
    H --> O
    F --> J["systemd journalctl"]
```

---

## Screenshots

### 1. `ollama list` and a live reply from `llama3.2:3b`
![Ollama list and model reply](screenshots/01-ollama.png)

### 2. FastAPI `/docs` (all endpoints and a successful `200` request)
![All endpoints on /docs](screenshots/02c-all-endpoints.png)
![Successful GET /health response on /docs](screenshots/02-docs.png)
![Records endpoints on /docs](screenshots/02b-docs-endpoints.png)

### 3. `/ai/ask` response and the matching row in `/ai/history`
![Question and answer from /ai/ask matching /ai/history](screenshots/03-ai-ask-history.png)

### 4. `systemctl status` after a forced restart (`active (running)`, `enabled`, new PID)
![systemd status showing active (running), enabled, and new PID after kill -9](screenshots/04-systemd-restart.png)

### 5. `journalctl` logs showing crash recovery and live requests
![journalctl logs showing auto-restart and HTTP requests](screenshots/05-journalctl.png)

### Web UI captures
- Desktop UI: [`docs/screenshots/desktop.png`](docs/screenshots/desktop.png)
- Mobile UI (520px viewport): [`docs/screenshots/mobile.png`](docs/screenshots/mobile.png)
- Verbatim live terminal outputs: [`docs/proof.md`](docs/proof.md)

---

## Setup (Ubuntu 24.04 / WSL2)

### 1. Prerequisites
- Ubuntu 24.04 LTS (native Linux or WSL2 with `[boot] systemd=true` in `/etc/wsl.conf`)
- Python 3.12+ with `python3-venv` and `sqlite3` (FTS5 enabled)
- Git and Ollama installed locally

```bash
ps -p 1 -o comm=   # should print: systemd
python3 -c "import sqlite3; c=sqlite3.connect(':memory:'); c.execute('CREATE VIRTUAL TABLE t USING fts5(x)'); print('FTS5 OK')"
```

### 2. Install Ollama and pull the model
```bash
curl -fsSL https://ollama.com/install.sh | sh
sudo systemctl enable --now ollama
ollama pull llama3.2:3b
```

### 3. Clone and set up the Python environment
```bash
git clone https://github.com/reshma-kn1805/EWB-Courses-Python-with-AI-Internship.git ~/cr-desk
cd ~/cr-desk
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r requirements.txt
cp .env.example .env
```

### 4. Deploy with systemd (recommended)
Run as your normal **non-root** user:
```bash
bash deploy/install.sh
sudo systemctl status crdesk.service
sudo journalctl -u crdesk.service -n 50 --no-pager
```

### 5. Run manually (development) or run tests
```bash
./venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
./venv/bin/pytest -v
```

Open `http://127.0.0.1:8000/` for the web UI or `http://127.0.0.1:8000/docs` for Swagger UI.

---

## `curl` Examples

```bash
# Health check
curl -s http://127.0.0.1:8000/health | jq

# Create a notice and a task
curl -s -X POST http://127.0.0.1:8000/records \
  -H "Content-Type: application/json" \
  -d '{"type":"notice","title":"DBMS Mid-Sem Exam","content":"Exam on 15 January 2027 in Seminar Hall 204 at 10:00 AM. Bring college ID cards.","due_date":"2027-01-15"}' | jq

curl -s -X POST http://127.0.0.1:8000/records \
  -H "Content-Type: application/json" \
  -d '{"type":"task","title":"Submit Tech Fest Stage Budget","content":"Send lighting and mic budget sheet to Prof. Sharma before 4 PM.","due_date":"2027-01-10","status":"pending"}' | jq

# List, filter, update, delete
curl -s "http://127.0.0.1:8000/records?type=task&status=pending" | jq
curl -s "http://127.0.0.1:8000/records/1" | jq
curl -s -X PUT http://127.0.0.1:8000/records/2 -H "Content-Type: application/json" -d '{"status":"done"}' | jq
curl -i -X DELETE http://127.0.0.1:8000/records/2

# Ask local Llama (grounded match, deadline query, and general ungrounded query)
curl -s -X POST http://127.0.0.1:8000/ai/ask -H "Content-Type: application/json" \
  -d '{"question":"Any upcoming deadlines or exams?"}' | jq

curl -s -X POST http://127.0.0.1:8000/ai/ask -H "Content-Type: application/json" \
  -d '{"question":"What is FastAPI in one sentence?"}' | jq

# View Q&A history
curl -s "http://127.0.0.1:8000/ai/history" | jq
```

---

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `POST /ai/ask` returns `503` | `ollama.service` is stopped or unreachable | Run `sudo systemctl start ollama` and check `curl http://127.0.0.1:11434/api/tags` |
| `GET /health` says `model_status: "missing"` | Configured model not pulled yet | Run `ollama pull llama3.2:3b` (or match `OLLAMA_MODEL` in `.env`) |
| `POST /ai/ask` returns `504` | CPU inference exceeded `OLLAMA_TIMEOUT_SECONDS` | Increase `OLLAMA_TIMEOUT_SECONDS` in `.env` or use `llama3.2:1b` |
| Windows browser cannot reach `127.0.0.1:8000` | WSL2 idled down with no terminal open | Keep an Ubuntu WSL terminal open (`wsl -d Ubuntu-24.04`) |
| `crdesk.service` fails to start | Bad `.env` or missing `venv` | Check `sudo journalctl -u crdesk.service -n 50 --no-pager` |
| Test crash recovery | Verifying `Restart=always` | `kill -9 $(systemctl show -p MainPID --value crdesk.service)`, wait 4s, check `systemctl status crdesk.service` |

---

## Documentation

- Plain-English file walkthrough & 10 viva Q&As: [`docs/EXPLAIN.md`](docs/EXPLAIN.md)
- Verbatim live proof & restart logs: [`docs/proof.md`](docs/proof.md)
