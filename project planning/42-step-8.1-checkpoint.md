# 42 · Step 8.1 — Save a checkpoint after each incident step

**Type:** Task
**Project:** Meridian final project · Class 8: agents in production
**Status:** To do
**Depends on:** 41-step-7.9-experiment-runs.md
**Class points:** Shared state: what must be saved; the failure window (intent saved before acting)

**Description**
Persist the incident state to a local file after each agent step: brief, findings, plan (each step with action, target, idempotency key, status, approval reference). Before an action is called, its step is saved as `started` with its key; after the result, as `done`. No external store: the project is not deployed.

**Acceptance Criteria**
- [ ] Killing the process mid-run leaves a checkpoint with the last finished step
- [ ] An action killed between the call and the save is in the checkpoint as `started`, with the key it was sent with

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 8.1: ..."

**Labels:** class-8, resume
