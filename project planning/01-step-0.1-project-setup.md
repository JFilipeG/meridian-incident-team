# 01 · Step 0.1 — Set up the uv project, git and env files

**Type:** Task
**Project:** Meridian final project · Class 0: setup
**Status:** Done
**Depends on:** none
**Class points:** Project requirements: deps + lock, keys only in .env, clean clone

**Description**
Create the Python project so every later step runs the same way on any clone.

**Acceptance Criteria**
- [x] `uv sync` on a clean clone creates `.venv/` and installs from `uv.lock`
- [x] `uv run python -m incident_center` reports whether `OPENAI_API_KEY` is set, without printing it
- [x] `git check-ignore .env` confirms `.env` is ignored; `.env.example` lists the needed keys with empty values
- [x] `results/` is not ignored

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 0.1: ..."

**Labels:** setup
