"""Offline checks with synthetic tasks and a temporary Codex home."""

import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import jev_advisor as a

ROOT = Path(__file__).resolve().parent
BATCH = "Extract 250 receipts into a CSV"
AUDIT = "Audit authentication across the frontend and backend"
CAT = {m: set(a.LEVELS) for m in a.MODELS.values()}
SID = "1" * 36
TID = "2" * 36
ORIGINAL_JUDGE = a.judge


def rating(info):
    serious = info["serious"]
    level = "high" if serious else "medium"
    return {
        "model": {"choice": "Astra" if serious else "Luna", "confidence": 0.99},
        "effort": {
            "choice": level,
            "confidence": 0.96,
            "probabilities": {k: 0.96 if k == level else 0.01 for k in a.LEVELS},
        },
    }


class Checks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        (home / "sessions").mkdir()
        self.judge = Mock(side_effect=rating)
        m = patch.multiple(
            a,
            HOME=home,
            STATE=home / "state",
            PENDING=home / "pending",
            KEY_FILE=home / "key",
            judge=self.judge,
            catalog=lambda: CAT,
        )
        m.start()
        self.addCleanup(m.stop)
        self.path = home / "sessions" / ("rollout-" + SID + ".jsonl")
        self.ev = {
            "prompt": BATCH,
            "model": a.MODELS["Astra"],
            "transcript_path": str(self.path),
            "session_id": SID,
            "turn_id": TID,
            "hook_event_name": "UserPromptSubmit",
        }
        self.turn()

    def turn(self, model="Astra", level="max", trigger="composer", history=False):
        self.ev["model"] = a.MODELS[model]
        records = [
            {
                "type": "event_msg",
                "payload": {
                    "type": "task_started",
                    "turn_id": TID,
                    "turn_attribution": {"turn_trigger": trigger},
                },
            },
            {
                "type": "turn_context",
                "payload": {"turn_id": TID, "model": self.ev["model"], "effort": level},
            },
        ]
        if history:
            records.insert(0, {"type": "token_usage_record", "payload": {}})
        self.path.write_text("".join(json.dumps(d) + "\n" for d in records))

    def send(self, prompt):
        return a.handle(dict(self.ev, prompt=prompt))

    def test_model_and_effort(self):
        self.assertIn("Luna · Medium", self.send(BATCH)["reason"])
        self.turn("Sol", "low", history=True)
        self.assertIn("Astra · High", self.send(AUDIT)["reason"])

    def test_effort_only(self):
        self.turn("Astra", "low")
        self.assertIn("Astra · High", self.send(AUDIT)["reason"])

    def test_model_only(self):
        self.turn("Sol", "high")
        self.assertIn("Astra · High", self.send(AUDIT)["reason"])

    def test_existing_chat(self):
        self.turn(history=True)
        self.assertIn("Luna · Medium", self.send(BATCH)["reason"])
        self.assertIn("Astra · Medium", self.send(BATCH + " as before")["reason"])

    def test_quiet(self):
        self.assertIsNone(self.send("Correct a typo"))
        self.turn("Astra", "high")
        self.assertIsNone(self.send(AUDIT))
        self.turn("Astra", "persistent")
        self.assertIsNone(self.send(BATCH))

    def test_skip(self):
        self.assertIsNone(self.send(BATCH + " skip Jev"))
        self.assertIsNone(self.send(BATCH + " use Astra"))
        self.judge.assert_not_called()

    def test_catalog(self):
        with patch.object(a, "catalog", return_value={}):
            self.assertIsNone(self.send(BATCH))

    def test_stale(self):
        self.assertIsNone(a.handle(dict(self.ev, turn_id="4" * 36)))
        self.assertIsNone(a.handle(dict(self.ev, transcript_path=None)))
        self.judge.assert_not_called()

    def test_long_active_turn(self):
        with self.path.open("a") as f:
            f.write("x" * 3000000 + "\n")
        self.assertIn("Luna", self.send(BATCH)["reason"])

    def test_automated_triggers(self):
        for kind in ("automation_heartbeat_scheduled", "app_tool_send_message", "exec", "subagent"):
            self.turn(trigger=kind)
            self.assertIsNone(self.send(BATCH))
        self.judge.assert_not_called()

    def test_resume_once(self):
        msg = BATCH + '\n  <sample> "quoted" 🌙\n'
        self.assertIn("Jev continue", self.send(msg)["reason"])
        self.assertFalse(a.PENDING.stat().st_mode & 0o077)
        self.assertNotIn("quoted", a.STATE.read_text())
        self.turn("Luna", "medium")
        context = self.send("JEV CONTINUE")["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(json.loads(context.split("\n")[-1]), {"role": "user", "content": msg})
        self.assertNotIn("quoted", a.PENDING.read_text())
        self.assertEqual(self.send("Jev continue")["decision"], "block")
        self.assertEqual(self.judge.call_count, 1)

    def test_expired_and_different_chat(self):
        self.send(BATCH)
        self.assertIsNone(a.pending("3" * 36))
        with patch.object(a.time, "time", return_value=a.time.time() + 1801):
            self.assertIn("No paused", self.send("Jev continue")["reason"])
        self.assertEqual(json.loads(a.PENDING.read_text()), {})

    def test_new_prompt_cancels_pause(self):
        self.send(BATCH)
        self.send("Why?")
        self.assertIn("No paused", self.send("Jev continue")["reason"])

    def test_repeated_prompt(self):
        self.send(BATCH)
        self.assertIsNone(self.send(BATCH))
        self.assertEqual(self.judge.call_count, 1)
        self.assertIsNotNone(self.send(BATCH))

    def test_long_or_image(self):
        for msg in (BATCH + " " + "z" * 6000, BATCH + " <image>example</image>"):
            self.assertNotIn("Jev continue", self.send(msg)["reason"])
            self.assertNotIn("receipts", a.PENDING.read_text())
            self.assertIsNone(self.send(msg))

    def test_unavailable(self):
        self.judge.side_effect = TimeoutError()
        self.assertIsNone(self.send(BATCH))
        self.assertEqual(json.loads(a.STATE.read_text())["unavailable"], 1)

    def test_no_prompt_text_to_jev(self):
        http = Mock()
        http.getresponse().status = 503
        with (
            patch.object(a, "judge", ORIGINAL_JUDGE),
            patch.object(a, "key", return_value="example-value"),
            patch.object(a.http.client, "HTTPSConnection", return_value=http),
        ):
            self.send(BATCH + " for Rainbow Bakery in example.csv")
        sent = json.loads(http.request.call_args.args[2])
        self.assertEqual(sent["state"], a.profile(BATCH)["state"])
        for value in ("Rainbow", "Bakery", "example.csv", "example-value", SID):
            self.assertNotIn(value, json.dumps(sent))


class Installation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "Test user's home"
        self.home.mkdir()
        self.config = self.home / "hooks.json"
        self.script = self.home / "hooks" / "jev_advisor.py"

    def setup_command(self, *args, ok=True):
        env = {
            "CODEX_HOME": str(self.home),
            "TYPESAFE_API_KEY": "unused-test-value",
            "PATH": os.defpath,
        }
        p = subprocess.run(
            [sys.executable, "-B", str(ROOT / "install.py"), *args], capture_output=True, env=env
        )
        self.assertEqual(p.returncode == 0, ok, p.stderr)

    def test_preserves_hooks_and_reinstall(self):
        before = {
            "hooks": {
                "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "echo example"}]}]
            }
        }
        self.config.write_text(json.dumps(before))
        self.setup_command()
        self.setup_command()
        hooks = json.loads(self.config.read_text())["hooks"]["UserPromptSubmit"]
        self.assertEqual(len(hooks), 2)
        self.assertNotIn("unused-test-value", self.config.read_text())
        command = shlex.split(hooks[1]["hooks"][0]["command"])
        self.assertEqual(Path(command[-1]), self.script.resolve())
        self.assertIn(b"Jev continue", subprocess.check_output(command + ["--demo"]))
        self.setup_command("--uninstall")
        self.assertEqual(json.loads(self.config.read_text()), before)
        self.assertFalse(self.script.exists())

    def test_invalid_config(self):
        self.config.write_text("invalid")
        self.setup_command(ok=False)
        self.assertEqual(self.config.read_text(), "invalid")
        self.assertFalse(self.script.exists())

    def test_protect_other_script(self):
        self.script.parent.mkdir()
        self.script.write_text("example")
        self.setup_command(ok=False)
        self.setup_command("--uninstall", ok=False)
        self.assertEqual(self.script.read_text(), "example")


if __name__ == "__main__":
    unittest.main()
