# CR Desk — Local AI-Powered CRUD API (FastAPI + Ollama + Systemd)

**CR Desk** is a local AI assistant built for class representatives (CRs) and college event organisers. It stores notices, tasks, and notes in SQLite and answers natural-language questions about them using a local **Llama** model served through **Ollama** — with zero paid or cloud AI APIs.

![CI](https://github.com/reshma-kn1805/EWB-Courses-Python-with-AI-Internship/actions/workflows/ci.yml/badge.svg)

---

## Problem

Class reps and event coordinators juggle dozens of messages, deadlines, venue notes, and exam notices scattered across chat groups. Scrolling back to check *"Which room is the DBMS exam in?"* or *"Which Tech Fest tasks are still pending?"* wastes time and causes missed updates. Sending private class schedules to cloud AI APIs also introduces cost, internet dependency, and privacy concerns.

**CR Desk** solves this by running 100% locally on `127.0.0.1`: store structured records once, filter them anytime, and ask questions grounded strictly in your stored data.

---

## Features

- **CRUD API on `/records`**: `GET`, `GET /{id}`, `POST`, `PUT /{id}`, `DELETE /{id}` with fields `id`, `type` (`notice`, `task`, `note`), `title`, `content`, `due_date`, `status`, `created_at`, `updated_at`.
- **Filtering**: Combine query filters such as `/records?type=task&status=pending`, plus `limit` and `offset`.
- **Local AI Q&A (`POST /ai/ask`)**: Uses your local Ollama Llama model (`llama3.2:3b` by default; configurable via `OLLAMA_MODEL`) and saves every question and answer to SQLite (`ai_history`).
- **Grounded Answers with SQLite FTS5 + Deadline Awareness**: Turns natural-language questions (including punctuation) into safe quoted keywords for `records_fts` (BM25 + Porter stemming). For deadline/date questions (`deadlines`, `due dates`, `upcoming`, `today`, `tomorrow`, `this week`, `next week`), it selects unfinished records (`status` not `done`/`archived`) by `due_date` (nearest first) within the requested date range using `Asia/Kolkata` (Monday–Sunday weeks), excludes past dates from upcoming results, combines them with keyword matches, passes today's IST date to the model, and returns the exact `record_ids` and `sources` used. If nothing qualifies, it keeps the no-match reply instead of guessing.
- **Prompt-Injection Defense**: Separates system instructions from record data using chat roles and JSON inside `<records_data>` tags, instructing the model to treat record content strictly as untrusted data.
- **Q&A History (`GET /ai/history`)**: Lists past questions, answers, grounded status, and cited record IDs (safely handling deleted source records).
- **Health Check (`GET /health`)**: Reports API, SQLite + FTS5 database, Ollama reachability, and configured model availability.
- **Clear HTTP Error Codes**:
  - `404 Not Found` — missing record ID
  - `422 Unprocessable Content` — invalid input or query parameter
  - `503 Service Unavailable` — Ollama unreachable or configured model missing
  - `504 Gateway Timeout` — Ollama response exceeded timeout
- **Mobile-Friendly Web UI at `/`**: Add, edit, delete, filter records, ask questions, inspect cited sources (click a chip to scroll to that record), and browse Q&A history. All user text is rendered strictly via DOM `textContent` with a strict Content Security Policy (CSP).
- **Systemd Service**: Non-root `deploy/crdesk.service` managed by `systemctl`, auto-restarting (`Restart=always`, `RestartSec=3`) and logging to `journalctl`.
- **Automated Tests & CI**: `pytest` suite with Ollama mocked, plus GitHub Actions CI running on every push and pull request.

---

## Live demo

- **URL:** https://ron-arrives-allowance-ref.trycloudflare.com
- **Date posted:** 2026-12-30 (Asia/Kolkata)
- **No email or OTP required:** Judges can open the link directly in a browser.
- **Important notes:**
  - This is a **temporary read-only demo** backed by an isolated database (`demo_crdesk.db`) containing **fictional sample records only** — my private database (`crdesk.db`) and port `8000` are never used or tunneled.
  - All write requests (`POST`, `PUT`, `PATCH`, `DELETE` on `/records`) return **`403 Forbidden`**, `/ai/history` returns **`404 Not Found`** (not shown in the UI or OpenAPI schema), and `POST /ai/ask` enforces a **300-character limit**, **one AI request at a time**, and a **global rate limit** (`10` requests per `60s`, returning `429`).
  - It uses a Cloudflare Quick Tunnel, so the URL changes whenever restarted, and it **works only while my laptop is on** with `deploy/demo-link.sh` and `ollama.service` running.

![CR Desk Read-Only Demo UI](docs/screenshots/demo.png)

### How to run full CRUD locally (private instance on port `8000`)
Follow the [Setup](#setup-ubuntu-2404--wsl2) steps below with `DEMO_MODE=false` (the default) and open `http://127.0.0.1:8000/` (or install `crdesk.service` via `bash deploy/install.sh`). That gives you full `POST`/`PUT`/`DELETE` on `/records`, `GET /ai/history`, and a 2000-character question limit bound strictly to `127.0.0.1:8000`.

To launch your own isolated read-only demo tunnel on port `8001` (stopping the script with `Ctrl+C` stops both the demo server and `cloudflared`):

```bash
bash deploy/demo-link.sh
```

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
    A -->|"Matched records as JSON data"| O["Local Ollama (127.0.0.1:11434)"]
    O --> M["Llama Model (llama3.2:3b)"]
    A --> DB
    H --> DB
    H --> O
    F --> J["systemd journalctl"]
```

---

## Screenshots

Captured directly from the live running CR Desk service (`http://127.0.0.1:8000/`):

### Desktop view
![CR Desk Desktop UI](docs/screenshots/desktop.png)

### Mobile single-column view (520px viewport)
![CR Desk Mobile UI](docs/screenshots/mobile.png)

*(Note: Full live `systemctl`, `kill -9` auto-restart, `journalctl`, and real `llama3.2:3b` API outputs are saved verbatim in [`docs/proof.md`](docs/proof.md).)*

---

## Setup (Ubuntu 24.04 / WSL2)

### 1. Prerequisites
- Ubuntu 24.04 LTS (native Linux or WSL2 with `[boot] systemd=true` in `/etc/wsl.conf`)
- Python 3.12+ with `python3-venv` and `sqlite3` (with FTS5 enabled)
- Git and Ollama installed locally

Verify systemd and FTS5:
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

> **RAM tip:** `OLLAMA_MODEL` defaults to `llama3.2:3b`. If your machine has under 8 GB RAM and `3b` feels slow or runs out of memory, pull `llama3.2:1b` instead and set `OLLAMA_MODEL=llama3.2:1b` in `.env`.

### 3. Clone and set up the Python environment
```bash
git clone https://github.com/reshma-kn1805/EWB-Courses-Python-with-AI-Internship.git ~/cr-desk
cd ~/cr-desk
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r requirements.txt
cp .env.example .env
```

### 4. Run manually (development)
```bash
./venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000/` in your browser (or `http://127.0.0.1:8000/docs` for interactive OpenAPI docs).

### 5. Deploy with systemd (recommended)
Run as your normal **non-root** user (the script prompts for `sudo` only to install and start the unit):
```bash
bash deploy/install.sh
sudo systemctl status crdesk.service
sudo journalctl -u crdesk.service -n 50 --no-pager
```

### 6. Run tests
```bash
./venv/bin/pytest -v
```

---

## `curl` Examples

### Health check
```bash
curl -s http://127.0.0.1:8000/health | jq
```

### Create a notice and a task
```bash
curl -s -X POST http://127.0.0.1:8000/records \
  -H "Content-Type: application/json" \
  -d '{"type":"notice","title":"DBMS Mid-Sem Exam","content":"Exam on 15 January 2027 in Seminar Hall 204 at 10:00 AM. Bring college ID cards.","due_date":"2027-01-15"}' | jq

curl -s -X POST http://127.0.0.1:8000/records \
  -H "Content-Type: application/json" \
  -d '{"type":"task","title":"Submit Tech Fest Stage Budget","content":"Send lighting and mic budget sheet to Prof. Sharma before 4 PM.","due_date":"2027-01-10","status":"pending"}' | jq
```

### List, filter, update, and delete
```bash
curl -s "http://127.0.0.1:8000/records" | jq
curl -s "http://127.0.0.1:8000/records?type=task&status=pending" | jq
curl -s "http://127.0.0.1:8000/records/1" | jq
curl -s -X PUT http://127.0.0.1:8000/records/2 \
  -H "Content-Type: application/json" \
  -d '{"status":"done"}' | jq
curl -i -X DELETE http://127.0.0.1:8000/records/2
```

### Ask the local AI (grounded) and check history
```bash
curl -s -X POST http://127.0.0.1:8000/ai/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"When and where is the DBMS exam held, and what should students bring?"}' | jq

curl -s -X POST http://127.0.0.1:8000/ai/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"Any upcoming deadlines or exams?"}' | jq

curl -s -X POST http://127.0.0.1:8000/ai/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"What is due this week?"}' | jq

curl -s "http://127.0.0.1:8000/ai/history" | jq
```

---

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `POST /ai/ask` returns `503` | `ollama.service` is stopped or unreachable | Run `sudo systemctl start ollama` and check `curl http://127.0.0.1:11434/api/tags` |
| `GET /health` says `model_status: "missing"` | Configured model not pulled yet | Run `ollama pull llama3.2:3b` (or match `OLLAMA_MODEL` in `.env`) |
| `POST /ai/ask` returns `504` | CPU inference took longer than `OLLAMA_TIMEOUT_SECONDS` | Increase `OLLAMA_TIMEOUT_SECONDS` in `.env` or switch to `llama3.2:1b` |
| Browser on Windows gets connection refused on WSL2 | WSL2 instance idled down after closing terminals | Keep an Ubuntu WSL terminal open, or run `wsl -d Ubuntu-24.04` |
| `crdesk.service` fails to start | Bad `.env` or missing `venv` | Check `sudo journalctl -u crdesk.service -n 50 --no-pager` |
| Want to confirm restart behavior | Testing crash recovery | Run `kill -9 $(systemctl show -p MainPID --value crdesk.service)`, wait 4 seconds, and run `systemctl status crdesk.service` |

---

## Security & Configuration Notes

- Binds strictly to `127.0.0.1:8000` (not exposed to external networks).
- Never commits `.env`, `venv/`, `__pycache__/`, or `*.db` files (ignored via `.gitignore`).
- Treats stored record content as untrusted data inside `<records_data>` JSON blocks when calling Llama.
- Renders all user-entered text in the web UI safely with DOM `textContent` (no `innerHTML`).
- Documentation deep dive: see [`docs/EXPLAIN.md`](docs/EXPLAIN.md) for a plain-English walkthrough and 10 viva Q&As.
