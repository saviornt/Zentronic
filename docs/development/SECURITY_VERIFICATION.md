# Security engineering and verification register

Status: ratification candidate; not implementation evidence. Governing contracts:
[Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md) section 29,
[Security Specification](../specs/05%20-%20Security%20Specification.md) section 30.
Tracking: #114, #115, #62, #63; target deployment #105 remains separate.

## Engineering references

These are engineering references, not claims of certification. Verify current
revisions, errata and provider support before implementation; this amendment
does not independently validate current external publications.

| Reference | Application |
| --- | --- |
| [NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final) and [207A](https://csrc.nist.gov/pubs/sp/800/207/a/final) | Zero trust and workload policy |
| [NIST AI RMF 1.0](https://www.nist.gov/itl/ai-risk-management-framework) | AI risk governance |
| [OWASP ASVS 5.0.0](https://owasp.org/www-project-application-security-verification-standard/) | Application verification |
| [OWASP multi-tenant guidance](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html) | Tenant isolation |
| [OWASP GenAI](https://genai.owasp.org/) and [MITRE ATLAS v2026.10](https://github.com/mitre-atlas/atlas-data/releases/tag/v2026.10) | Agentic threat modeling |
| [PostgreSQL RLS](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) | Database policy and role limitations |
| [RFC 8693](https://www.rfc-editor.org/rfc/rfc8693.html), [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html), [SPIFFE](https://spiffe.io/) | Delegation and workload identity |
| [NIST FIPS 203](https://csrc.nist.gov/pubs/fips/203/final), [204](https://csrc.nist.gov/pubs/fips/204/final), [205](https://csrc.nist.gov/pubs/fips/205/final) | Standardized PQ primitives; not module validation |
| [RFC 9846](https://www.rfc-editor.org/info/rfc9846), [RFC 9954](https://www.rfc-editor.org/info/rfc9954/), [RFC 10024](https://www.rfc-editor.org/info/rfc10024/) | TLS 1.3 (obsoletes RFC 8446), hybrid framework and negotiated groups |

| [OWASP AISVS v1.01](https://github.com/OWASP/AISVS/releases/tag/v1.01) | AI-specific verification supplement; map applicable requirements by version |
| [NIST AI 600-1](https://doi.org/10.6028/NIST.AI.600-1) | Generative AI risk profile |

## Minimum verification matrix

| Gate | Required evidence | Owning stage |
| --- | --- | --- |
| SV-01 ownership | Two tenants, multiple accounts and roles; positive and negative object/list/count/stream/reference tests | #115 |
| SV-02 persistence | Actual restricted logins; missing/forged context, pool reuse, rollback, grants, tenant FK and RLS tests; document arbitrary SQL limits | #115 |
| SV-03 delegation | Revocation, stale grants, confused deputy, scope amplification, replay, concurrent worker fencing and recovery | #115 / Phase 2 |
| SV-04 keys | Cross-tenant/account substitution, unauthorized unwrap, rotation, historical access, isolated restore | #115 |
| SV-05 profiles | Both deployed profiles, authenticated transport, downgrade and bypass denial, independent interoperability, signature migration and recovery, measured overhead | #114 |
| SV-06 containment | Host escape, unauthorized mounts, egress, tool access, budget and quarantine tests against actual managed runtime | Runtime phase |
| SV-07 data and tools | Cache/vector namespace, malicious tool output, lateral invocation, secret brokerage and exfiltration tests | Owning subsystem phases |
| SV-09 governance | Deny generic admin access; verify scoped standing/case/guardian grants, unrelated-account and cross-tenant denial, expiry/revocation, self-grant denial, export and key unwrap controls, audit integrity and agent non-inheritance | #115 for existing paths; later governance capabilities before acceptance |
| SV-08 operations | Privileged access, audit integrity, redaction, backup/restore and documented residual risks | Current scope and #105 |

For each gate record requirement IDs, owning service, tested SHA, deployment
topology, principal/role, commands, positive and negative outcomes, CI links,
residual risks and deferred scope. Passing CI alone is insufficient. No future
subsystem may claim acceptance without its applicable gates.

## Ratification sequence

1. Review and merge foundational contracts after resolving conflicts with
   #121, #156 and #159; preserve their research and evidence.
2. Reconcile the complete #172 candidate against the approved contracts;
   inventory resources, trust boundaries, privileges and cryptographic paths.
3. Resolve open design choices (sharing lifecycle, database principal binding,
   key custody, profile transport matrix and delegated revocation semantics).
4. Publish focused remediation PRs and adversarial tests; validate cumulative
   integration and exact head CI.
5. Obtain maintainer merge authorization, verify merged acceptance and update
   roadmap/issue evidence. Resume Checkpoint B only after applicable security
   gates are satisfied. Future runtime controls remain staged and mandatory.

Governance tests MUST distinguish ordinary sharing from oversight, test positive
and negative access for each supported role and relationship, and verify that
unsupported oversight is denied. Include custody-policy compatibility and
independent review of privileged evidence access. Do not mark future governance
features implemented merely because their semantics are ratified.

| Additional gate | Evidence | Stage |
| --- | --- | --- |
| SV-10 plugins | Forged detector events, scoped telemetry, false positives, outage, quarantine enforcement, revocation, restart and recovery | Future integration/runtime |

See [threat model](SECURITY_THREAT_MODEL.md), [traceability](SECURITY_TRACEABILITY_MATRIX.md) and [plugin research](SECURITY_PLUGIN_RESEARCH.md).

Reference revision audit (2026-12-01): see [reference and equivalence review](SECURITY_RATIFICATION_REVIEW.md). Historical citations remain preserved as evidence.
