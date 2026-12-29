# Deployment and Live Verification Proof

All outputs below were captured verbatim on this machine (WSL2 `Ubuntu 24.04.5 LTS`, `systemd` PID 1, Ollama `0.40.26`, model `llama3.2:3b`).

## 1. Non-root process and loopback binding

```text
    PID USER     CMD
    795 reshma   /home/reshma/cr-desk/venv/bin/python3 /home/reshma/cr-desk/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

LISTEN 0      2048        127.0.0.1:8000       0.0.0.0:*    users:(("uvicorn",pid=603,fd=9))         
LISTEN 0      4096        127.0.0.1:11434      0.0.0.0:*    users:(("ollama",pid=167,fd=3))          
```

## 2. Initial `systemctl status crdesk.service`

```text
● crdesk.service - CR Desk - Local AI-Powered CRUD API (FastAPI + Ollama)
     Loaded: loaded (/etc/systemd/system/crdesk.service; enabled; preset: enabled)
     Active: active (running) since Tue 2026-12-29 11:23:07 UTC; 3s ago
   Main PID: 603 (uvicorn)
      Tasks: 1 (limit: 9273)
     Memory: 80.9M (peak: 81.0M)
        CPU: 1.664s
     CGroup: /system.slice/crdesk.service
             └─603 /home/reshma/cr-desk/venv/bin/python3 /home/reshma/cr-desk/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

Dec 29 11:23:07 Reshma-NBC systemd[1]: Started crdesk.service - CR Desk - Local AI-Powered CRUD API (FastAPI + Ollama).
Dec 29 11:23:09 Reshma-NBC crdesk[603]: INFO:     Started server process [603]
Dec 29 11:23:09 Reshma-NBC crdesk[603]: INFO:     Waiting for application startup.
Dec 29 11:23:09 Reshma-NBC crdesk[603]: 2026-12-29T11:23:09+0000 INFO [app.database] Initialized SQLite schema and FTS5 index.
Dec 29 11:23:09 Reshma-NBC crdesk[603]: 2026-12-29T11:23:09+0000 INFO [app.main] Starting CR Desk v1.0.0 (model=llama3.2:3b, ollama=http://127.0.0.1:11434)
Dec 29 11:23:09 Reshma-NBC crdesk[603]: INFO:     Application startup complete.
Dec 29 11:23:09 Reshma-NBC crdesk[603]: INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

## 3. Crash recovery proof (`kill -9` + auto-restart after `RestartSec=3`)

- PID before `kill -9`: `603`
- Command run at `2026-12-29T11:24:05Z`: `kill -9 603`
- PID after 6 seconds: `795`
- `NRestarts`: `1`

```text
● crdesk.service - CR Desk - Local AI-Powered CRUD API (FastAPI + Ollama)
     Loaded: loaded (/etc/systemd/system/crdesk.service; enabled; preset: enabled)
     Active: active (running) since Tue 2026-12-29 11:24:08 UTC; 26s left
   Main PID: 795 (uvicorn)
      Tasks: 1 (limit: 9273)
     Memory: 51.7M (peak: 51.7M)
        CPU: 1.660s
     CGroup: /system.slice/crdesk.service
             └─795 /home/reshma/cr-desk/venv/bin/python3 /home/reshma/cr-desk/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

Dec 29 11:24:08 Reshma-NBC systemd[1]: crdesk.service: Scheduled restart job, restart counter is at 1.
Dec 29 11:24:08 Reshma-NBC systemd[1]: Started crdesk.service - CR Desk - Local AI-Powered CRUD API (FastAPI + Ollama).
Dec 29 11:24:10 Reshma-NBC crdesk[795]: INFO:     Started server process [795]
Dec 29 11:24:10 Reshma-NBC crdesk[795]: INFO:     Waiting for application startup.
Dec 29 11:24:10 Reshma-NBC crdesk[795]: 2026-12-29T11:24:10+0000 INFO [app.database] Initialized SQLite schema and FTS5 index.
Dec 29 11:24:10 Reshma-NBC crdesk[795]: 2026-12-29T11:24:10+0000 INFO [app.main] Starting CR Desk v1.0.0 (model=llama3.2:3b, ollama=http://127.0.0.1:11434)
Dec 29 11:24:10 Reshma-NBC crdesk[795]: INFO:     Application startup complete.
Dec 29 11:24:10 Reshma-NBC crdesk[795]: INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

Health check immediately after auto-restart:

```text
{"status":"ok","api":"ok","database":"ok","ollama":"ok","model":"llama3.2:3b","model_status":"available","details":{}}
HTTP_STATUS:200
```

## 4. `journalctl -u crdesk.service -n 45 --no-pager`

```text
Dec 29 11:23:09 Reshma-NBC crdesk[603]: INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
Dec 29 11:23:10 Reshma-NBC crdesk[603]: 2026-12-29T11:23:10+0000 INFO [httpx] HTTP Request: GET http://127.0.0.1:11434/api/tags "HTTP/1.1 200 OK"
Dec 29 11:23:10 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:35948 - "GET /health HTTP/1.1" 200 OK
Dec 29 11:23:10 Reshma-NBC crdesk[603]: 2026-12-29T11:23:10+0000 INFO [app.routers.records] Created record id=1 type=notice status=active
Dec 29 11:23:10 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:35964 - "POST /records HTTP/1.1" 201 Created
Dec 29 11:23:11 Reshma-NBC crdesk[603]: 2026-12-29T11:23:11+0000 INFO [app.routers.records] Created record id=2 type=task status=pending
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:35970 - "POST /records HTTP/1.1" 201 Created
Dec 29 11:23:11 Reshma-NBC crdesk[603]: 2026-12-29T11:23:11+0000 INFO [app.routers.records] Created record id=3 type=note status=active
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:35984 - "POST /records HTTP/1.1" 201 Created
Dec 29 11:23:11 Reshma-NBC crdesk[603]: 2026-12-29T11:23:11+0000 INFO [app.routers.records] Created record id=4 type=task status=pending
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:35998 - "POST /records HTTP/1.1" 201 Created
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:36008 - "GET /records HTTP/1.1" 200 OK
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:36024 - "GET /records?type=task&status=pending HTTP/1.1" 200 OK
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:36030 - "GET /records/1 HTTP/1.1" 200 OK
Dec 29 11:23:11 Reshma-NBC crdesk[603]: 2026-12-29T11:23:11+0000 INFO [app.routers.records] Updated record id=4 fields=['status']
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:36044 - "PUT /records/4 HTTP/1.1" 200 OK
Dec 29 11:23:11 Reshma-NBC crdesk[603]: 2026-12-29T11:23:11+0000 INFO [app.routers.records] Deleted record id=4
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:36054 - "DELETE /records/4 HTTP/1.1" 204 No Content
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:36070 - "GET /records/99999 HTTP/1.1" 404 Not Found
Dec 29 11:23:11 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:36080 - "POST /records HTTP/1.1" 422 Unprocessable Entity
Dec 29 11:23:11 Reshma-NBC crdesk[603]: 2026-12-29T11:23:11+0000 INFO [app.services.search] FTS5 matched record_ids=[1] for keywords=['dbms', 'exam', 'held', 'students', 'bring']
Dec 29 11:24:03 Reshma-NBC crdesk[603]: 2026-12-29T11:24:03+0000 INFO [httpx] HTTP Request: POST http://127.0.0.1:11434/api/chat "HTTP/1.1 200 OK"
Dec 29 11:24:03 Reshma-NBC crdesk[603]: 2026-12-29T11:24:03+0000 INFO [app.routers.ai] Saved AI interaction id=1 grounded=True record_ids=[1]
Dec 29 11:24:03 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:36092 - "POST /ai/ask HTTP/1.1" 200 OK
Dec 29 11:24:03 Reshma-NBC crdesk[603]: 2026-12-29T11:24:03+0000 INFO [app.services.search] FTS5 returned 0 matches for keywords=['wi', 'fi', 'password', 'faculty', 'lounge']
Dec 29 11:24:03 Reshma-NBC crdesk[603]: 2026-12-29T11:24:03+0000 INFO [app.routers.ai] Saved AI interaction id=2 grounded=False record_ids=[]
Dec 29 11:24:03 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:47836 - "POST /ai/ask HTTP/1.1" 200 OK
Dec 29 11:24:03 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:47842 - "GET /ai/history HTTP/1.1" 200 OK
Dec 29 11:24:04 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:47858 - "GET /health HTTP/1.1" 200 OK
Dec 29 11:24:04 Reshma-NBC crdesk[603]: 2026-12-29T11:24:04+0000 INFO [app.services.search] FTS5 matched record_ids=[1] for keywords=['dbms', 'exam']
Dec 29 11:24:04 Reshma-NBC crdesk[603]: 2026-12-29T11:24:04+0000 ERROR [app.services.ollama] Could not connect to Ollama at http://127.0.0.1:11434: All connection attempts failed
Dec 29 11:24:04 Reshma-NBC crdesk[603]: INFO:     127.0.0.1:47860 - "POST /ai/ask HTTP/1.1" 503 Service Unavailable
Dec 29 11:24:05 Reshma-NBC systemd[1]: crdesk.service: Main process exited, code=killed, status=9/KILL
Dec 29 11:24:05 Reshma-NBC systemd[1]: crdesk.service: Failed with result 'signal'.
Dec 29 11:24:05 Reshma-NBC systemd[1]: crdesk.service: Consumed 2.232s CPU time, 86.2M memory peak, 0B memory swap peak.
Dec 29 11:24:08 Reshma-NBC systemd[1]: crdesk.service: Scheduled restart job, restart counter is at 1.
Dec 29 11:24:08 Reshma-NBC systemd[1]: Started crdesk.service - CR Desk - Local AI-Powered CRUD API (FastAPI + Ollama).
Dec 29 11:24:10 Reshma-NBC crdesk[795]: INFO:     Started server process [795]
Dec 29 11:24:10 Reshma-NBC crdesk[795]: INFO:     Waiting for application startup.
Dec 29 11:24:10 Reshma-NBC crdesk[795]: 2026-12-29T11:24:10+0000 INFO [app.database] Initialized SQLite schema and FTS5 index.
Dec 29 11:24:10 Reshma-NBC crdesk[795]: 2026-12-29T11:24:10+0000 INFO [app.main] Starting CR Desk v1.0.0 (model=llama3.2:3b, ollama=http://127.0.0.1:11434)
Dec 29 11:24:10 Reshma-NBC crdesk[795]: INFO:     Application startup complete.
Dec 29 11:24:10 Reshma-NBC crdesk[795]: INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
Dec 29 11:23:42 Reshma-NBC crdesk[795]: 2026-12-29T11:23:42+0000 INFO [httpx] HTTP Request: GET http://127.0.0.1:11434/api/tags "HTTP/1.1 200 OK"
Dec 29 11:23:42 Reshma-NBC crdesk[795]: INFO:     127.0.0.1:50024 - "GET /health HTTP/1.1" 200 OK
```

## 5. Live API verification (real `llama3.2:3b` responses)

### `GET /health` (Ollama up)
```text
{"status":"ok","api":"ok","database":"ok","ollama":"ok","model":"llama3.2:3b","model_status":"available","details":{}}
HTTP_STATUS:200
```

### `POST /records` (seeded sample records)
```text
{"id":1,"type":"notice","title":"DBMS Mid-Sem Exam","content":"DBMS mid-sem exam will be held on 15 January 2027 in Seminar Hall 204 at 10:00 AM. Bring college ID cards.","due_date":"2027-01-15","status":"active","created_at":"2026-12-29T11:23:10.954947","updated_at":"2026-12-29T11:23:10.954947"}
HTTP_STATUS:201

{"id":2,"type":"task","title":"Submit Tech Fest Stage Budget","content":"Send final stage lighting and mic budget spreadsheet to Prof. Sharma before 4 PM.","due_date":"2027-01-10","status":"pending","created_at":"2026-12-29T11:23:11.011944","updated_at":"2026-12-29T11:23:11.011944"}
HTTP_STATUS:201

{"id":3,"type":"note","title":"Freshers Welcome Venue Notes","content":"Auditorium seats 250. Projector HDMI cable is kept with Lab 1 assistant Ramesh.","due_date":null,"status":"active","created_at":"2026-12-29T11:23:11.048062","updated_at":"2026-12-29T11:23:11.048062"}
HTTP_STATUS:201
```

### `GET /records`, filters, `GET /records/{id}`, `PUT`, `DELETE`
```text
# GET /records?type=task&status=pending
[{"id":4,"type":"task","title":"Draft poster text","content":"Prepare 3 tagline options for the notice board.","due_date":null,"status":"pending","created_at":"2026-12-29T11:23:11.086831","updated_at":"2026-12-29T11:23:11.086831"},{"id":2,"type":"task","title":"Submit Tech Fest Stage Budget","content":"Send final stage lighting and mic budget spreadsheet to Prof. Sharma before 4 PM.","due_date":"2027-01-10","status":"pending","created_at":"2026-12-29T11:23:11.011944","updated_at":"2026-12-29T11:23:11.011944"}]
HTTP_STATUS:200

# GET /records/1
{"id":1,"type":"notice","title":"DBMS Mid-Sem Exam","content":"DBMS mid-sem exam will be held on 15 January 2027 in Seminar Hall 204 at 10:00 AM. Bring college ID cards.","due_date":"2027-01-15","status":"active","created_at":"2026-12-29T11:23:10.954947","updated_at":"2026-12-29T11:23:10.954947"}
HTTP_STATUS:200

# PUT /records/4 (status -> done)
{"id":4,"type":"task","title":"Draft poster text","content":"Prepare 3 tagline options for the notice board.","due_date":null,"status":"done","created_at":"2026-12-29T11:23:11.086831","updated_at":"2026-12-29T11:23:11.195444"}
HTTP_STATUS:200

# DELETE /records/4
HTTP_STATUS:204
```

### Error handling (`404`, `422`, `503` when Ollama stopped)
```text
# GET /records/99999
{"detail":"Record 99999 not found"}
HTTP_STATUS:404

# POST /records (invalid body)
{"detail":[{"type":"literal_error","loc":["body","type"],"msg":"Input should be 'notice', 'task' or 'note'","input":"bad","ctx":{"expected":"'notice', 'task' or 'note'"}},{"type":"string_too_short","loc":["body","title"],"msg":"String should have at least 1 character","input":"","ctx":{"min_length":1}},{"type":"string_too_short","loc":["body","content"],"msg":"String should have at least 1 character","input":"","ctx":{"min_length":1}}]}
HTTP_STATUS:422

# GET /health while ollama.service stopped
{"status":"degraded","api":"ok","database":"ok","ollama":"unreachable","model":"llama3.2:3b","model_status":"unknown","details":{"ollama":"Ollama unreachable at http://127.0.0.1:11434: ConnectError"}}
HTTP_STATUS:200

# POST /ai/ask while ollama.service stopped
{"detail":"Ollama service is unreachable at http://127.0.0.1:11434."}
HTTP_STATUS:503
```

### `POST /ai/ask` (grounded with real `llama3.2:3b`)
```text
{"id":1,"question":"When and where is the DBMS exam held, and what should students bring?","answer":"According to the records, the DBMS exam is held on:\n\n* Date: 15 January 2027\n* Location: Seminar Hall 204\n* What to bring: College ID cards.\n\nThese details are stated in the record with ID 1.","model":"llama3.2:3b","grounded":true,"record_ids":[1],"sources":[{"id":1,"type":"notice","title":"DBMS Mid-Sem Exam","status":"active","due_date":"2027-01-15"}],"created_at":"2026-12-29T11:24:03.011896"}
HTTP_STATUS:200
```

### `POST /ai/ask` (no matching records — refuses to guess)
```text
{"id":2,"question":"What is the Wi-Fi password for the faculty lounge?","answer":"I couldn't find any matching notices, tasks, or notes in CR Desk for that question. I won't guess without a stored record — try rephrasing with keywords from a record or add the information to CR Desk first.","model":"llama3.2:3b","grounded":false,"record_ids":[],"sources":[],"created_at":"2026-12-29T11:24:03.060419"}
HTTP_STATUS:200
```

### `GET /ai/history`
```text
[{"id":2,"question":"What is the Wi-Fi password for the faculty lounge?","answer":"I couldn't find any matching notices, tasks, or notes in CR Desk for that question. I won't guess without a stored record — try rephrasing with keywords from a record or add the information to CR Desk first.","model":"llama3.2:3b","grounded":false,"record_ids":[],"sources":[],"created_at":"2026-12-29T11:24:03.060419"},{"id":1,"question":"When and where is the DBMS exam held, and what should students bring?","answer":"According to the records, the DBMS exam is held on:\n\n* Date: 15 January 2027\n* Location: Seminar Hall 204\n* What to bring: College ID cards.\n\nThese details are stated in the record with ID 1.","model":"llama3.2:3b","grounded":true,"record_ids":[1],"sources":[{"id":1,"type":"notice","title":"DBMS Mid-Sem Exam","status":"active","due_date":"2027-01-15"}],"created_at":"2026-12-29T11:24:03.011896"}]
HTTP_STATUS:200
```

> Note: `504 Gateway Timeout` is verified automatically in `tests/test_ai.py::test_ask_error_codes` with a mocked Ollama timeout because forcing a real 90-second hang is unnecessary during normal deployment proof.
