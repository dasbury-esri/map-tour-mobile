"""Remember a sign-in between runs without storing the password.

After a username/password sign-in, the username and the token ArcGIS returned
(with its expiry) are saved to a per-user file readable only by its owner:
  Linux/macOS: $XDG_CONFIG_HOME/map-tour-mobile/signin.json (default ~/.config/...)
  Windows:     %APPDATA%\\map-tour-mobile\\signin.json
The password itself is never written anywhere. When the token has expired, the
password is asked for again, or read from `--password-command` /
ARCGIS_PASSWORD_COMMAND (for example a KeePassXC or secret-tool lookup).
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import time
from pathlib import Path


def store_path() -> Path:
    if os.name == "nt" and os.environ.get("APPDATA"):
        base = Path(os.environ["APPDATA"])
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "map-tour-mobile" / "signin.json"


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remembered(portal: str, path: Path | None = None) -> dict:
    """{'username', 'token', 'expires'} for this portal; the token only if still valid for 5+ minutes."""
    entry = dict(_load(path or store_path()).get(portal.rstrip("/"), {}))
    if entry.get("token") and entry.get("expires", 0) / 1000 < time.time() + 300:
        entry.pop("token", None)
    return entry


def remember(portal: str, username: str, token: str | None, expires_ms: int | None,
             path: Path | None = None) -> Path:
    path = path or store_path()
    data = _load(path)
    entry = {"username": username}
    if token and expires_ms:
        entry.update(token=token, expires=expires_ms)
    data[portal.rstrip("/")] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def forget(portal: str | None = None, path: Path | None = None) -> bool:
    """Forget one portal's sign-in (or all, with portal=None). True if anything was removed."""
    path = path or store_path()
    if not path.exists():
        return False
    if portal is None:
        path.unlink()
        return True
    data = _load(path)
    if data.pop(portal.rstrip("/"), None) is None:
        return False
    remember_all(data, path)
    return True


def remember_all(data: dict, path: Path) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def password_from_command(command: str) -> str:
    """Run a command and use the first line of its output as the password."""
    res = subprocess.run(shlex.split(command), capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise OSError(f"password command failed (exit {res.returncode}): {res.stderr.strip()[:200]}")
    pw = res.stdout.splitlines()[0] if res.stdout else ""
    if not pw:
        raise OSError("password command printed nothing")
    return pw
