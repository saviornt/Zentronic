# Hybrid TLS reference ingress

This reference ingress is the transport component of the approved
PQC-[beta] scope in [#114](https://github.com/saviornt/Zentronic/issues/114).
Standard installations keep their existing ingress. Reference ingress
assurance covers the external client-to-proxy hop. TLS authentication
uses the deployment's verified classical certificate chain.

## Reference topology

Run the platform API with a private Unix socket and the ingress service on
the same host. The proxy is the only published API ingress. The socket
directory is a restricted host resource and must be inaccessible to
unrelated host accounts and containers. Do not open a second API TCP
listener for this topology.

Set the socket and certificate directories to absolute host paths.
Use an unprivileged ingress UID and GID with permission to traverse the
socket directory, connect to the socket, and read the certificate and its
private key. The database and the audit signing key are outside this
proxy's mounts. Manage certificate issuance, renewal, and key custody
independently. Place the leaf and intermediates in `fullchain.pem` and
the matching private key in `privkey.pem`.

```sh
export ZENTRONIC_CRYPTO_PROFILE=pqc-beta
export ZENTRONIC_API_SOCKET_PATH="$ZENTRONIC_API_SOCKET_DIR/api.sock"
uv run zentronic-serve
docker compose -f deployment/compose/docker-compose.pqc-ingress.yml up -d
```

The Compose defaults bind host loopback port 8443. Set
`ZENTRONIC_PQC_BIND_ADDRESS` and `ZENTRONIC_PQC_HOST_PORT` for the
approved interface and port. Keep unrelated reverse proxies and terminators
out of this reference topology unless their TLS behavior is separately
verified. Configure trusted hosts and secure browser cookies as required by
the operating environment.

The launcher validates the socket boundary and ML-DSA provider before
starting. The default Standard profile remains compatible with the existing
entry point. PQC-[beta] audit export defaults to ML-DSA-65 and rejects an
explicit Ed25519 export request. Offline verification still requires selection
of the appropriate historical algorithm and its independently trusted key.

## Expected transport evidence

A trusted client verifies the certificate chain and hostname and negotiates
TLS 1.3 with `X25519MLKEM768`. Classical-only clients and TLS 1.2 cannot
negotiate on this listener. Session resumption and early data are disabled.
Within the reference host, the private socket carries the HTTP request to
the API. Access logs record the TLS version, group and response status
without request targets or caller identifiers.

After updating the pinned image or certificate, verify the accepted
group and hostname before restoring service. Repeat the classical-only,
TLS 1.2 and wrong-hostname checks. Verify that the app has no directly
reachable TCP listener. A rollback to a Standard listener is an
explicit operator decision and changes transport assurance.

This configuration does not change database, worker, SMTP or OTLP
transport. The current reference scope does not include PQ TLS
authentication or ML-DSA service tokens. Audit checkpoints and their
independent keys are governed by the audit export runbook.
