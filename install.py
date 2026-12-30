"""Install or remove the Codex Jev Advisor for the current user."""

import argparse
import getpass
import json
import os
import shlex
import sys
import tempfile
from pathlib import Path

if sys.version_info < (3, 9) or os.name != "posix":
    raise SystemExit("Use Python 3.9 or later on macOS.")

import jev_advisor as advisor

ROOT = advisor.HOME
FOLDER = ROOT / "hooks"
CONFIG = ROOT / "hooks.json"
SCRIPT = FOLDER / "jev_advisor.py"
SOURCE = Path(__file__).resolve().with_name("jev_advisor.py")
KEY = advisor.KEY_FILE
EVENT = "UserPromptSubmit"


def atomic(path, blob):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(blob)
            f.flush()
            os.fchmod(f.fileno(), 0o600)
            os.replace(temp, path)
        finally:
            if temp.exists():
                temp.unlink()


def command():
    return shlex.join([sys.executable, "-I", "-B", str(SCRIPT)])


def read_config():
    raw = CONFIG.read_bytes() if CONFIG.exists() else None
    try:
        data = json.loads(raw) if raw is not None else {}
        groups = data.setdefault("hooks", {}).setdefault(EVENT, [])
        if not isinstance(groups, list):
            raise ValueError
        for group in groups:
            if not isinstance(group["hooks"], list) or not all(
                isinstance(h, dict) for h in group["hooks"]
            ):
                raise ValueError
    except (ValueError, AttributeError, KeyError, TypeError):
        raise SystemExit("Unexpected hooks.json format. No changes made.")
    return raw, data, groups


def owned(group):
    if set(group) != {"hooks"} or len(group["hooks"]) != 1:
        return False
    cmd = group["hooks"][0]
    return cmd == {"type": "command", "command": command(), "timeout": 4}


def save_config(raw, data):
    current = CONFIG.read_bytes() if CONFIG.exists() else None
    if current != raw:
        raise SystemExit("hooks.json changed during setup. Please try again.")
    atomic(CONFIG, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode())


def prompt_key():
    if not sys.stdin.isatty():
        raise SystemExit("Run this in an interactive Terminal window.")
    print("TypeSafe is a separate paid service. The key will be stored in a private local file.")
    value = getpass.getpass(
        "Paste your TypeSafe API key and press Return (input is hidden): "
    ).strip()
    if not 8 <= len(value) <= 512 or not value.isascii() or not value.isprintable() or " " in value:
        raise SystemExit("No valid key entered. Setup stopped.")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--uninstall", action="store_true", help="Remove the advisor and its local data"
    )
    actions.add_argument(
        "--check", action="store_true", help="Make one paid test request to TypeSafe"
    )
    actions.add_argument("--new-key", action="store_true", help="Replace the stored TypeSafe key")
    args = parser.parse_args()
    if ROOT.is_relative_to(SOURCE.parent):
        raise SystemExit("Use a Codex home folder outside this download.")
    for path in (FOLDER, CONFIG, SCRIPT, KEY, advisor.STATE, advisor.PENDING):
        if path.is_symlink():
            raise SystemExit("Unexpected symbolic link. No changes made.")
    if args.check:
        try:
            advisor.judge(advisor.profile("Sort 100 items"))
        except Exception:
            raise SystemExit("Could not reach Jev. Check the network, key and TypeSafe balance.")
        print(
            "Jev answered the test request. Use --status after a Codex message to check the hook."
        )
        return
    raw, data, groups = read_config()
    matches = [g for g in groups if owned(g)]
    other = [
        h
        for g in groups
        if not owned(g)
        for h in g["hooks"]
        if "jev_advisor.py" in str(h.get("command", ""))
    ]
    if (
        other
        or len(matches) > 1
        or (SCRIPT.exists() and (not matches or SCRIPT.read_bytes() != SOURCE.read_bytes()))
    ):
        raise SystemExit(
            "Found a different advisor installation. Use its original folder and Python to uninstall it first."
        )
    if args.uninstall:
        if not matches:
            raise SystemExit("This copy is not installed. Nothing was removed.")
        groups.remove(matches[0])
        if not groups:
            del data["hooks"][EVENT]
        save_config(raw, data)
        for path in (SCRIPT, KEY, advisor.STATE, advisor.PENDING):
            path.unlink(missing_ok=True)
        print(
            "Advisor removed. Restart Codex. Environment variables and TypeSafe account are unchanged."
        )
        return
    if KEY.exists() and not matches:
        raise SystemExit("Found an existing key file. No changes made.")
    if args.new_key and os.environ.get("TYPESAFE_API_KEY"):
        raise SystemExit("Update your TYPESAFE_API_KEY environment variable instead.")
    if args.new_key or not advisor.key():
        value = prompt_key()
    else:
        value = None
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    if value:
        atomic(KEY, (value + "\n").encode())
    if not SCRIPT.exists():
        atomic(SCRIPT, SOURCE.read_bytes())
    if not matches:
        groups.append({"hooks": [{"type": "command", "command": command(), "timeout": 4}]})
        save_config(raw, data)
    if os.getenv("TYPESAFE_API_KEY"):
        print("Using TYPESAFE_API_KEY. Make sure Codex also has this environment variable.")
    print("Installed. Restart Codex, then review and trust jev_advisor.py in Settings > Hooks.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Setup canceled.")
    except OSError as e:
        raise SystemExit(
            "Setup stopped. Check access to your Codex folder. " + str(e.strerror or "")
        )
