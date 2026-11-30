# s08-two-steps: resume (safe) after a crash at action:1:done

## mitigation (openai:gpt-4o-mini): service_error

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

### Step 1: model (gpt-4o-mini-2024-07-18, in 1664 / out 22 tokens)
- **calls** `read_metrics({"component":"order-gateway","per_instance":true})`

- **read_metrics returned:** `{"component": "order-gateway", "window_ticks": 5, "readings": [{"tick": 149, "time": "14:49", "latency_ms": 155.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 92.5, "disk_pct": 40.0, "version": "2.4.0", "instances": {"order-gateway-1": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 5.0}, "order-gateway-2": {"status": "running", "memory_pct": 92.5, "cpu_pct": 30.0, "latency_ms": 305.0}}}, {"tick": 150, "time": "14:50", "latency_ms": 158.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 92.7, "disk_pct": 40.0, "version": "2.4.0", "instances": {"order-gateway-1": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 5.0}, "order-gateway-2": {"status": "running", "memory_pct": 92.7, "cpu_pct": 30.0, "latency_ms": 311.0}}}, {"tick": 151, "time": "14:51", "latency_ms": 161.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 92.8, "disk_pct": 40.0, "version": "2.4.0", "instances": {"order-gateway-1": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 5.0}, "order-gateway-2": {"status": "running", "memory_pct": 92.8, "cpu_pct": 30.0, "latency_ms": 317.0}}}, {"tick": 152, "time": "14:52", "latency_ms": 164.0, "error_rate": 0.001, "queue_depth": 0.0, "cpu_pct": 30.0, "memory_pct": 93.0, "disk_pct": 40.0, "version": "2.4.0", "instances": {"order-gateway-1": {"status": "running", "memory_pct": 55.0, "cpu_pct": 30.0, "latency_ms": 5.0}, "order-gate … [2016 chars]`

### Step 2: model (gpt-4o-mini-2024-07-18, in 2361 / out 20 tokens)
- **calls** `restart_instance({"instance_id":"order-gateway-2"})`

- **restart_instance returned:** `{"action_id": "ACT-002", "tick": 154, "time": "14:54", "action": "restart_instance", "target": "order-gateway-2", "actor": "agent-first-line", "outcome": "completed", "detail": "Instance order-gateway-2 is restarting.", "idempotency_key": "INC-2801:restart_instance:order-gateway-2:1", "confirmation_ref": null, "status": "completed"}`

## reviewer (openai:gpt-4o-mini): service_error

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
  "status": "escalated",
  "actions": [
    {
      "action": "restart_instance",
      "target": "order-gateway-2",
      "idempotency_key": "INC-2801:restart_instance:order-gateway-2:1",
      "outcome": "completed",
      "approval_ref": null
    }
  ],
  "summary": "The mitigation agent returned no result (service_error).",
  "escalations": [
    "Mitigation's model failed (ModelQuotaExceededError: status_code: 429, model_name: gpt-4o-mini, body: {'message': 'You have no credits remaining. Add credits to continue using the API at https://platform.openai.com/settings/organization/billing/.', 'type': 'insufficient_quota', 'param': None, 'code': 'credit_balance_exhausted'}); the acting role has no fallback model by design: a person must review the findings and act."
  ]
}

Is the incident over? Check the real state.
