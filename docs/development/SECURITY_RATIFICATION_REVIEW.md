# Source equivalence and external reference review

2026-12-01. Audited #178 f241044000614315b76596c2f9c6ea64aa4e1e45.
CI 46586809139 and 46586805316 passed for that revision only.

## Source comparison

Enumerated all changed files from GitHub PR file lists; compared full source
content with candidate and reviewed each changed normative hunk. #121 research
(83b6fbb9), #156 isolation design (29e335a3), #159 runtime evidence (7e87fcc2)
are exact original prefixes with appended provenance. #156 additionally changes
Security §19, Architecture ZAB-O09 and TADR-032/038. Initial candidate omitted
explicit ordinary owner-approved expiring sharing, historical owner handling,
narrow atomic global audit writer and original rollout acceptance wording.
This amendment restores them and explicit backup/rollback compatibility;
oversight remains separately authorized under TADR-040. TADR-038 equivalent
policy retained (hybrid group, classical authentication, pinned tokens, distinct
custody, no downgrade, historical readers, deployment evidence).
No source PR closed; review comments, ancestry/unique #172 changes and
post-merge replacement acceptance still require reconciliation.

## Publisher verification

| Reference | Observed revision/status | Application |
| --- | --- | --- |
| NIST SP 800-207 / 207A | Final Aug 2020 / Sep 2023 | Zero trust, workload identities |
| NIST AI RMF | Official framework portal checked; exact latest revision not independently established | Risk governance |
| FIPS 203 | Final Aug 2024; planning note Nov 17 2025 references potential errata | ML-KEM |
| FIPS 204 | Final Aug 2024; July 31 2026 errata note | ML-DSA |
| FIPS 205 | Final Aug 2024 | SLH-DSA research only |
| RFC 9846 | July 2026 Proposed Standard; obsoletes 8446 | TLS 1.3 |
| RFC 9954 | July 2026 Informational | Hybrid framework |
| RFC 10024 | Aug 2026 Proposed Standard | X25519MLKEM768 |
| RFC 9964 | May 2026 Proposed Standard | JOSE/COSE ML-DSA; not proof of implementation |
| RFC 8693 | Jan 2020 Proposed Standard | Token exchange |
| RFC 9700 | Jan 2025 BCP 240 | OAuth security |
| OWASP ASVS | 5.0.0 stable May 30 2025 | Application verification |
| OWASP multi-tenant | Living guidance page checked | Isolation |
| OWASP GenAI | Portal lists 2026 LLM Top 10 and Securing Agentic Applications v2 | Agent threats; exact artifact versions to pin |
| PostgreSQL | Version 18 documentation checked; current points to 19 | RLS matching deployed major |
| SPIFFE | Concepts checked; spec versions to pin on adoption | Optional workload identity |
| MITRE ATLAS | Portal reachable but no readable content returned | Revision unverified |

Publisher links are in SECURITY_VERIFICATION.md; additional:
https://www.rfc-editor.org/info/rfc9964/ and https://asvs.owasp.org/.
NIST errata spreadsheets and RFC errata have not been exhaustively reviewed.
This is not certification, a provider conformity test or a complete external
reference gate pass. RLS does not cover TRUNCATE/REFERENCES; explicitly deny
unneeded table-level privileges. Pin PostgreSQL references to deployed major.
