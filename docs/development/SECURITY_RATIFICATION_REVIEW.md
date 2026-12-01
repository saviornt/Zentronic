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

## Follow-up verification

Audited fd0eaf7d7831ac5b9f0ff3cf9a7ae7a7c97a738a; CI 46588167949 and
46588163320 succeeded. All three preserved evidence files compared as exact
prefixes again. Source formal reviews and inline comments were empty in the
prior session. Normative review confirms TADR-032 now explicitly preserves
ordinary sharing, historical ownership, audit writer, database scope and key
custody; Security §19 and TADR-038 retain bounded crypto scope and rollback.

Publisher follow-up: AI RMF 1.0 (2023) remains the released baseline under
revision; AI 600-1 (2024) supplements it. MITRE ATLAS release v2026.10 is
published at https://github.com/mitre-atlas/atlas-data/releases. OWASP AISVS
v1.01 is stable; v1.02 is development, per https://github.com/OWASP/AISVS/releases.
Use immutable release identifiers for verification. RFC 9846 verified EID 9040
and technical updates require obsolete-version denial, fresh key shares and
key-update limits; validate the actual TLS provider under SV-05.

Open blocker: publisher FIPS 203/204 potential-update XLSX links were located
but web retrieval rejected XLSX content and container retrieval failed DNS.
Individual rows are not reviewed. Obtain the original spreadsheets from
https://csrc.nist.gov/files/pubs/fips/203/final/docs/fips-203-potential-updates.xlsx
and https://csrc.nist.gov/files/pubs/fips/204/final/docs/fips-204-potential-updates.xlsx.
Other RFC errata and immutable snapshots for living OWASP guidance remain open.

Cross-spec screening covered security-related lines in 00–10, with detailed
review of Security §30, Architecture §29 and TADR-038–040. Corrected legacy
managed-cloud-only acceptance language, ordinary sharing and table privileges.
This is not a complete line-by-line review of every specification. Final
amendment CI and comprehensive consistency/traceability review remain open.
