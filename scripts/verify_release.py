"""Non-destructive release verification script for VoiceFlow AI.

Checks:
1. Required repository files and safe `.env.example` defaults (no live outreach).
2. Optional live HTTP probe against a running backend (`/health`, `/ready`,
   `/api/v1/settings/status`) when `--check-server` is passed.

Usage:
    python scripts/verify_release.py
    python scripts/verify_release.py --check-server http://localhost:8000
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

REQUIRED_FILES = (
    "README.md",
    "CHANGELOG.md",
    "SECURITY.md",
    ".env.example",
    ".gitignore",
    ".dockerignore",
    "docker-compose.yml",
    ".github/workflows/ci.yml",
    "backend/pyproject.toml",
    "backend/uv.lock",
    "backend/Dockerfile",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/Dockerfile",
)


def check_repo_files(root: Path) -> list[str]:
    missing = [rel for rel in REQUIRED_FILES if not (root / rel).is_file()]
    return missing


def check_env_example_safety(root: Path) -> list[str]:
    env_path = root / ".env.example"
    if not env_path.is_file():
        return ["Missing .env.example"]
    content = env_path.read_text(encoding="utf-8")
    issues: list[str] = []
    for required_safe in (
        "DEMO_MODE=true",
        "LIVE_OUTREACH_ENABLED=false",
        "TELEPHONY_PROVIDER=mock",
        "LLM_PROVIDER=mock",
        "CRM_PROVIDER=mock",
    ):
        if required_safe not in content:
            issues.append(f".env.example is missing safe default: {required_safe}")
    return issues


def check_server(base_url: str) -> list[str]:
    base = base_url.rstrip("/")
    issues: list[str] = []
    for path in ("/health", "/ready", "/api/v1/settings/status"):
        url = f"{base}{path}"
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                print(f"  [OK] {path} -> HTTP {resp.status}: {data}")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            issues.append(f"Failed probing {url}: {exc}")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify VoiceFlow AI release readiness.")
    parser.add_argument(
        "--check-server",
        default=None,
        help="Optional backend URL to probe (e.g. http://localhost:8000).",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    errors: list[str] = []

    missing = check_repo_files(root)
    if missing:
        errors.extend(f"Missing required file: {m}" for m in missing)
    else:
        print(f"[OK] All {len(REQUIRED_FILES)} required repository files present.")

    env_issues = check_env_example_safety(root)
    if env_issues:
        errors.extend(env_issues)
    else:
        print("[OK] .env.example safe demo defaults verified.")

    if args.check_server:
        print(f"Probing running backend at {args.check_server} ...")
        errors.extend(check_server(args.check_server))

    if errors:
        print("\nVerification FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("\nRelease preflight PASSED (non-destructive check).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
