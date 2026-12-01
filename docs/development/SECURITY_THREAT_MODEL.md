# Security threat model

Status: ratification candidate; not test evidence. Governing: Architecture §29,
Security §30, TADR-038–040. Reassess per release and trust-boundary change.

## Assets and boundaries

Protect account and tenant content, credentials, keys, execution authority,
workflow state, audit evidence and availability. Boundaries: client/API,
identity/authorization, service/database, queue/worker, vault/key provider,
artifact gateway/storage, harness/runtime/host, external tools/providers,
plugin/telemetry and backup/restore. Treat workload content as untrusted.

| Threat | Asset / surface | Prevention | Detection / recovery | Residual risk / verification |
| --- | --- | --- | --- | --- |
| External attacker | Login, ingress | MFA, throttling, TLS, pinned policy | Auth audit, revoke credentials | Endpoint compromise; SV-05/08 |
| Malicious member | Private objects, list/search | Object grants, tenant/account checks | Denial audit, revoke membership | Authorized disclosure; SV-01/09 |
| Malicious tenant | Shared DB/storage | Tenant constraints, RLS, scoped keys | Cross-scope alarms, isolate tenant | Shared principal compromise; SV-02/04 |
| Compromised administrator | Oversight, keys | Scoped grants, separation, step-up | Independent audit, revoke grants | Root/key custody; SV-09 |
| Rogue agent | Tools, secrets, egress | External mediation, bounded delegation | Quarantine, fence, revoke | External effects irreversible; SV-03/06/07 |
| Compromised harness | Host, other workloads | Sandbox, restricted mounts/network | Terminate, replace, preserve evidence | Unmanaged host outside control; SV-06 |
| Compromised worker | Queue, DB, leases | Restricted role, scoped grants, fencing | Stale-effect rejection, reconcile | Arbitrary SQL under shared principal; SV-02/03 |
| Malicious component/plugin | Supply chain, telemetry | Package trust, least privilege, redaction | Revoke, disable, investigate | False alarms, telemetry disclosure; SV-07/10 |
| Infrastructure compromise | DB, backups, keys | Separate custody, restricted roles | Restore, rotate, incident response | Root can bypass local controls; SV-04/08 |
| Quantum-capable adversary | Recorded traffic, signatures | Bounded hybrid profile, agility | Inventory, migrate, verify historical data | Classical authentication and uncovered hops; SV-05 |

Trust assumptions: platform policy and enforcement services, authenticated
identity and approved key custody are trusted within declared boundaries.
Session GUCs do not authenticate arbitrary SQL. No claim of containment for
unmanaged hosts or full PQC protection. Record residual risk owner and
acceptance rationale in conformance evidence; unresolved current-scope
violations block acceptance.
