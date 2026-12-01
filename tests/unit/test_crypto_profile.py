"""Verify explicit profile selection and private API listener policy."""

from pathlib import Path

from pydantic import ValidationError
import pytest

from zentronic.bootstrap.application import create_app
from zentronic.core.config import Settings
from zentronic.serve_main import create_server


def test_standard_keeps_existing_api_entrypoints() -> None:
    """The default app can serve on its configured TCP endpoint."""
    settings = Settings(environment="test")
    assert settings.crypto_profile == "standard"
    assert create_app(settings).state.settings == settings
    assert create_server(settings).config.uds is None


def test_pqc_profile_requires_private_socket(tmp_path: Path) -> None:
    """Unknown profiles or unsafe sockets cannot silently become Standard."""
    with pytest.raises(ValidationError):
        Settings.model_validate({"environment": "test", "crypto_profile": "unexpected"})
    beta = Settings(
        environment="test", crypto_profile="pqc-beta", api_socket_path=str(tmp_path / "api.sock")
    )
    with pytest.raises(RuntimeError, match="private-socket"):
        create_app(beta)
    tmp_path.chmod(0o777)
    with pytest.raises(ValueError, match="socket directory"):
        create_server(beta)
    tmp_path.chmod(0o700)
    assert create_server(beta).config.uds == str(tmp_path / "api.sock")
