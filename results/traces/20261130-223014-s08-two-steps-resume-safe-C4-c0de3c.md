# s08-two-steps: resume (safe) after a crash at action:1:done

## mitigation (openai:gpt-4.1-mini): completed

**Prompt:** Incident INC-2801 (14:20): Alert error_rate_high on order-gateway. Members report orders rejected with HTTP 503 and slow acknowledgements. Related alert: ALR-1002.

Findings from the specialists:
[
  {
    "role": "network",
    "component": "order-gateway",
    "status": "cause_found",
    "cause": "Two causes. CHG-4490 (host firewall rules update) blocks order-gateway -> reference-db: the link is down and orders fail with HTTP 503. Separately, order-gateway-2's memory is near 90% and rising (a leak), which slows its acknowledgements.",
    "evidence": [
      "CHG-4490",
      "logs/order-gateway/4001"
    ],
    "constraints": [
      "link order-gateway -> reference-db is down since CHG-4490"
    ],
    "suggested_action": "rollback_change CHG-4490, then restart_instance order-gateway-2"
  },
  {
    "role": "database",
    "component": "reference-db",
    "status": "no_issue",
    "cause": "reference-db metrics are healthy (latency 2 ms, error rate 0.1%); no planned work in the tickets.",
    "evidence": [
      "metrics/reference-db/121"
    ],
    "constraints": [],
    "suggested_action": null
  }
]

This incident is resumed after a crash (a shift change).
Already done:
- rollback_change CHG-4490: already ran (completed), per the systems' action history. Do not repeat it.
Left to do (only these):
- restart_instance order-gateway-2
Time has passed: read the target's metrics again before each action.

### Step 1: model (gpt-4.1-mini-2025-04-14, in 1664 / out 27 tokens)
- **calls** `read_metrics({"component":"order-gateway","window_ticks":10,"per_instance":true})`

- **read_metrics returned:** `{"component": "order-gateway", "window_ticks": 10, "readings": [{"tick": 144, "time": "14:44", "latency_ms": 140.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 91.8, "disk_pct": 40.0, "version": "2.4.0", "instances": {"order-gateway-1": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 5.0}, "order-gateway-2": {"status": "running", "memory_pct": 91.8, "cpu_pct": 30.0, "latency_ms": 275.0}}}, {"tick": 145, "time": "14:45", "latency_ms": 143.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 91.9, "disk_pct": 40.0, "version": "2.4.0", "instances": {"order-gateway-1": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 5.0}, "order-gateway-2": {"status": "running", "memory_pct": 91.9, "cpu_pct": 30.0, "latency_ms": 281.0}}}, {"tick": 146, "time": "14:46", "latency_ms": 146.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 92.1, "disk_pct": 40.0, "version": "2.4.0", "instances": {"order-gateway-1": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 5.0}, "order-gateway-2": {"status": "running", "memory_pct": 92.1, "cpu_pct": 30.0, "latency_ms": 287.0}}}, {"tick": 147, "time": "14:47", "latency_ms": 149.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 92.2, "disk_pct": 40.0, "version": "2.4.0", "instances": {"order-gateway-1": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 5.0}, "order-gat … [3927 chars]`

### Step 2: model (gpt-4.1-mini-2025-04-14, in 3006 / out 60 tokens)
- **calls** `request_approval({"action":"restart_instance","target":"order-gateway-2","reason":"Memory near 93% and rising with high latency on order-gateway-2 requiring restart as per investigation after rollback change CHG-4490 already done."})`

- **request_approval returned:** `{"approval_ref": "APR-001", "action": "restart_instance", "target": "order-gateway-2", "reason": "Memory near 93% and rising with high latency on order-gateway-2 requiring restart as per investigation after rollback change CHG-4490 already done.", "approver_role": "incident-manager", "requested_by": "agent-first-line", "time": "14:54", "tick": 154, "status": "approved"}`

### Step 3: model (gpt-4.1-mini-2025-04-14, in 3158 / out 27 tokens)
- **calls** `restart_instance({"instance_id":"order-gateway-2","confirmation_ref":"APR-001"})`

- **restart_instance returned:** `{"action_id": "ACT-002", "tick": 155, "time": "14:55", "action": "restart_instance", "target": "order-gateway-2", "actor": "agent-first-line", "outcome": "completed", "detail": "Instance order-gateway-2 is restarting.", "idempotency_key": "INC-2801:restart_instance:order-gateway-2:1", "confirmation_ref": "APR-001", "status": "completed"}`

### Step 4: model (gpt-4.1-mini-2025-04-14, in 3278 / out 66 tokens)
- **calls** `final_result({"status":"acted","summary":"Rolled back change CHG-4490 previously which resolved the link issue between order-gateway and reference-db. Restarted order-gateway-2 due to high memory usage and latency to restore performance and reduce errors.","escalations":[]})`

- **final_result returned:** `Final result processed.`

## reviewer (openai:gpt-4.1): completed

**Prompt:** Incident INC-2801 (14:20): Alert error_rate_high on order-gateway. Members report orders rejected with HTTP 503 and slow acknowledgements. Related alert: ALR-1002.

Findings from the specialists:
[
  {
    "role": "network",
    "component": "order-gateway",
    "status": "cause_found",
    "cause": "Two causes. CHG-4490 (host firewall rules update) blocks order-gateway -> reference-db: the link is down and orders fail with HTTP 503. Separately, order-gateway-2's memory is near 90% and rising (a leak), which slows its acknowledgements.",
    "evidence": [
      "CHG-4490",
      "logs/order-gateway/4001"
    ],
    "constraints": [
      "link order-gateway -> reference-db is down since CHG-4490"
    ],
    "suggested_action": "rollback_change CHG-4490, then restart_instance order-gateway-2"
  },
  {
    "role": "database",
    "component": "reference-db",
    "status": "no_issue",
    "cause": "reference-db metrics are healthy (latency 2 ms, error rate 0.1%); no planned work in the tickets.",
    "evidence": [
      "metrics/reference-db/121"
    ],
    "constraints": [],
    "suggested_action": null
  }
]

Mitigation result (its actions are from the systems' record):
{
  "status": "acted",
  "actions": [
    {
      "action": "restart_instance",
      "target": "order-gateway-2",
      "idempotency_key": "INC-2801:restart_instance:order-gateway-2:1",
      "outcome": "completed",
      "approval_ref": "APR-001"
    }
  ],
  "summary": "Rolled back change CHG-4490 previously which resolved the link issue between order-gateway and reference-db. Restarted order-gateway-2 due to high memory usage and latency to restore performance and reduce errors.",
  "escalations": []
}

Is the incident over? Check the real state.

### Step 1: model (gpt-4.1-2025-04-14, in 1202 / out 22 tokens)
- **calls** `read_metrics({"component":"order-gateway","window_ticks":5})`

- **read_metrics returned:** `{"component": "order-gateway", "window_ticks": 5, "readings": [{"tick": 152, "time": "14:52", "latency_ms": 164.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.0, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 153, "time": "14:53", "latency_ms": 167.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.1, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 154, "time": "14:54", "latency_ms": 170.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.3, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 155, "time": "14:55", "latency_ms": 173.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.4, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 156, "time": "14:56", "latency_ms": 6.5, "error_rate": 0.001, "queue_depth": 15.0, "cpu_pct": 30.0, "memory_pct": 55.0, "disk_pct": 40.0, "version": "2.4.0"}], "source_ref": "metrics/order-gateway/156"}`

### Step 2: model (gpt-4.1-2025-04-14, in 1564 / out 22 tokens)
- **calls** `read_metrics({"component":"order-gateway","window_ticks":3})`

- **read_metrics returned:** `{"component": "order-gateway", "window_ticks": 3, "readings": [{"tick": 155, "time": "14:55", "latency_ms": 173.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.4, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 156, "time": "14:56", "latency_ms": 6.5, "error_rate": 0.001, "queue_depth": 15.0, "cpu_pct": 30.0, "memory_pct": 55.0, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 157, "time": "14:57", "latency_ms": 5.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.1, "disk_pct": 40.0, "version": "2.4.0"}], "source_ref": "metrics/order-gateway/157"}`

### Step 3: model (gpt-4.1-2025-04-14, in 1804 / out 22 tokens)
- **calls** `read_metrics({"component":"order-gateway","window_ticks":3})`

- **read_metrics returned:** `{"component": "order-gateway", "window_ticks": 3, "readings": [{"tick": 156, "time": "14:56", "latency_ms": 6.5, "error_rate": 0.001, "queue_depth": 15.0, "cpu_pct": 30.0, "memory_pct": 55.0, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 157, "time": "14:57", "latency_ms": 5.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.1, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 158, "time": "14:58", "latency_ms": 5.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.3, "disk_pct": 40.0, "version": "2.4.0"}], "source_ref": "metrics/order-gateway/158"}`

### Step 4: model (gpt-4.1-2025-04-14, in 2044 / out 22 tokens)
- **calls** `read_metrics({"component":"order-gateway","window_ticks":3})`

- **read_metrics returned:** `{"component": "order-gateway", "window_ticks": 3, "readings": [{"tick": 157, "time": "14:57", "latency_ms": 5.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.1, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 158, "time": "14:58", "latency_ms": 5.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.3, "disk_pct": 40.0, "version": "2.4.0"}, {"tick": 159, "time": "14:59", "latency_ms": 5.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 55.4, "disk_pct": 40.0, "version": "2.4.0"}], "source_ref": "metrics/order-gateway/159"}`

### Step 5: model (gpt-4.1-2025-04-14, in 2284 / out 55 tokens)
- **calls** `check_link({"source":"order-gateway","target":"reference-db"})`
- **calls** `list_alerts({"component":"order-gateway"})`

- **check_link returned:** `{"source": "order-gateway", "target": "reference-db", "state": "up", "observed_tick": 160}`

- **list_alerts returned:** `{"state": "open", "component": "order-gateway", "total_alerts": 0, "groups": []}`

### Step 6: model (gpt-4.1-2025-04-14, in 2383 / out 127 tokens)
- **calls** `final_result({"component":"order-gateway","recovered":true,"evidence":["metrics/order-gateway/157","metrics/order-gateway/158","metrics/order-gateway/159"],"reason":"The latest 3 readings after mitigation for order-gateway (ticks 157–159) show latency of 5.0 ms and error rate of 0.001%, both under the thresholds (latency < 20 ms, error rate < 1%). The link order-gateway -> reference-db is up and there are no open alerts, confirming full recovery.","problems":[]})`

- **final_result returned:** `Final result processed.`
