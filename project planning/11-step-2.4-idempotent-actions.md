# 11 · Step 2.4 — Add actions with idempotency keys and action_status

**Type:** Task
**Project:** Meridian final project · Class 2: context engineering and tools
**Status:** Done
**Depends on:** 10-step-2.3-alerts-runbooks.md
**Class points:** Safe actions: a repeat must not run twice

**Description**
Expose the first actions (restart instance, etc.). Every action carries an idempotency key; after a timeout the agent checks `action_status` instead of repeating.

**Acceptance Criteria**
- [x] Given an action that times out, when the agent retries, it reuses the same key and the effect happens once (offline on UC-10: repeat → `already_applied`, 1 effect; real mini run: timeout → action_status, 1 effect, PASS)
- [x] `action_status` reports whether an action with a key ran
- [x] The trace shows each action with its key (in the result and in the simulator trace)

**Definition of done**
- [x] Code comments explain the why and name the class each idea comes from
- [x] Changes reviewed with the pr-review skill against this ticket, before committing
- [x] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [x] Committed as "Step 2.4: ..."

**Labels:** class-2, actions
