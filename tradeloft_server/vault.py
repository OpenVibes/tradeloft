"""Data providers' API keys: encrypted with a key file in the data folder, never shown again, kept out of errors."""

from __future__ import annotations

import os
import re
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

MASK = "•••"
_FIELD = re.compile(r"(?i)([?&](?:api_?key|apikey|token|access_token|api_token|key|appid)=)[^&\s\"']+")
_BEARER = re.compile(r"(?i)(bearer\s+)[\w.\-]{8,}")


class Vault:
    def __init__(self, data: Path) -> None:
        p = data / "secret.key"
        try:
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as f:
                f.write(Fernet.generate_key())
        self._f = Fernet(p.read_bytes().strip())

    def lock(self, value: str) -> str:
        return self._f.encrypt(value.encode()).decode()

    def open(self, value: str | None) -> str:
        if not value:
            return ""
        try:
            return self._f.decrypt(value.encode()).decode()
        except InvalidToken:
            return ""


def scrub(text: str, *secrets: str) -> str:
    for s in secrets:
        if s and len(s) > 5:
            text = text.replace(s, MASK)
    return _BEARER.sub(r"\1" + MASK, _FIELD.sub(r"\1" + MASK, text))
