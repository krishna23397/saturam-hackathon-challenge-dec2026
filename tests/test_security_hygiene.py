"""Security hygiene of the repository itself: no secrets, keys or private data are tracked by git.

Runs in CI on every push (desk-eval.yml). Skipped where there is no git checkout (for example a release folder).
"""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_PATHS = re.compile(r"(^|/)(\.env(\..+)?|id_rsa|id_ed25519|.*\.pem|.*\.pfx|.*\.key)$|^(bursar|memory)/")
SECRET_PATTERNS = [
    re.compile(r"AZURE_OPENAI_API_KEY\s*=\s*['\"]?[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"\bsk-[A-Za-z0-9]{32,}"),
    re.compile(r"(?i)\b(api[_-]?key|secret|password)['\"]?\s*[:=]\s*['\"][A-Za-z0-9_\-]{24,}['\"]"),
]
ALLOWED_ENV_TEMPLATES = {".env.example", ".env.sample"}


def tracked_files():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return [p for p in out.stdout.decode("utf-8", "replace").split("\0") if p]


class RepositoryHygiene(unittest.TestCase):
    def setUp(self):
        self.files = tracked_files()
        if self.files is None:
            self.skipTest("not a git checkout")

    def test_no_secret_or_private_files_are_tracked(self):
        bad = [p for p in self.files if FORBIDDEN_PATHS.search(p) and Path(p).name not in ALLOWED_ENV_TEMPLATES]
        self.assertEqual(bad, [])

    def test_no_secret_values_in_tracked_text(self):
        hits = []
        for rel in self.files:
            path = ROOT / rel
            if not path.is_file() or path.stat().st_size > 2_000_000:
                continue
            try:
                text = path.read_text("utf-8")
            except (UnicodeDecodeError, OSError):
                continue  # binary file
            hits += [f"{rel}: {p.pattern[:30]}" for p in SECRET_PATTERNS if p.search(text)]  # never the value
        self.assertEqual(hits, [])

    def test_env_file_is_gitignored(self):
        result = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=ROOT, timeout=30)
        self.assertEqual(result.returncode, 0, ".env must be listed in .gitignore")


if __name__ == "__main__":
    unittest.main()