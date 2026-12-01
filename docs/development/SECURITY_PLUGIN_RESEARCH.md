# Research opportunity: security integrations and autonomous containment

Status: proposed research, no provider selected or implementation claimed.
Owners: Security policy, Component lifecycle, Runtime enforcement, Workflow
fencing. Candidate staging: #66, #76, #78 and #83; mandatory native controls
remain independent of plugins.

Evaluate SIEM/SOAR integrations, deterministic policy detectors, statistical
anomaly detection and runtime telemetry adapters. Compare local-first
operation, privacy, tenant scope, false positives/negatives, latency, cost,
supply-chain trust and adversarial evasion. Do not treat an LLM score as authority.

## Containment experiment

Use synthetic workloads in an isolated lab. Inject unauthorized tool requests,
unexpected egress, excessive resource consumption, credential misuse and
lateral access attempts. Detector emits scoped evidence; native Security
authorizes a response under preapproved policy. Compare alert-only, restricted
execution, deny-all quarantine and termination. Revoke credentials and fence
queued work; verify network, tool, secret and storage denial independently.
Preserve an isolated management channel and evidence. Test detector outage,
forged events, duplicate requests, races, false positives, tenant blast radius,
restart persistence and authorized recovery. Measure detection-to-enforcement
latency, missed detections, false positives and incomplete containment.
Define thresholds before experiments; no invented performance claims.
Unmanaged harnesses can be disconnected from platform services only.
Require explicit release authorization, fresh grants and reconciliation.
