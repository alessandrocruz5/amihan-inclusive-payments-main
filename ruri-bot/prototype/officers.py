"""Loan officer accounts for the officer screens (ADR 0003).

Each officer has a username and a password. The password is never stored: only a scrypt hash
(salted, from the standard library) is kept. Accounts live in the `officers` table in Postgres
when DATABASE_URL is set (see migrations/0003_officers.sql), otherwise in a JSON file under
OFFICERS_FILE (default CASE_STORE_DIR/officers.json) for local runs. On Vercel without a database
there is no account store, so no officer can sign in (fail closed).

Add, disable, enable and list accounts from the command line:

    python officers.py add <username>        # asks for the password (or set OFFICER_PASSWORD)
    python officers.py passwd <username>     # sets a new password the same way
    python officers.py disable <username>
    python officers.py enable <username>
    python officers.py list

A disabled officer cannot sign in, and an existing session stops working on the next request.
"""
from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple, Optional

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 1
USERNAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,39}")
MIN_PASSWORD = 12


class Officer(NamedTuple):
    username: str
    password_hash: str
    disabled: bool


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: Optional[str]) -> bool:
    """Constant-time check. With no stored hash (unknown user) it still does the work, so the
    response time does not reveal whether a username exists."""
    if not stored:
        hashlib.scrypt(password.encode(), salt=b"\0" * 16, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
        return False
    try:
        _, n, r, p, salt_b64, digest_b64 = stored.split("$")
        salt, want = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
        got = hashlib.scrypt(password.encode(), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(want))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, want)


def check_new_account(username: str, password: str) -> None:
    if not USERNAME_RE.fullmatch(username):
        raise ValueError("username: 3 to 40 characters, lower case letters, digits, '.', '_' or '-'")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"password: at least {MIN_PASSWORD} characters")


class FileOfficerStore:
    def __init__(self, path: Path | str):
        self.path = Path(path)

    def _load(self) -> dict:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(self.path)

    def get(self, username: str) -> Optional[Officer]:
        row = self._load().get(username)
        return Officer(username, row["password_hash"], row["disabled"]) if row else None

    def add(self, username: str, password_hash: str) -> None:
        data = self._load()
        if username in data:
            raise KeyError(f"officer '{username}' already exists")
        data[username] = {"password_hash": password_hash, "disabled": False}
        self._save(data)

    def set_disabled(self, username: str, disabled: bool) -> None:
        data = self._load()
        if username not in data:
            raise KeyError(f"no officer '{username}'")
        data[username]["disabled"] = disabled
        self._save(data)

    def set_password(self, username: str, password_hash: str) -> None:
        data = self._load()
        if username not in data:
            raise KeyError(f"no officer '{username}'")
        data[username]["password_hash"] = password_hash
        self._save(data)

    def list(self) -> list[Officer]:
        return [Officer(u, r["password_hash"], r["disabled"]) for u, r in sorted(self._load().items())]


class PostgresOfficerStore:
    def __init__(self, url: str):
        self.url = url

    def _conn(self):
        import psycopg
        return psycopg.connect(self.url, connect_timeout=15)

    def get(self, username: str) -> Optional[Officer]:
        with self._conn() as c:
            row = c.execute("SELECT username, password_hash, disabled FROM officers WHERE username = %s",
                            (username,)).fetchone()
        return Officer(*row) if row else None

    def add(self, username: str, password_hash: str) -> None:
        import psycopg
        try:
            with self._conn() as c:
                c.execute("INSERT INTO officers (username, password_hash) VALUES (%s, %s)",
                          (username, password_hash))
        except psycopg.errors.UniqueViolation:
            raise KeyError(f"officer '{username}' already exists") from None

    def set_disabled(self, username: str, disabled: bool) -> None:
        with self._conn() as c:
            cur = c.execute("UPDATE officers SET disabled = %s WHERE username = %s", (disabled, username))
            if cur.rowcount == 0:
                raise KeyError(f"no officer '{username}'")

    def set_password(self, username: str, password_hash: str) -> None:
        with self._conn() as c:
            cur = c.execute("UPDATE officers SET password_hash = %s WHERE username = %s", (password_hash, username))
            if cur.rowcount == 0:
                raise KeyError(f"no officer '{username}'")

    def list(self) -> list[Officer]:
        with self._conn() as c:
            rows = c.execute("SELECT username, password_hash, disabled FROM officers ORDER BY username").fetchall()
        return [Officer(*r) for r in rows]


def from_env():
    """The officer store for this process, or None when there is none (fail closed).
    OFFICERS_FILE, when set off Vercel, is a local-only override that picks the file store."""
    local_file = os.environ.get("OFFICERS_FILE")
    if local_file and not os.environ.get("VERCEL_ENV"):
        return FileOfficerStore(local_file)
    url = os.environ.get("DATABASE_URL")
    if url:
        return PostgresOfficerStore(url)
    if os.environ.get("VERCEL_ENV"):
        return None
    default = Path(os.environ.get("CASE_STORE_DIR") or Path(__file__).parent / ".case_store") / "officers.json"
    return FileOfficerStore(os.environ.get("OFFICERS_FILE") or default)


def main(argv: list[str]) -> int:
    needs_name = ("add", "passwd", "disable", "enable")
    if not argv or argv[0] not in (*needs_name, "list") or (argv[0] in needs_name and len(argv) < 2):
        print(__doc__)
        return 2
    store = from_env()
    if store is None:
        print("No officer store: set DATABASE_URL (or run locally without VERCEL_ENV).", file=sys.stderr)
        return 1
    cmd = argv[0]
    try:
        if cmd == "add":
            username = argv[1]
            password = os.environ.get("OFFICER_PASSWORD") or getpass.getpass(f"Password for {username}: ")
            check_new_account(username, password)
            store.add(username, hash_password(password))
            print(f"added officer '{username}'")
        elif cmd == "passwd":
            username = argv[1]
            password = os.environ.get("OFFICER_PASSWORD") or getpass.getpass(f"New password for {username}: ")
            check_new_account(username, password)
            store.set_password(username, hash_password(password))
            print(f"changed the password of officer '{username}'")
        elif cmd in ("disable", "enable"):
            store.set_disabled(argv[1], cmd == "disable")
            print(f"{cmd}d officer '{argv[1]}'")
        else:
            for o in store.list():
                print(f"{o.username}\t{'disabled' if o.disabled else 'active'}")
    except (KeyError, ValueError) as e:
        print(str(e.args[0] if isinstance(e, KeyError) else e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
