"""Offline RFC 6238 tokens and strict parsing of the common otpauth URI format."""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
import hmac
import re
import time
import unicodedata
from urllib.parse import clear_cache, parse_qsl, unquote, urlsplit

ALGORITHMS = ("SHA1", "SHA256", "SHA512")


class InputError(ValueError):
    """Safe to display to the user. Never include the supplied key or URI."""


def clean_label(value: str, field_name: str, required: bool = True) -> str:
    if not isinstance(value, str):
        raise InputError("Invalid account details.")
    value = value.strip()
    if not value and required:
        raise InputError(f"Enter a {field_name}.")
    if len(value) > 100 or any(unicodedata.category(c).startswith("C") for c in value):
        raise InputError("Use up to 100 printable characters per name.")
    return value


def decode_key(text: str) -> bytes:
    if not isinstance(text, str) or len(text) > 1024 or not text.isascii():
        raise InputError("Use the Base32 setup key provided by your service.")
    key = re.sub(r"[\s-]", "", text).upper()
    if not key:
        raise InputError("Enter the setup key from your service.")
    if not re.fullmatch(r"[A-Z2-7]+=*", key):
        raise InputError("A setup key uses letters A–Z and digits 2–7.")
    raw = key.rstrip("=")
    padded = raw + "=" * (-len(raw) % 8)
    try:
        data = base64.b32decode(padded)
    except (binascii.Error, ValueError):
        raise InputError("Check the length of the setup key.") from None
    if key not in (raw, padded) or base64.b32encode(data).decode("ascii") != padded:
        raise InputError("Check the last characters of the setup key.")
    if not 10 <= len(data) <= 256:
        raise InputError("Use a complete setup key of 16 to 410 Base32 characters.")
    return data


def validate_options(algorithm: str, digits: int, period: int) -> None:
    if algorithm not in ALGORITHMS:
        raise InputError("Choose SHA1, SHA256 or SHA512.")
    if type(digits) is not int or digits not in (6, 8):
        raise InputError("Use 6 or 8 digits.")
    if type(period) is not int or not 5 <= period <= 300:
        raise InputError("Set a refresh time from 5 to 300 seconds.")


def totp(key: bytes, timestamp: float, algorithm: str = "SHA1",
         digits: int = 6, period: int = 30) -> str:
    """RFC 6238 with epoch T0=0. Encode the counter as 8 big-endian bytes."""
    validate_options(algorithm, digits, period)
    if timestamp < 0:
        raise InputError("Check your computer clock.")
    counter = int(timestamp) // period
    digest = hmac.digest(key, counter.to_bytes(8, "big"), algorithm.lower())
    offset = digest[-1] & 0x0F
    number = int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF
    return str(number % (10 ** digits)).zfill(digits)


@dataclass(frozen=True)
class Account:
    service: str
    username: str
    secret: str = field(repr=False)
    algorithm: str = "SHA1"
    digits: int = 6
    period: int = 30

    def __post_init__(self):
        key = decode_key(self.secret)
        validate_options(self.algorithm, self.digits, self.period)
        object.__setattr__(self, "service", clean_label(self.service, "service name"))
        object.__setattr__(self, "username", clean_label(self.username, "username", False))
        object.__setattr__(self, "secret", base64.b32encode(key).decode("ascii").rstrip("="))

    def code(self, now: float | None = None) -> str:
        return totp(decode_key(self.secret), time.time() if now is None else now,
                    self.algorithm, self.digits, self.period)

    def remaining(self, now: float) -> int:
        return self.period - int(now) % self.period


def parse_uri(text: str) -> Account:
    """Parse a TOTP provisioning URI locally. Never fetch or open the URI."""
    text = text.strip()
    if len(text) > 4096 or any(ord(c) < 32 for c in text) or re.search(r"%(?![0-9a-fA-F]{2})", text):
        raise InputError("Check the format of the setup link.")
    try:
        uri = urlsplit(text)
        label = unquote(uri.path[1:], errors="strict").strip()
        pairs = parse_qsl(uri.query, keep_blank_values=True, strict_parsing=True,
                          max_num_fields=24, errors="strict")
    except (UnicodeError, ValueError):
        raise InputError("Check the format of the setup link.") from None
    finally:
        # urlsplit caches URLs, including the secret in a setup link.
        clear_cache()
    if uri.scheme != "otpauth" or uri.netloc.lower() != "totp" or uri.fragment:
        raise InputError("Use an otpauth://totp/ link. Counter-based codes aren’t supported.")
    if not uri.path.startswith("/") or not label or "/" in uri.path[1:]:
        raise InputError("The setup link needs an account label.")
    params = {}
    for k, v in pairs:
        k = k.lower()
        if k in params:
            raise InputError("There are duplicate settings in this link.")
        params[k] = v
    if "counter" in params or "encoder" in params:
        raise InputError("Use a standard time-based authenticator link.")
    if "secret" not in params:
        raise InputError("This link is missing its setup key.")
    prefix, separator, username = label.partition(":")
    issuer = params.get("issuer", "").strip()
    if separator:
        if issuer and prefix.strip() != issuer:
            raise InputError("The two service names in this link do not match.")
        issuer = issuer or prefix.strip()
    else:
        username = label
    if not issuer:
        issuer, username = username, ""
    algorithm = params.get("algorithm", "SHA1").upper()
    digits, period = params.get("digits", "6"), params.get("period", "30")
    if digits not in ("6", "8") or not re.fullmatch(r"[0-9]{1,3}", period):
        raise InputError("Check the digit count and refresh time in the link.")
    return Account(issuer, username, params["secret"], algorithm, int(digits), int(period))


def check_unique(accounts: list[Account], candidate: Account, skip: int | None = None) -> None:
    for index, account in enumerate(accounts):
        if index == skip:
            continue
        if hmac.compare_digest(account.secret, candidate.secret):
            raise InputError("That setup key is already in this vault.")
        if (account.service.casefold(), account.username.casefold()) == (
                candidate.service.casefold(), candidate.username.casefold()):
            raise InputError("That name is taken. Add a different username or service name.")
