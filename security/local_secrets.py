"""Local secret-key handling for the Flask session cookie."""
from __future__ import annotations

import os
import secrets
from pathlib import Path


def load_or_create_secret_key(path: str | Path, env_value: str | None = None) -> str:
    """Prefer an explicit environment secret; otherwise persist a random local key."""
    configured = (env_value or "").strip()
    if configured:
        return configured

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        existing = destination.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    except FileNotFoundError:
        pass

    generated = secrets.token_hex(32)
    try:
        with destination.open("x", encoding="utf-8") as secret_file:
            secret_file.write(generated)
    except FileExistsError:
        # Another app process created the key at the same time, or left an empty file.
        existing = destination.read_text(encoding="utf-8").strip()
        if existing:
            return existing
        destination.write_text(generated, encoding="utf-8")
    try:
        os.chmod(destination, 0o600)
    except OSError:
        # Some platforms do not expose POSIX permission semantics.
        pass
    return generated
