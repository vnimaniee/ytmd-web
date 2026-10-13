import os
from pathlib import Path
import subprocess
import sys
import warnings

from argon2 import PasswordHasher, Type, extract_parameters
from pydantic import ValidationError
import pytest

from app import passwords
from app.config import Settings


@pytest.fixture(scope="module")
def encoded_password():
    return passwords.hash_password("configuration-test-password")


def test_generated_hashes_use_random_salts_and_preserve_unicode_and_whitespace():
    password = "  비밀번호' $🔐  "
    first = passwords.hash_password(password)
    second = passwords.hash_password(password)
    assert first != second
    assert extract_parameters(first).type is Type.ID
    assert PasswordHasher().verify(first, password)
    assert PasswordHasher().verify(second, password)
    assert not passwords.verify_password(password.strip(), first)
    assert not passwords.verify_password(first, first)
    with pytest.raises(ValueError, match="empty"):
        passwords.hash_password("")


@pytest.mark.parametrize("kind", ["empty", "plaintext", "truncated", "invalid-digest", "other-type"])
def test_settings_reject_invalid_hash_without_exposing_it(encoded_password, kind):
    value = {
        "empty": "",
        "plaintext": "not-a-hash-private-value",
        "truncated": "$argon2id$broken-private-value",
        "invalid-digest": encoded_password + "!",
        "other-type": encoded_password.replace("$argon2id$", "$argon2i$"),
    }[kind]
    with pytest.raises(ValidationError, match="APP_PASSWORD_HASH must be a valid Argon2id hash") as caught:
        Settings(app_password_hash=value, app_password="legacy-private-value", _env_file=None)
    if value:
        assert value not in str(caught.value)
    assert "legacy-private-value" not in str(caught.value)


def test_single_quoted_dotenv_preserves_full_hash(tmp_path, monkeypatch, encoded_password):
    monkeypatch.delenv("APP_PASSWORD_HASH", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(f"APP_PASSWORD_HASH='{encoded_password}'\n", encoding="utf-8")
    configured = Settings(_env_file=env_file)
    assert configured.app_password_hash.get_secret_value() == encoded_password
    assert encoded_password not in repr(configured)
    assert encoded_password not in configured.model_dump_json()


def test_generator_prints_a_quoted_env_assignment_without_plaintext(monkeypatch, capsys):
    password = "interactive-비밀번호🔐"
    entered = iter([password, password])
    monkeypatch.setattr(passwords.getpass, "getpass", lambda prompt: next(entered))
    assert passwords.main([]) == 0
    captured = capsys.readouterr()
    line = captured.out.strip()
    assert line.startswith("APP_PASSWORD_HASH='")
    assert line.endswith("'")
    encoded = line.removeprefix("APP_PASSWORD_HASH='")[:-1]
    assert PasswordHasher().verify(encoded, password)
    assert password not in captured.out + captured.err


@pytest.mark.parametrize("entered", [[""], ["first-private-value", "second-private-value"]])
def test_generator_rejects_empty_or_mismatched_passwords(monkeypatch, capsys, entered):
    inputs = iter(entered)
    monkeypatch.setattr(passwords.getpass, "getpass", lambda prompt: next(inputs))
    assert passwords.main([]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err
    for value in entered:
        if value:
            assert value not in captured.err


@pytest.mark.parametrize("failure", [EOFError, KeyboardInterrupt, passwords.getpass.GetPassWarning])
def test_generator_does_not_fall_back_to_echoing_passwords(monkeypatch, capsys, failure):
    def unavailable(prompt):
        if failure is passwords.getpass.GetPassWarning:
            warnings.warn("Password may be echoed", failure)
        else:
            raise failure

    monkeypatch.setattr(passwords.getpass, "getpass", unavailable)
    assert passwords.main([]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "secure terminal" in captured.err


def test_generator_can_run_before_settings_are_valid(tmp_path):
    environment = {
        **os.environ,
        "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
        "APP_PASSWORD_HASH": "invalid-startup-hash",
        "MAX_CONCURRENT_DOWNLOADS": "invalid-startup-number",
    }
    result = subprocess.run(
        [sys.executable, "-m", "app.passwords", "--help"],
        cwd=tmp_path, env=environment, capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert "interactive" in result.stdout
