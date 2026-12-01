"""Generate local development secrets without persisting them in the repository."""

import base64
import secrets


def main() -> None:
    """Print fresh values for a local .env file; never write secret material to disk.

    Generate independent encryption, JWT signing and authentication throttle keys.
    Output contains plaintext credentials; capture it only in a trusted environment
    and never commit or retain it in logs.

    """
    encryption_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    signing_key = secrets.token_urlsafe(48)
    throttle_key = secrets.token_urlsafe(48)
    print("# Copy these values into your ignored .env file. Do not commit them.")
    print(f"ZENTRONIC_SECRETS_MASTER_KEY={encryption_key}")
    print("ZENTRONIC_SECRETS_MASTER_KEY_ID=v1")
    print(f"ZENTRONIC_JWT_SIGNING_KEY={signing_key}")
    print("ZENTRONIC_JWT_ACTIVE_KEY_ID=dev")
    print(f"ZENTRONIC_AUTH_THROTTLE_KEY={throttle_key}")


if __name__ == "__main__":
    main()
