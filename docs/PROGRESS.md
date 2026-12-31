# CR Desk Build Progress

## Environment
- Host: Windows 11 Home Single Language (10.0.26300, 64-bit)
- WSL2 Distro: Ubuntu 24.04.5 LTS (`systemd` PID 1, `7.6 GiB` RAM, `955G` disk free)
- Linux user: `reshma` (project at `/home/reshma/cr-desk`)
- Python: `3.12.3` (`venv` at `~/cr-desk/venv`)
- SQLite: `3.45.1` (FTS5 enabled)
- Ollama: `0.40.26` (`ollama.service` enabled & active on `127.0.0.1:11434`)
- Model: `llama3.2:3b` (`a80c4f17acd5`, 2.0 GB, smoke-tested: returned `READY`)
- GitHub repo: `https://github.com/reshma-kn1805/EWB-Courses-Python-with-AI-Internship.git` (`main`)

## Completed Steps
- [x] Step 0 checks (Windows + WSL2 Ubuntu 24.04)
- [x] WSL2 + Ubuntu 24.04 + systemd verified
- [x] Ollama + `llama3.2:3b` installed and smoke-tested
- [x] Ubuntu user created and GitHub CLI browser sign-in completed
- [x] Commit 1: Project setup (`.gitignore`, `.env.example`, pinned `requirements.txt`, config, logging, folder layout)

## Next Steps
- [x] Commit 2: Database (SQLAlchemy + SQLite + FTS5)
- [x] Commit 3: CRUD endpoints and filters
- [x] Commit 4: AI endpoint (`/ai/ask` with Ollama)
- [x] Commit 5: Grounded FTS5 search and `/ai/history`
- [x] Commit 6: Health check (`/health`) and error mapping
- [x] Commit 7: Mobile-friendly Web UI at `/`
- [x] Commit 8: `pytest` test suite and GitHub Actions CI
- [x] Commit 9: `systemd` service and install script
- [x] Commit 10: Real deployment proof (`docs/proof.md`) and real screenshots
- [x] Commit 11: `README.md`, `docs/EXPLAIN.md`, and final verification checklist

## Post-Launch Fixes
- [x] Deadline and date-range query bug fix (`Asia/Kolkata` date context, nearest-first unfinished records, past exclusion, fixed-date tests)
- [x] Live `llama3.2:3b` deadline verification appended to `docs/proof.md`, `README.md`, and `docs/EXPLAIN.md` updated
- [x] Live demo Quick Tunnel (`cloudflared 2026.12.2`, `--allowed-mail` enforced, `deploy/demo-link.sh` added, unauthenticated access verified blocked, URL added to `README.md` without storing email addresses)
- [x] Read-only public demo mode (`DEMO_MODE=true` on `127.0.0.1:8001` with fictional `demo_crdesk.db`, `403` writes, `404` history, 300-char limit, single-flight lock + global rate limit, Quick Tunnel verified live with no OTP, `README.md` & `docs/EXPLAIN.md` updated)
- [x] Student Guide submission updates (`/ai/ask` always calls Llama with ungrounded replies labelled `not from your records`, Porter `one`/`on` stopword fix, demo mode unchanged & tunnel stopped, `README.md` updated, all real screenshots added under `screenshots/`)
