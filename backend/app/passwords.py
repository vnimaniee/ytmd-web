"""Argon2id password verification and an interactive .env hash generator.

Run ``python -m app.passwords`` from backend/ or inside the application image.
This module deliberately does not load Settings, so hashes can be generated
before credentials have been configured.
"""
import argparse
import getpass
import sys
import warnings

from argon2 import PasswordHasher, Type, extract_parameters
from argon2.exceptions import HashingError, InvalidHashError, VerificationError, VerifyMismatchError


_hasher = PasswordHasher(type=Type.ID)


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password must not be empty")
    return _hasher.hash(password)


def validate_password_hash(encoded: str) -> None:
    """Reject invalid configuration without including the secret in errors."""
    try:
        if extract_parameters(encoded).type is not Type.ID:
            raise ValueError("Unsupported hash type")
        try:
            # Also validate the complete encoding; extracting parameters alone
            # does not check the salt/digest or whether Argon2 can use them.
            _hasher.verify(encoded, "")
        except VerifyMismatchError:
            pass  # A valid hash need not match this validation-only password.
    except (ValueError, VerificationError):
        raise ValueError(
            "APP_PASSWORD_HASH must be a valid Argon2id hash; "
            "generate one with python -m app.passwords"
        ) from None


def verify_password(password: str, encoded: str) -> bool:
    if not encoded.startswith("$argon2id$"):
        return False
    try:
        return _hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError, UnicodeError):
        return False


def main(argv=None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    try:
        # Refuse getpass's echoing fallback when a secure terminal is absent.
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Password: ")
            if not password:
                print("Password must not be empty.", file=sys.stderr)
                return 1
            confirmation = getpass.getpass("Confirm password: ")
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print("Password entry cancelled or no secure terminal is available.", file=sys.stderr)
        return 1
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 1
    try:
        encoded = hash_password(password)
    except (HashingError, UnicodeError):
        print("Unable to generate an Argon2id hash.", file=sys.stderr)
        return 1
    # Single quotes preserve the hash's dollar signs in Docker Compose .env files.
    print(f"APP_PASSWORD_HASH='{encoded}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
