"""Create .env from .env.example and fill every empty *_API_KEY with a new random key.

Existing values are never overwritten, so it is safe to run again after .env.example
gains new variables (they are appended). Keys are written to .env only, never printed.
ANTHROPIC_API_KEY and ServiceNow passwords are left for you to fill in.
"""

from __future__ import annotations

import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINE = re.compile(r"^([A-Z][A-Z0-9_]*)=(.*)$")
NOT_GENERATED = {"ANTHROPIC_API_KEY"}


def main() -> int:
    example = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    env_path = ROOT / ".env"
    existing = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    present = {m.group(1): m.group(2) for m in map(LINE.match, existing) if m}

    out = list(existing) if existing else []
    generated, added = [], []
    if existing:
        # Fill empty keys already in .env, then append variables it does not have yet.
        for i, line in enumerate(out):
            m = LINE.match(line)
            if m and m.group(1).endswith("_API_KEY") and m.group(1) not in NOT_GENERATED and not m.group(2):
                out[i] = f"{m.group(1)}={secrets.token_urlsafe(32)}"
                generated.append(m.group(1))
        missing = [line for line in example if (m := LINE.match(line)) and m.group(1) not in present]
        if missing:
            out.append("")
            out.append("# Added by scripts/init_env.py from .env.example")
        for line in missing:
            name, value = LINE.match(line).groups()  # type: ignore[union-attr]
            if name.endswith("_API_KEY") and name not in NOT_GENERATED and not value:
                line = f"{name}={secrets.token_urlsafe(32)}"
                generated.append(name)
            out.append(line)
            added.append(name)
    else:
        for line in example:
            m = LINE.match(line)
            if m and m.group(1).endswith("_API_KEY") and m.group(1) not in NOT_GENERATED and not m.group(2):
                line = f"{m.group(1)}={secrets.token_urlsafe(32)}"
                generated.append(m.group(1))
            out.append(line)

    env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{'Updated' if existing else 'Created'} {env_path.relative_to(ROOT)}")
    if added:
        print("Added variables:", ", ".join(added))
    if generated:
        print("Generated keys (values are in .env):", ", ".join(generated))
    print("Still to fill in yourself: SERVICENOW_* settings and passwords; ANTHROPIC_API_KEY (optional).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
