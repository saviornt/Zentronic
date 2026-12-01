# Issue 114 — Post-quantum research and architecture proposal

Date: 2026-11-30. Status: **proposed, not implemented or ratified**.
Tracking: [#114](https://github.com/saviornt/Zentronic/issues/114);
coordination: [#115](https://github.com/saviornt/Zentronic/issues/115), #55, #85, #62, #63.
Research baseline: [main 327e0f24](https://github.com/saviornt/Zentronic/commit/327e0f24dce9d42702b2ee7636c78a4c387dd001).
Observed baseline CI: [46526862606](https://github.com/saviornt/Zentronic/actions/runs/46526862606) succeeded; this is not PQC evidence.

This standalone proposal covers PQC-A (research/inventory) and PQC-B (design/planning).
It supplements, but does not amend, the [Security Specification](../specs/05%20-%20Security%20Specification.md),
[Architecture Baseline](../specs/06%20-%20Architecture%20Baseline.md),
[TADR](../specs/07%20-%20Technical%20Architecture%20Decision%20Register.md),
[Backend API](../specs/10%20-%20Platform%20Backend%20API%20Specification.md) and
[Milestones Task List](Milestones%20Task%20List.md). Active PRs #113 and #116–119,
#103, #97 and #50 were inspected for touched paths; this new file avoids those
paths. Re-audit the integration baseline before code changes. No current
acceptance checkbox changes or issue closure are warranted.

## A. Research and threat assessment

### Standards and decisions supported by research

| Source (verified 2026-11-30) | Relevance |
| --- | --- |
| [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final) | ML-KEM key establishment; not bulk encryption |
| [FIPS 204](https://csrc.nist.gov/pubs/fips/204/final) | ML-DSA signatures |
| [FIPS 205](https://csrc.nist.gov/pubs/fips/205/final) | SLH-DSA hash-based signatures |
| [NIST IR 8547](https://csrc.nist.gov/pubs/ir/8547/final) | Final October 2026 transition guidance; prioritize long-lived confidentiality; migration goal 2035, not an assumed Zentronic compliance deadline |
| [RFC 9954](https://www.rfc-editor.org/info/rfc9954/) and [RFC 10024](https://www.rfc-editor.org/info/rfc10024/) | TLS 1.3 hybrid framework and standardized ECDHE/ML-KEM groups |
| [RFC 9881](https://www.rfc-editor.org/info/rfc9881/) and [RFC 10073](https://www.rfc-editor.org/info/rfc10073/) | ML-DSA and composite signatures in X.509; certificate support alone does not establish TLS handshake authentication support |
| [RFC 9964](https://www.rfc-editor.org/info/rfc9964/) | ML-DSA in JOSE/COSE; assess service token compatibility separately |
| [OpenSSL 3.5 SSL_CONF](https://docs.openssl.org/3.5/man3/SSL_CONF_cmd/) | Hybrid TLS group controls |
| [cryptography 50.0.2 changelog](https://cryptography.io/en/50.0.2/changelog/), [ML-KEM](https://cryptography.io/en/50.0.2/hazmat/primitives/asymmetric/mlkem/), [ML-DSA](https://cryptography.io/en/50.0.2/hazmat/primitives/asymmetric/mldsa/) | Existing pinned dependency exposes PQ primitives on supported backends |
| [PyJWT algorithms](https://pyjwt.readthedocs.io/en/stable/algorithms.html), [API](https://pyjwt.readthedocs.io/en/stable/api.html) | Verify actual RFC 9964 encoding, algorithm and key handling, not merely presence of key types |
| [NGINX PQC guidance](https://docs.nginx.com/app-delivery/google/quickstart/pqc/) | Candidate reference proxy; verify actual image, build, configuration and negotiation |

Use standardized ML-KEM, ML-DSA, and protocol implementations, not pre-standard
Kyber/Dilithium variants or a homemade hybrid combiner. Prefer existing supported
providers. Defer SLH-DSA until an actual long-term signing use case, performance
budget and supported provider are demonstrated. No claim of FIPS module validation
follows from using a FIPS algorithm. Recheck errata and dependency advisories
before implementation.

### Repository cryptographic inventory (source inspection, not runtime certification)

| Surface | Observed baseline | Exposure / action |
| --- | --- | --- |
| pyproject.toml, uv.lock | Python >=3.14; cryptography 50.0.2, PyJWT 2.15.1 | Primitive availability documented; build/backend probes pending |
| infrastructure/secrets/local.py | AES-256-GCM, random 96-bit nonces, versioned key identifiers, legacy envelope support and historical keyring | Retain; enforce nonce usage limits and key custody; no ML-KEM replacement for AEAD |
| subsystems/secrets/service.py | AAD binds organization and secret ID | Preserve; #115 owns tenant key isolation and migration |
| subsystems/identity/security.py, recovery.py | Encrypted MFA factor and reset outbox token, purpose-specific context; HMAC-SHA256 throttling | Preserve contexts, review key scopes with #115 |
| infrastructure/security/passwords.py, mfa.py | Argon2id; RFC 6238 HMAC-SHA1 six-digit TOTP, 160-bit seed; random recovery codes (12 random bytes), SHA-256 digest | Not public-key cryptography; separate entropy, rate-limit and interoperability review; no blanket PQ strength claim |
| subsystems/identity/service_identity.py, recovery.py | 48-byte random service secret, 32-byte reset token, SHA-256 digests | Preserve credential lifecycle; review effective strength and retention |
| infrastructure/security/tokens.py | Pinned issuer algorithm (HS256/384/512, RS256/384/512, ES256/384/512), key ID, audience, type and lifetime checks | RSA/ECDSA vulnerable to future quantum forgery; HMAC not public-key; do not widen policy without validated format/issuer/key migration |
| subsystems/audit/checkpoint.py | Ed25519 signature, canonical checkpoint, SHA-256 public-key fingerprint, historical public trust | Long-lived forgery exposure; propose versioned ML-DSA checkpoint and external evidence |
| core/config.py, operational key/audit runbooks | Local master/keyring configuration, signing keys and recovery procedures | No explicit PQ profile; retain recovery and independently controlled audit keys |
| deployment/compose/docker-compose.yml | PostgreSQL 18 reference service | Does not prove production TLS; enumerate each deployed hop |
| Security Specification / TADR-017,018,031,032,036 | Native secrets, optional external backend, typed configuration, tenant model, backup/recovery | Preserve boundaries; formal amendments after coordination |
| Artifact trust, distributed node PKI, external connectors | Normative/future scope; implementation not established by this audit | Require capability contracts and separate owning-phase evidence |

Remaining inventory work: enumerate each installed runtime's TLS library,
certificate issuer/chain, algorithms, trust stores, session resumption, endpoints
and peer capabilities (browser/client -> ingress -> API, API -> DB, SMTP,
OTLP, queue transport, object storage, connector/provider, worker/node/harness).
Record whether traffic is local IPC, plaintext on a specifically authorized
isolated boundary, classical TLS, or verified hybrid TLS. Inventory backup
encryption/wrapping, artifact digest and signing paths, session token generation,
and all provider-specific key stores and external dependencies. Do not treat
an uninspected path as protected. Capture inventory in a machine-readable
cryptographic bill of materials (CBOM) with component/version/build, purpose,
algorithm, key type/size, trust boundary, owner, format, retention, rotation,
provider, policy and evidence status; no secret material or identifying payloads.
Runtime and environment evidence is an explicit remaining PQC-A gate.

### Threat model and priority

| Threat | Control | Residual exposure |
| --- | --- | --- |
| Passive capture now, future quantum decryption | Hybrid key agreement on each required network hop | Historical captures cannot be retroactively protected; external/classical hops remain exposed |
| Active future forgery of RSA/ECDSA/Ed25519 credentials | Migrate authentication and long-lived signatures separately | Hybrid KEX alone does not authenticate with PQ signatures |
| Long-term audit evidence forgery | Versioned signatures, independent archival trust, re-attestation of verified historical evidence before classical trust is lost | Cannot retroactively prove events or repair already compromised evidence |
| Algorithm confusion, downgrade, stripped signature, replay | Local policy, key-purpose/type binding, strict negotiation, bounded parsing, versioned formats | Compromised policy administrator/provider still trusted |
| Key theft or cross-tenant access | #115 isolation, scoped key references, independent custody, revocation | PQC does not solve access control, endpoint compromise or root-key compromise |
| Resource exhaustion from larger keys/messages | Bounded sizes, rate limits, handshake timeouts, load tests | Operational capacity may require changes |
| Backup loss / rollback data loss | Historical readers, escrow where appropriate, restore drills, no destructive conversion | Unavailable historical keys can make recovery impossible |

Prioritize long-retention network confidentiality, then long-lived signed audit
evidence, followed by short-lived asymmetric service credentials and distributed
PKI when the owning protocols are available. Maintain Standard as a secure mode.

## B. Proposed architecture (requires maintainer ratification)

### Profile contract

Deployment-level typed configuration, proposed setting
`ZENTRONIC_CRYPTO_PROFILE=standard|pqc-beta`. Display labels are **Standard**
and **PQC-[beta]**. Default is Standard; invalid values fail configuration
validation. Profile changes are privileged configuration changes, not an
ordinary tenant or per-request switch. Record effective policy and capabilities
without key material. No profile automatically grants access or bypasses #115.

| Capability | Standard | PQC-[beta] initial supported reference profile |
| --- | --- | --- |
| Existing encryption, auth and password controls | Preserve | Preserve |
| Designated network ingress | Existing secure deployment policy | TLS 1.3, required X25519MLKEM768, no classical-only fallback |
| TLS certificate authentication | Existing validated PKI | Initially classical validated PKI; explicitly disclose |
| Audit export creation | Existing Ed25519 format | New versioned ML-DSA-65 signed checkpoint after validation |
| Historical audit verification | Existing formats; new readers must understand new formats if supported | Same, distinguish historical classical assurance |
| Service JWT | Existing pinned policy | Initially existing policy; no claim of PQ token signing |
| Other TLS hops and external services | Existing secure policy | Inventory and label each; only claim hybrid where enforced and tested |
| Distributed PKI / artifact signing / SLH-DSA | Existing scope | Deferred until protocol/provider and owning subsystem readiness |

Initial beta scope is a **bounded reference deployment**, not platform-wide
quantum resistance. Beta release requires both mandatory ingress and audit
capabilities; until then advertise development status, not an available profile.
If a required capability is absent, fail closed before accepting protected
traffic or issuing affected signatures. Unsupported optional paths are visible
in capability status and prohibited from silently satisfying a required
policy. Standard may negotiate hybrid when supported; it is not a mandate
to disable stronger cryptography. Do not weaken existing TLS or identity
controls. Explicit, audited operator rollback only; never automatic fallback.

### Ownership and interfaces

Security owns cryptographic policy, permitted algorithms and purposes, key
references and capability validation. Existing Identity, Audit and Secrets
services own their respective workflows and authorization. Transport adapters
own TLS setup/negotiation; platform deployment config owns topology. Harnesses
own internal execution and crypto outside platform interfaces; Zentronic
controls only its managed endpoints/resources and reports external limitations.

Prefer small purpose-specific contracts over a universal crypto API:
- Policy resolution: immutable effective profile, allowed operations,
  required capabilities and format/version policy.
- Capability probe: provider/build identity plus tested key generation,
  signing/verification or TLS negotiation capabilities; no secret export.
- Signing: authorized purpose-bound key reference, algorithm and format;
  verify against trusted expected algorithm/key/type, not untrusted metadata.
- Existing SecretEncryption interface: retain AEAD/context semantics; any
  key scope or envelope change must be jointly designed with #115.
- Transport: enforce configured groups at actual TLS endpoints; not an
  application-layer reimplementation of TLS or direct use of ML-KEM.
- Key records: immutable identifier, purpose, algorithm, provider reference,
  scope, creation/activation/retirement/revocation state and permitted
  operations; no private bytes in general-purpose metadata.

Keep key material behind provider-specific interfaces; separate signing,
encryption, key establishment and tenant scopes. Use local storage initially
with existing custody rules; KMS/HSM adapters are optional only when verified
to support the exact operation and formats. Do not add provider dependencies
until the spike demonstrates a gap. Distinguish application cryptography's
backend from stdlib ssl, proxy and database client libraries.

### Transport plan

Reference ingress: evaluate a pinned NGINX/OpenSSL >=3.5 build; use a TLS
1.3-only listener configured to allow only the approved hybrid group for
the required profile. Validate real client interoperability, CA/hostname
verification, SNI and proxy trust. Prevent direct API port bypass via bind
address/network policy. Define the proxy-to-API boundary explicitly; if
not colocated within an approved isolated deployment boundary, require
authenticated transport and record its actual assurance. Do not advertise
end-to-end PQ protection if any relevant hop is classical/plaintext.
Disable 0-RTT for protected API operations; initially disable session
resumption on the reference required listener until resumed handshake
assurance is demonstrated. Use an OpenSSL client supporting the group,
a classical-only client and an independent supported client to test positive
and negative negotiation. Measure handshake sizes, latency, memory and
failure behavior. A TLS version or cipher suite alone is not proof of
negotiated hybrid key agreement.

### Signatures and migration

Audit: propose new explicitly versioned checkpoint format with ML-DSA-65
using cryptography's supported provider, separate offline signing key and
trusted public-key registry. Bind format, algorithm, key identifier,
purpose, chain scope, count, range and digest to canonical signed metadata.
Use a documented canonicalization contract and strict size/schema checks.
Retain unchanged legacy Ed25519 reader; caller/trust policy decides allowed
format, not document-selected downgrade. A classical-only historical export
must not satisfy a PQ-required verification policy. Evaluate SHA-384/512
for new long-term evidence independently of existing SHA-256 chain;
if retained, document its limitations and never silently rewrite history.
Re-attest legacy evidence by signing an unambiguous digest of original
verified export plus provenance and timestamp; this is not retroactive
authentication. Independently archive public trust, exports and timestamps.
Do not invent composite signatures; use established protocol formats where
needed and require all mandated components.

Service tokens: spike RFC 9964 with PyJWT 2.15.1 and actual backend; inspect
registered algorithms, key parsing, issuer/audience/type/lifetime and size
limits. If unsupported, retain current mode and propose an explicit
dependency or protocol change. Do not register an ad hoc algorithm or accept
both symmetric and asymmetric keys interchangeably. Later migration should
bind issuer, key ID, algorithm, purpose and trusted key type; distinct
issuer/version cohorts and overlap expiry prevent confusion. Short token
lifetimes and explicit revocation remain. TLS certificate signature and
handshake authentication are separate capabilities; evaluate RFC 9881 and
10073 plus actual peer support before distributed PKI.

### Recovery, rollback, tenancy and interoperability

Keep old public keys for historical verification and old decryption keys only
as long as authorized retention/recovery requires. New writes use active
policy; read support and verification policy are distinct. Rollback cannot
delete new-format readers or keys needed for recovery. Preflight backups,
restore into isolated reference environment, test old/new read and verify,
and publish trust transitions before activating signing keys. Use bounded,
restartable migrations with progress and integrity evidence; never log key
material, tokens or plaintext. No in-place destructive conversion.

#115 owns tenant/account identity and authorization, RLS, tenant namespace
and key hierarchy/ownership. #114 owns crypto algorithm policy, capability
and signature/transport formats. Joint approval required for key provider
interfaces, key purpose/scope, AAD, secret envelope and recovery procedures.
Do not change shared key or secret code before this checkpoint. Tenant
context derives from authenticated authorization; no request-supplied
tenant/key reference may select another tenant's keys. Neither profile
changes authorization. External harnesses/providers may be classical;
disclose per-hop limitations and reject calls where policy mandates PQC.

### Delivery sequence and acceptance gates

The following is a proposed evidence plan, not a duplicate roadmap completion
register. After review, add links and phase staging to the master task list
and ratify decisions through a dedicated reconciliation PR. Do not assign
a TADR ID before checking the then-current register.

| Checkpoint | Required deliverable and evidence | Dependency |
| --- | --- | --- |
| PQC-A | Source inventory, cited research, threat assessment; complete runtime CBOM and capability spike on pinned reference image | Current source snapshot; runtime access |
| PQC-B | Ratified profile, architecture, scope, test plan and #115 shared contract; reconcile owning specifications and roadmap | A findings; Codex coordination |
| PQC-C | Typed policy/profile, capability checks, Standard regressions, no fake enabled state | B |
| PQC-D | Pinned reference hybrid ingress and versioned ML-DSA audit export, independent positive/negative interoperability | C, audit recovery baseline |
| PQC-E | Key migration, trust rotation, historic verification, rollback, restore drills | D, joint #115 contracts where needed |
| PQC-F | Integrated tests, threat review, performance and isolation evidence, documented limitations | E, #115 applicable controls |
| PQC-G | Final reconciliation, full CI, post-merge audit, issue closure only after accepted scope | F |

Detailed test matrix (proposed acceptance criteria):
- Standard: existing authentication, secret rotation, audit verification,
  recovery and CI gates pass without changed default configuration.
- Capability: actual locked Python/backend key generation and ML-KEM
  encapsulation/decapsulation roundtrip, ML-DSA signing/verification,
  known-answer or independent vectors, invalid input and unsupported provider
  negative tests. Record versions and build provenance; test all supported
  reference platforms, not just imports.
- Transport: verified TLS 1.3 hybrid group in every designated handshake;
  zero successful classical-only/TLS 1.2 required-listener handshakes;
  reject invalid certificates and wrong hostnames; prove no direct port bypass,
  test concurrent connections and interruption/restart.
- Signatures: independent verification of new exports; reject altered event,
  metadata, signature, algorithm, format, key ID, malformed lengths, revoked
  keys and classical-only documents under PQ-required policy; retain old
  format verification with correct assurance. Test key rotation and missing
  keys with controlled failures; no secret leakage.
- Migration: restore both profiles and historical objects from backup;
  exercise profile rollback and interrupted/resumed migrations; demonstrate
  no unauthorized cross-tenant reads/writes or key selection after rotation.
- Performance: measure baseline and beta handshake/export p50/p95, CPU,
  memory, certificate/header/export sizes under documented reference
  concurrency. Proposed provisional gate: p95 handshake latency <=2x Standard
  under identical local controlled load; no failed authorized requests or
  resource exhaustion at configured reference load. Record measured absolute
  limits and agree any revised budget before accepting beta; do not tune
  security down to meet a budget.
- CI: repository formatting/lint/type/tests/migrations/security/dependency/
  secret checks and warnings-as-errors Sphinx build, plus dedicated required
  PQC reference integration job; no skipped required capabilities counted
  as pass. Record actual commit, commands, logs, outcomes and deployment
  evidence separately.
- Documentation: clearly mark beta, exact supported topology, classical
  authentication and external hops, configuration, operational runbook,
  key custody/rollback/recovery, and explicit nonclaims (FIPS validation,
  absolute security, universal PQC).

### Open decisions and blockers

1. Ratify bounded initial beta scope and candidate ML-DSA-65/hybrid group,
   configuration naming, performance budget and deployment topology.
2. Execute pinned runtime probes; source documentation is not runtime evidence.
3. Coordinate #115 key ownership and data-envelope contracts with Codex.
4. Reconcile current Security Specification, Architecture Baseline, TADR,
   backend API and roadmap only after active overlapping changes settle;
   review affected phase plans and operating guidance.
5. Select actual reference proxy image and certificate lifecycle; validate
   client support and non-ingress transport inventory. Resolve JWT support
   separately; no custom JOSE crypto.
6. No PQC code, dependency updates, runtime tests, production deployment,
   acceptance or issue closure occurred in this documentation increment.


## Consolidation note

Preserved source evidence from 83b6fbb992d888f4c993b2f0e77a6757341b0b1a. Historical observations are not current acceptance. The Architecture Baseline §29, Security §30 and TADR-038–040 govern upon ratification; explicit oversight is distinct from owner-approved sharing. Revalidate evidence on the integration candidate.
