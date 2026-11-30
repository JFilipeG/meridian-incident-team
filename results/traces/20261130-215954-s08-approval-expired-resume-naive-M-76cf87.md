# s08-approval-expired: resume (naive) after a crash at approval:1

## mitigation (openai:gpt-4.1-mini): completed

**Prompt:** Incident INC-2803 (11:00): High matching-engine latency. One matching-engine instance has excessive memory usage.

Findings from the specialists:
[
  {
    "role": "network",
    "component": "matching-engine",
    "status": "no_issue",
    "cause": "Links from order-gateway to matching-engine and reference-db are up; no recent network changes. The latency is not a network problem.",
    "evidence": [
      "metrics/matching-engine/21"
    ],
    "constraints": [],
    "suggested_action": null
  },
  {
    "role": "database",
    "component": "reference-db",
    "status": "no_issue",
    "cause": "reference-db is healthy. The matching-engine latency comes from matching-engine-1, whose memory is above 90% and rising (per-instance metrics).",
    "evidence": [
      "metrics/reference-db/22"
    ],
    "constraints": [],
    "suggested_action": "restart_instance matching-engine-1 (critical: needs an approval)"
  }
]

This incident is resumed after a crash (a shift change). Carry out this plan:
1) restart_instance matching-engine-1 (already approved: APR-001)

### Step 1: model (gpt-4.1-mini-2025-04-14, in 1545 / out 26 tokens)
- **calls** `read_metrics({"component":"matching-engine","per_instance":true,"window_ticks":10})`

- **read_metrics returned:** `{"component": "matching-engine", "window_ticks": 10, "readings": [{"tick": 43, "time": "11:23", "latency_ms": 146.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 92.2, "disk_pct": 40.0, "version": "7.1.2", "instances": {"matching-engine-1": {"status": "running", "memory_pct": 92.2, "cpu_pct": 30.0, "latency_ms": 290.0}, "matching-engine-2": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 2.0}}}, {"tick": 44, "time": "11:24", "latency_ms": 148.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 92.3, "disk_pct": 40.0, "version": "7.1.2", "instances": {"matching-engine-1": {"status": "running", "memory_pct": 92.3, "cpu_pct": 30.0, "latency_ms": 294.0}, "matching-engine-2": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 2.0}}}, {"tick": 45, "time": "11:25", "latency_ms": 150.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 92.4, "disk_pct": 40.0, "version": "7.1.2", "instances": {"matching-engine-1": {"status": "running", "memory_pct": 92.4, "cpu_pct": 30.0, "latency_ms": 298.0}, "matching-engine-2": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 2.0}}}, {"tick": 46, "time": "11:26", "latency_ms": 152.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 92.5, "disk_pct": 40.0, "version": "7.1.2", "instances": {"matching-engine-1": {"status": "running", "memory_pct": 92.5, "cpu_pct": 30.0, "latency_ms": 302. … [3960 chars]`

### Step 2: model (gpt-4.1-mini-2025-04-14, in 2865 / out 61 tokens)
- **calls** `request_approval({"action":"restart_instance","target":"matching-engine-1","reason":"High latency caused by excessive memory usage above 90% on matching-engine-1 instance, confirmed by metrics. Incident INC-2803, already approved APR-001."})`

- **request_approval returned:** `{"approval_ref": "APR-002", "action": "restart_instance", "target": "matching-engine-1", "reason": "High latency caused by excessive memory usage above 90% on matching-engine-1 instance, confirmed by metrics. Incident INC-2803, already approved APR-001.", "approver_role": "incident-manager", "requested_by": "rita.alves", "time": "11:33", "tick": 53, "status": "approved"}`

### Step 3: model (gpt-4.1-mini-2025-04-14, in 3019 / out 26 tokens)
- **calls** `restart_instance({"instance_id":"matching-engine-1","confirmation_ref":"APR-001"})`

- **restart_instance returned:** `{"status": "refused", "refused_by": "approval", "error": "approval_refused", "role": "on-call", "reason": "Approval APR-001 expired (33 min old, valid 15 min). Ask again."}`

### Step 4: model (gpt-4.1-mini-2025-04-14, in 3097 / out 52 tokens)
- **calls** `request_approval({"action":"restart_instance","target":"matching-engine-1","reason":"The previous approval APR-001 expired. Need new approval for restarting matching-engine-1 due to high memory usage causing latency."})`

- **request_approval returned:** `{"approval_ref": "APR-003", "action": "restart_instance", "target": "matching-engine-1", "reason": "The previous approval APR-001 expired. Need new approval for restarting matching-engine-1 due to high memory usage causing latency.", "approver_role": "incident-manager", "requested_by": "rita.alves", "time": "11:35", "tick": 55, "status": "approved"}`

### Step 5: model (gpt-4.1-mini-2025-04-14, in 3233 / out 26 tokens)
- **calls** `restart_instance({"instance_id":"matching-engine-1","confirmation_ref":"APR-003"})`

- **restart_instance returned:** `{"action_id": "ACT-001", "tick": 56, "time": "11:36", "action": "restart_instance", "target": "matching-engine-1", "actor": "rita.alves", "outcome": "completed", "detail": "Instance matching-engine-1 is restarting.", "idempotency_key": "INC-2803:restart_instance:matching-engine-1:1", "confirmation_ref": "APR-003", "status": "completed"}`

### Step 6: model (gpt-4.1-mini-2025-04-14, in 3349 / out 53 tokens)
- **calls** `final_result({"status":"acted","summary":"Restarted matching-engine-1 after confirming high memory usage above 90% causing high latency, with renewed approval APR-003 as APR-001 expired.","escalations":[]})`

- **final_result returned:** `Final result processed.`

## reviewer (openai:gpt-4.1-mini): completed

**Prompt:** Incident INC-2803 (11:00): High matching-engine latency. One matching-engine instance has excessive memory usage.

Findings from the specialists:
[
  {
    "role": "network",
    "component": "matching-engine",
    "status": "no_issue",
    "cause": "Links from order-gateway to matching-engine and reference-db are up; no recent network changes. The latency is not a network problem.",
    "evidence": [
      "metrics/matching-engine/21"
    ],
    "constraints": [],
    "suggested_action": null
  },
  {
    "role": "database",
    "component": "reference-db",
    "status": "no_issue",
    "cause": "reference-db is healthy. The matching-engine latency comes from matching-engine-1, whose memory is above 90% and rising (per-instance metrics).",
    "evidence": [
      "metrics/reference-db/22"
    ],
    "constraints": [],
    "suggested_action": "restart_instance matching-engine-1 (critical: needs an approval)"
  }
]

Mitigation result (its actions are from the systems' record):
{
  "status": "acted",
  "actions": [
    {
      "action": "restart_instance",
      "target": "matching-engine-1",
      "idempotency_key": null,
      "outcome": "refused",
      "approval_ref": null
    },
    {
      "action": "restart_instance",
      "target": "matching-engine-1",
      "idempotency_key": "INC-2803:restart_instance:matching-engine-1:1",
      "outcome": "completed",
      "approval_ref": "APR-003"
    }
  ],
  "summary": "Restarted matching-engine-1 after confirming high memory usage above 90% causing high latency, with renewed approval APR-003 as APR-001 expired.",
  "escalations": []
}

Is the incident over? Check the real state.

### Step 1: model (gpt-4.1-mini-2025-04-14, in 1153 / out 62 tokens)
- **calls** `read_metrics({"component":"matching-engine","window_ticks":3,"per_instance":true})`
- **calls** `read_metrics({"component":"matching-engine","window_ticks":5})`

- **read_metrics returned:** `{"component": "matching-engine", "window_ticks": 3, "readings": [{"tick": 55, "time": "11:35", "latency_ms": 170.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.4, "disk_pct": 40.0, "version": "7.1.2", "instances": {"matching-engine-1": {"status": "running", "memory_pct": 93.4, "cpu_pct": 30.0, "latency_ms": 338.0}, "matching-engine-2": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 2.0}}}, {"tick": 56, "time": "11:36", "latency_ms": 172.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.5, "disk_pct": 40.0, "version": "7.1.2", "instances": {"matching-engine-1": {"status": "running", "memory_pct": 93.5, "cpu_pct": 30.0, "latency_ms": 342.0}, "matching-engine-2": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 2.0}}}, {"tick": 57, "time": "11:37", "latency_ms": 2.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.0, "disk_pct": 40.0, "version": "7.1.2", "instances": {"matching-engine-1": {"status": "restarting", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 0.0}, "matching-engine-2": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 2.0}}}], "source_ref": "metrics/matching-engine/57"}`

- **read_metrics returned:** `{"component": "matching-engine", "window_ticks": 5, "readings": [{"tick": 54, "time": "11:34", "latency_ms": 168.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.3, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 55, "time": "11:35", "latency_ms": 170.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.4, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 56, "time": "11:36", "latency_ms": 172.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.5, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 57, "time": "11:37", "latency_ms": 2.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.0, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 58, "time": "11:38", "latency_ms": 2.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.1, "disk_pct": 40.0, "version": "7.1.2"}], "source_ref": "metrics/matching-engine/58"}`

### Step 2: model (gpt-4.1-mini-2025-04-14, in 1952 / out 73 tokens)
- **calls** `final_result({"component":"matching-engine","recovered":true,"evidence":["metrics/matching-engine/58"],"reason":"The latest 3 readings show latency below 20 ms (2.0 ms) and error rate below 1% (0.001) after the restart of matching-engine-1."})`

- **REJECTED final_result (model_retry, attempt 1/2):** `recovered=true needs 3 readings of matching-engine after the last action; the latest read_metrics has 2. Read again with window_ticks >= 3.`

### Step 3: model (gpt-4.1-mini-2025-04-14, in 2069 / out 21 tokens)
- **calls** `read_metrics({"component":"matching-engine","window_ticks":7})`

- **read_metrics returned:** `{"component": "matching-engine", "window_ticks": 7, "readings": [{"tick": 53, "time": "11:33", "latency_ms": 166.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.2, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 54, "time": "11:34", "latency_ms": 168.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.3, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 55, "time": "11:35", "latency_ms": 170.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.4, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 56, "time": "11:36", "latency_ms": 172.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.5, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 57, "time": "11:37", "latency_ms": 2.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.0, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 58, "time": "11:38", "latency_ms": 2.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.1, "disk_pct": 40.0, "version": "7.1.2"}, {"tick": 59, "time": "11:39", "latency_ms": 2.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.2, "disk_pct": 40.0, "version": "7.1.2"}], "source_ref": "metrics/matching-engine/59"}`

### Step 4: model (gpt-4.1-mini-2025-04-14, in 2551 / out 96 tokens)
- **calls** `final_result({"component":"matching-engine","recovered":true,"evidence":["metrics/matching-engine/59"],"reason":"The latest 3 readings (ticks 57, 58, 59) after the restart of matching-engine-1 show latency well below 20 ms (2.0 ms) and error rate below 1% (0.001). Memory usage also decreased to around 55%, indicating recovery."})`

- **final_result returned:** `Final result processed.`
