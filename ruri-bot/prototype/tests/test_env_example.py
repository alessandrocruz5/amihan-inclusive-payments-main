"""Every environment variable the code reads is listed, by name and without a value, in .env.example."""
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
READS = [
    r"""environ(?:\.get)?\s*[\[(]\s*["']([A-Z][A-Z0-9_]+)["']""",
    r"""getenv\(\s*["']([A-Z][A-Z0-9_]+)["']""",
    r"""_int_env\(\s*["']([A-Z][A-Z0-9_]+)["']""",
    r"""^[A-Z_]*_ENV\s*=\s*["']([A-Z][A-Z0-9_]+)["']""",
]


def names_read_by_code():
    found = set()
    for path in [*BASE.glob("*.py"), BASE / "tests" / "conftest.py"]:
        text = path.read_text()
        for pat in READS:
            found.update(re.findall(pat, text, re.M))
    return found


def example():
    lines = (BASE / ".env.example").read_text().splitlines()
    return [ln for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]


def test_every_env_var_is_listed():
    listed = {ln.split("=", 1)[0].strip() for ln in example()}
    found = names_read_by_code()
    assert {"ANTHROPIC_API_KEY", "DATABASE_URL", "IP_HASH_SALT", "LIVE_CAP_DAILY"} <= found  # the scan works
    assert found - listed == set()


def test_env_example_has_no_values():
    assert [ln for ln in example() if not re.fullmatch(r"[A-Z][A-Z0-9_]*=", ln.strip())] == []
