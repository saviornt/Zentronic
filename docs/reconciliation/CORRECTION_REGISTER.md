# Zentronic Specification Correction Register

**Status:** Pull request #2 open — awaiting review  
**Baseline:** `main`  
**Working branch:** `docs/specification-reconciliation-final`

This register tracks confirmed issues and the planned corrections. Finding IDs are stable within this reconciliation. New findings discovered during subsequent audit loops will be appended rather than silently replacing earlier entries.

## Confirmed findings

| ID | Severity | Finding | Affected documents | Planned correction |
|---|---|---|---|---|
| ZR-001 | Critical | TADR summary table and detailed decision headings use inconsistent identifiers and coverage. The detailed register runs through TADR-037; the summary table does not map reliably to the detailed decision set. | 07 | Treat detailed headings as the canonical IDs; rebuild the summary and repair every internal reference, dependency list, and prototype mapping. |
| ZR-002 | High | Overall architecture layers in 00 and canonical planes in 06 are not explicitly mapped. | 00, 06 | Define their relationship and classify management/marketplace, control, execution, data, security, observability, shared services, and infrastructure without flattening distinct concepts. |
| ZR-003 | High | API route examples and route families differ across the domain specifications and the backend API document; some model, workflow, data, identity, and administrative routes are omitted from the canonical catalog. | 00, 02, 03, 04, 05, 06, 09, 10 | Make 10 the canonical API contract; inventory route families from each owning specification; record canonical route, owner, exposure, consumer, authorization boundary, and sync/async behavior. Retain internal interfaces separately from HTTP routes. |
| ZR-004 | High | Universal component lifecycle, installation lifecycle, and harness runtime lifecycle are not consistently separated. | 00, 01, 06, 09 | Define separate lifecycle dimensions and authoritative state owners; align examples and references without forcing non-executable components into runtime states. |
| ZR-005 | High | Harness Management ownership and Harness Runtime ownership are not consistently reflected in API naming and responsibilities. | 00, 06, 09, 10 | Distinguish harness definition/instance management from runtime-instance provisioning and supervision; align API sections and ownership tables. |
| ZR-006 | Medium | Security audit authority and observability integration need consistent wording and API boundaries. | 05, 06, 08, 09, 10 | Preserve Security/Audit as authoritative for security audit records; define Observability as operational telemetry and approved audit-event consumption. |
| ZR-007 | Medium | Technology choices in the TADR register are newer than some open-decision language and implementation descriptions. | 02, 03, 05, 06, 07, 08, 09, 10 | Cross-reference accepted TADRs; retain detailed implementation choices as open where genuinely unresolved; distinguish accepted, accepted-with-validation, deferred, and open. |
| ZR-008 | Medium | Initial implementation acceptance criteria sometimes require deferred capabilities (for example, distributed caching or S3 adapter) earlier than the TADR rollout. | 02, 06, 07, 08, 09 | Stage acceptance criteria by initial, production-readiness, and distributed milestones; do not remove future requirements. |
| ZR-009 | Medium | Documents 08 and 09 contain outdated references to “Platform API Specification”; the current title is “Platform Backend API Specification.” | 08, 09 | Update document references and cross-links. |
| ZR-010 | Medium | Several referenced specifications are not among the current 11 documents. | 00, 02, 03, 04, 05, 06, 08, 09, 10 | Label these as planned/future specifications or identify the existing owner; do not imply they already exist. |
| ZR-011 | Medium | Document version/status metadata does not make authority and maturity sufficiently clear, especially where 06 has a lower version number but higher cross-document authority. | 00, 06, 07, 08, 09, 10 | Clarify authority separately from version number and define status/version conventions; do not change version numbers without a documented versioning rule. |
| ZR-012 | Medium | Repeated architectural distinctions can drift when independently restated. | 00–10 | Establish canonical definitions and ownership in 06; retain local explanations but explicitly defer to the canonical contract. |
| ZR-013 | Medium | Some open implementation questions are broad enough to appear to reopen decisions already accepted at the architecture or TADR level. | 06, 07, 08, 09, 10 | Narrow open questions to unresolved implementation details and cite the accepted architectural decision. |
| ZR-014 | Low | Editorial inconsistencies and terminology drift reduce navigability and can obscure contract meaning. | 00–10 | Correct only clear errors and inconsistent naming; preserve technical meaning and examples. |
| ZR-015 | High | Harness Runtime, Resource Management, and Metering were not all represented as explicit authoritative owners in the baseline ownership/state tables; model metering wording could imply that Model owns the platform-wide usage ledger. | 06, 07, 08, 09, 10 | Add explicit owners for Harness Runtime, Resource Management, and Metering; distinguish source usage facts, allocation, actual consumption, usage ledger, and billing; preserve Model's ownership of model-domain state. |
| ZR-016 | Medium | MCP Management and Connector Management appear in the architecture/API/runtime descriptions but were not explicit rows in the baseline subsystem ownership table. | 00, 06, 09, 10 | Define their bounded responsibilities in Document 06 and preserve Security and Runtime as the authorities for authorization, secrets, and execution isolation. Mark dedicated domain specifications as future scope. |

## Correction order

1. Resolve authority and terminology.
2. Reconcile TADR identifiers and references.
3. Reconcile architectural planes, layers, and subsystem ownership.
4. Reconcile lifecycle and state ownership.
5. Reconcile harness management/runtime boundaries.
6. Reconcile security audit and observability.
7. Reconcile API route catalog and internal interface distinctions.
8. Synchronize technology decisions, implementation phases, and acceptance criteria.
9. Correct future-document references and metadata.
10. Run full-set regression and consistency audits.

## Audit loop log

| Iteration | Scope | Result | Follow-up |
|---|---|---|---|
| Baseline audit | Initial cross-document review of all 11 specifications | Confirmed findings ZR-001 through ZR-014 | Apply corrections and run full-set validation |
| Iteration 1 — implementation | Authority, architecture mapping, lifecycle boundaries, TADR register, API routes, security/audit, implementation priorities, references | First correction pass applied across all 11 specifications; plan and register added under `docs/reconciliation/` | Full-set validation identified phase/priority duplication and residual route-reference drift; corrected in the follow-up pass |
| Iteration 1 — validation | Re-fetched all 11 specifications from the working branch | All 37 TADR detailed headings are unique and sequential; no TADR references point to missing IDs; TADR summary priorities match detailed decisions; API route catalog consolidated; Markdown fences balanced and no duplicate headings found | Deeper ownership review identified ZR-015; apply owner/ledger clarification and repeat full-set validation |
| Iteration 2 — implementation | Refined ownership and state authority | Added Harness Runtime, Resource Management, and Metering to Document 06 ownership and state tables; separated usage source facts, allocation, actual consumption, metering ledger, and billing | Re-audit all 11 documents and update this register |
| Iteration 2 — deeper audit | Reconciled API/runtime subsystem references against the baseline ownership table | Identified ZR-016: MCP Management and Connector Management were referenced as owners but absent from the baseline table | Added bounded ownership rows in Document 06; repeat full-set audit |
| Iteration 2 — implementation | Reconciled technology baselines and milestone acceptance criteria | Updated Documents 00, 02, and 06 to distinguish P0/P1/P2 selections and candidates; corrected Data Plane backup/usage acceptance staging; synchronized runtime, metering, resource, MCP, and connector ownership | Run final complete audit and compare branch against main |
| Iteration 3 — final full-set audit | All 11 specifications re-fetched and checked | No actionable cross-document inconsistencies detected in the checked scope; all 37 TADR headings and summary rows match; priorities match detailed decisions; API route families reconcile; no stale API document title, superseded route examples, duplicate headings, or unbalanced Markdown fences found | Sync working branch with latest `main`, then revalidate |
| Iteration 4 — branch baseline synchronization | Compared working branch with current `main` and inspected intervening commits | `main` contained three later commits adding the project README and specification index only; no specification content conflicted | Created `docs/specification-reconciliation-final` from current `main`, transferred the 11 reconciled specs and two review artifacts, and preserved the newer README files |
| Iteration 4 — final validation | Re-fetched all 11 specifications and both reconciliation artifacts from the final branch | No actionable issues detected by the final structural, TADR, route-family, document-title, and Markdown checks; final branch was 13 commits ahead and 0 behind `main` before PR creation | Opened [Pull Request #2](https://github.com/saviornt/Zentronic/pull/2); intentionally open implementation details and planned future specifications remain documented |

## Change log

- Added `docs/reconciliation/RECONCILIATION_PLAN.md` and this correction register.
- Updated Documents 00–10 in the reconciliation branch; no document was removed or consolidated.
- Rebuilt Document 07's TADR summary to match detailed TADR-001 through TADR-037 headings.
- Updated Document 10 with the canonical route catalog and harness management/runtime boundary.
- Updated Document 06 with full document authority and open-decision crosswalk.
- Updated implementation-stage references to match P0/P1/P2 priorities.
- Added ZR-015 after deeper ownership review and updated Document 06 accordingly.
- Added ZR-016 for MCP and Connector ownership and updated Document 06 accordingly.

All proposed changes remain on `docs/specification-reconciliation-final` and are submitted in [Pull Request #2](https://github.com/saviornt/Zentronic/pull/2). `main` has not been modified and the pull request has not been merged. The final audit found no remaining actionable inconsistencies within the reviewed 11-document scope. Open implementation details and planned future specifications are intentionally retained and are not treated as errors.
