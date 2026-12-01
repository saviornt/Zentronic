# PQC runtime capability evidence for #114

This follows the analysis in [PR #121](https://github.com/saviornt/Zentronic/pull/121).
The test environment was Codex Cloud on x86-64 Linux. The application lock was
checked against accepted main `64b01235`. The exercises used disposable
loopback listeners and synthetic cryptographic input.

## Standards and builds verified

- NIST publishes [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final) for ML-KEM,
  [FIPS 204](https://csrc.nist.gov/pubs/fips/204/final) for ML-DSA and
  [FIPS 205](https://csrc.nist.gov/pubs/fips/205/final) for SLH-DSA. The first
  two apply to the candidates in #121. SLH-DSA remains outside the candidate
  profile. FIPS algorithm use by itself does not establish module validation.
- [RFC 9954](https://www.rfc-editor.org/info/rfc9954/) defines the TLS 1.3
  hybrid framework. [RFC 10024](https://www.rfc-editor.org/info/rfc10024/)
  specifies the standardized negotiated groups including X25519MLKEM768.
  [RFC 9964](https://www.rfc-editor.org/info/rfc9964/) describes ML-DSA for
  JOSE and COSE.
- CPython 3.14.10 linked its `ssl` module against OpenSSL 3.5.9. The locked
  `cryptography==50.0.2` wheel reported OpenSSL 4.0.3 for its own backend.
  `PyJWT==2.15.1` registered no ML-DSA algorithm. The system OpenSSL client
  and verification CLI was 3.5.7.
- The NGINX candidate is the `linux/amd64` build of
  `nginx@sha256:8eb04fe3b385090e9aa02961f77398ad09b6bf33ab07f6669a5bb7acce22c0d3`.
  `nginx -V` reported NGINX 1.30.8 built with OpenSSL 3.5.9.

## Primitive and transport results

| Check | Actual result |
| --- | --- |
| ML-KEM-768 via application wheel | Generated disposable keys, encapsulated and decapsulated the same shared secret. Rejected a truncated ciphertext with a length error. Altering a byte of a correctly sized ciphertext yielded a different secret under implicit rejection. |
| ML-DSA-65 via application wheel | Generated a key and verified its signature. Verification of a changed message raised `InvalidSignature`. Exported the public key in SPKI PEM and verified the original signature independently of the Python package using the system OpenSSL CLI. |
| Candidate NGINX ingress | TLS 1.3 reported `X25519MLKEM768` and a verified hostname. An HTTP request returned 200 on the required listener. |
| Candidate fallback behavior | Classical X25519-only TLS 1.3, TLS 1.2, and the wrong verification hostname failed on the required listener before an HTTP response. |
| Classical comparator | A separate listener accepted TLS 1.3 X25519 and returned HTTP 200 with its certificate verified. This comparator was only a test fixture for compatibility. |

The required listener used `ssl_protocols TLSv1.3` and
`ssl_conf_command Groups X25519MLKEM768`, with session cache, tickets and
early data disabled. The OpenSSL client supplied `-verify_return_error`,
`-verify_hostname localhost`, the disposable certificate as its trust
anchor, and an explicit TLS version and group per test. The transcript
reported `TLS_AES_256_GCM_SHA384` and `rsa_pss_rsae_sha256`. The RSA
certificate and handshake signature provide classical authentication. The
hybrid result applies to key establishment.

## Remaining cryptographic inventory

| Boundary | Current source or test evidence | Evidence required for acceptance |
| --- | --- | --- |
| Browser or other client to ingress | Candidate openssl-to-NGINX handshake verified on a published image digest; test used its disposable RSA trust anchor. | Independent supported peer, actual certificate lifecycle, route through the API, and review of ingress bypass and measured performance. |
| Ingress to API and API to PostgreSQL | Reference application tests use loopback HTTP to the API. Compose exposes PostgreSQL on loopback and does not configure its server TLS. | Specify the accepted isolation boundary or verify transport and peer assurance on every hop in the supported topology. |
| SMTP and OTLP | SMTP adapter supports TLS modes. OTLP transport depends on configured endpoint and exporter. | Record actual peer, trust and handshake evidence for selected reference topology. |
| Secret, MFA, reset, session and service credentials | Locked AEAD, digest, token and password paths are identified in #121. No ML-DSA algorithm in the installed JWT provider. | Agree #115 key hierarchy and historical envelope handling. Keep service token policy compatible in the first beta scope. |
| Audit exports and backups | Signed checkpoint format uses Ed25519. The operator retains independently trusted public keys and separately protected encryption material. | Agree a versioned ML-DSA checkpoint format and test independent verification, historic readers, key rotation and restore. |
| Artifact and future external or distributed services | Implemented filesystem artifact metadata has a SHA-256 content digest. Other providers and distributed authentication depend on their owning contracts. | Record every included provider and its actual boundaries. A content digest proves integrity only when compared to trusted metadata. |

This evidence supports selecting the reference ingress for further testing.
The Standard and PQC-[beta] application profiles, full deployment inventory,
independent TLS peer and signed audit format still require their own
implementation and acceptance evidence.


## Consolidation note

Preserved source evidence from 7e87fcc22a73e001c30f71729ee23d044c7d67df. Historical observations are not current acceptance. The Architecture Baseline §29, Security §30 and TADR-038–040 govern upon ratification; explicit oversight is distinct from owner-approved sharing. Revalidate evidence on the integration candidate.
