#!/usr/bin/env python3
"""Publish Wordrise puzzle content under /content, one month ahead at a time.

The app reads https://wordrise.askarilabs.com/content/manifest.json and then
downloads content/v{N}/{file}, checking each file's sha256. This script writes a
new version when the files to publish change: every past month of the schedule,
the current month and `monthsAhead` months after it. Future months stay
encrypted in content-src/schedule.json.enc, so they can't be read early.

Inputs (content-src/):
  config.json           epoch, mode, minAppVersion, monthsAhead, keepVersions
  words_valid.txt, words_mid.txt, levels.json
  schedule.json.enc     the full schedule, `openssl enc -aes-256-cbc -pbkdf2`

Environment:
  SCHEDULE_KEY          the passphrase (a GitHub Actions secret)
  AS_OF                 optional YYYY-MM-DD, for testing

The output format matches the game repo's `puzzlegen export` exactly, so the
same files always get the same hashes. Standard library only, plus the
openssl command.

Exit status 0 with "unchanged" or "published vN" on stdout.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "content-src"
OUT = ROOT / "content"
WORD_FILES = ("words_valid.txt", "words_mid.txt")


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def add_months(ym: str, n: int) -> str:
    y, m = map(int, ym.split("-"))
    m += n
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


def decrypt_schedule() -> list[dict]:
    key = os.environ.get("SCHEDULE_KEY")
    if not key:
        sys.exit("SCHEDULE_KEY is not set")
    out = subprocess.run(
        ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
         "-in", str(SRC / "schedule.json.enc"), "-pass", "env:SCHEDULE_KEY"],
        check=True, capture_output=True,
    ).stdout
    return json.loads(out.decode("utf-8"))


def versions() -> list[int]:
    if not OUT.exists():
        return []
    return sorted(int(m[1]) for p in OUT.iterdir() if (m := re.fullmatch(r"v(\d+)", p.name)))


def main() -> None:
    cfg = json.loads((SRC / "config.json").read_text(encoding="utf-8"))
    today = date.fromisoformat(os.environ["AS_OF"]) if os.environ.get("AS_OF") else datetime.now(timezone.utc).date()
    epoch = date.fromisoformat(cfg["epoch"])
    horizon = add_months(max(today, epoch).isoformat()[:7], cfg["monthsAhead"])

    schedule = decrypt_schedule()
    months = sorted({p["date"][:7] for p in schedule if p["date"][:7] <= horizon})

    files: dict[str, bytes] = {}
    for f in (*WORD_FILES, "levels.json"):
        files[f] = (SRC / f).read_bytes()
    for m in months:
        files[f"schedule-{m}.json"] = dump([p for p in schedule if p["date"][:7] == m]).encode("utf-8")
    hashes = {name: sha256(data) for name, data in sorted(files.items())}

    vs = versions()
    prev = json.loads((OUT / f"v{vs[-1]}" / "manifest.json").read_text(encoding="utf-8")) if vs else None
    if prev and prev["files"] == hashes and prev["mode"] == cfg["mode"]:
        print("unchanged")
        return

    words_same = prev is not None and all(prev["files"].get(f) == hashes[f] for f in WORD_FILES)
    manifest = {
        "contentVersion": (vs[-1] + 1) if vs else 1,
        "wordsVersion": prev["wordsVersion"] if words_same else (prev["wordsVersion"] + 1 if prev else 1),
        "mode": cfg["mode"],
        "epoch": cfg["epoch"],
        "minAppVersion": cfg["minAppVersion"],
        "scheduleMonths": months,
        "files": hashes,
    }
    v = manifest["contentVersion"]
    staging = OUT / ".staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for name, data in files.items():
        (staging / name).write_bytes(data)
    (staging / "manifest.json").write_text(dump(manifest), encoding="utf-8")
    staging.rename(OUT / f"v{v}")
    shutil.copy(OUT / f"v{v}" / "manifest.json", OUT / "manifest.json")

    # Keep the latest few versions, so an app that read the previous manifest can
    # still finish downloading.
    for old in versions()[: -cfg["keepVersions"]]:
        shutil.rmtree(OUT / f"v{old}")
    print(f"published v{v} ({', '.join(months)})")


if __name__ == "__main__":
    main()
