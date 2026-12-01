# Security requirements traceability

Candidate requirements derived from Architecture §29 and Security §30.
Implementation status is unassessed until Gate S2; no test pass is inferred.
Map exact source paths, test IDs, commands and SHA during S2.

| ID | Principle / contract | Owning enforcement | Verification / stage |
| --- | --- | --- | --- |
| SEC-ISO-001 | P01–03; 30.1 tenant boundary | Identity, Security, owning services | SV-01; #115 |
| SEC-ISO-002 | P03; 30.1 account privacy and sharing | Security, resource services | SV-01; #115 |
| SEC-AUTH-001 | P02/05; 30.1 live context, complete mediation | Security/API/services | SV-01/03; #115 |
| SEC-DB-001 | P06/12; 30.3 restricted roles, FK, RLS | Foundation/persistence | SV-02; #115 |
| SEC-DB-002 | P05/06; 30.3 context and pool safety | Foundation/persistence | SV-02; #115 |
| SEC-DEL-001 | P04/09; 30.2 scoped non-escalating delegation | Security/Workflow | SV-03; #115/Phase 2 |
| SEC-DEL-002 | P09; 30.2 revocation, fencing, recovery | Workflow/worker | SV-03; #115/Phase 2 |
| SEC-CRY-001 | P08/19; 30.3 key separation and AAD | Vault | SV-04; #115 |
| SEC-CRY-002 | P08/19; 30.3 rotation, restore, historical readers | Vault/operations | SV-04/08; #115 |
| SEC-PQC-001 | P08/11; TADR-038 secure profiles | Ingress/config | SV-05; #114 |
| SEC-PQC-002 | P08/12; TADR-038 signatures and interoperability | Audit/crypto | SV-05; #114 |
| SEC-AGT-001 | P07/14; 30.2 external containment | Runtime/Security | SV-06; Phase 5 |
| SEC-AGT-002 | P04/07/18; 30.2/5 no implicit authority | Security/Workflow | SV-03/09; current paths |
| SEC-DATA-001 | P03/05; 30.1/2 data and tool boundaries | Data/Model/Component | SV-07; owning phases |
| SEC-AUD-001 | P10/17; 30.5 privileged audit | Audit/Security | SV-08/09; current paths |
| SEC-GOV-001 | P15/16; 30.5 no implicit admin access | Security | SV-09; #115 |
| SEC-GOV-002 | P16/17; 30.5 explicit oversight lifecycle | Security | SV-09; supported paths, future governance |
| SEC-GOV-003 | P18/19; 30.5 delegation and custody | Security/Vault | SV-04/09; supported paths |
| SEC-PLG-001 | P05/06/07; 30.6 optional integrations | Component/Security | SV-10; future integration |
| SEC-PLG-002 | P07/09; 30.6 quarantine and recovery | Security/Runtime/Workflow | SV-10; future runtime |
| SEC-OPS-001 | P10–13; 30.4 evidence and residual risk | Operations/all owners | SV-08; current scope/#105 |

Every row requires positive/negative evidence and an explicit conformance
status. Expand rows to individual operations and persisted resources using
the isolation inventory and PQC inventory before S2 acceptance. Deferred
capabilities must be unavailable or fail closed and have an owning milestone.
