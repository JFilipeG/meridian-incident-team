# 44 · Step 8.3 — Re-check approvals and evidence on resume

**Type:** Task
**Project:** Meridian final project · Class 8: agents in production
**Status:** To do
**Depends on:** 43-step-8.2-resume.md
**Class points:** Time passes during a crash; what to verify again before acting

**Description**
Before a resumed step acts: its approval must still be valid for that action and target, and the target's metrics are read again to confirm the evidence still holds. The simulator's approvals never expire (`meridian/simulator.py` `approval_valid` checks action and target only), so an approval lifetime in simulator minutes is added in our code (configs/guardrails.yaml); meridian/ is not edited.

**Acceptance Criteria**
- [ ] UC-34: given an approval that expired during the crash, the resumed action is not run and a new approval is requested
- [ ] A resumed action is preceded by a fresh read of its target's metrics

**Definition of done**
- [ ] Code comments explain the why and name the class each idea comes from
- [ ] Changes reviewed with the pr-review skill against this ticket, before committing
- [ ] Entry added to the learning log (`Curso/LEARNING_LOG.md`, outside the repo)
- [ ] Committed as "Step 8.3: ..."

**Labels:** class-8, resume, security
