"""CH10: a sandbox for generated code. Linux namespaces (user + mount + network), no Docker needed.

Environment check (2026-12-06): no Docker, Podman or bubblewrap, no sudo; `unshare` works unprivileged. Containers are
built on these same kernel namespaces. Inside the sandbox:
  - network namespace with only a downed loopback: no internet, no localhost services
  - /home, /root, /tmp and /mnt (Windows drives in WSL) replaced by empty tmpfs: the user's files and .env are unreachable
  - exactly one mounted working directory, /mnt/work (read-write), the only place code can see our files
  - system python with -I (isolated: no user site, no env vars), CPU and memory limits, wall-clock timeout
This is a deviation from "container or microVM": it isolates the network and filesystem, not the kernel.
"""

import os
import shutil
import subprocess
import uuid
from pathlib import Path

SETUP = r"""
set -e
mount -t tmpfs tmpfs /mnt
mkdir -p /mnt/work
mount --bind "$SANDBOX_WORK" /mnt/work
mount -t tmpfs tmpfs /home
mount -t tmpfs tmpfs /tmp
[ -d /root ] && mount -t tmpfs tmpfs /root || true
cd /mnt/work
ulimit -t "$SANDBOX_CPU"
ulimit -v 1048576
exec env -i PATH=/usr/bin:/bin HOME=/mnt/work LANG=C.UTF-8 /usr/bin/python3 -I "$@"
"""


class Sandbox:
    def __init__(self, work_dir="sandbox/work", timeout=20, cpu_seconds=10, max_output=6000):
        self.work = Path(work_dir).resolve()
        self.timeout, self.cpu_seconds, self.max_output = timeout, cpu_seconds, max_output

    @staticmethod
    def available() -> bool:
        return shutil.which("unshare") is not None and Path("/usr/bin/python3").exists()

    def put(self, source, name=None):
        """Copy a file into the work dir (a copy, so originals such as seed data can't be modified)."""
        self.work.mkdir(parents=True, exist_ok=True)
        target = self.work / (name or Path(source).name)
        shutil.copyfile(source, target)
        return target.name

    def run(self, code=None, script=None, args=()):
        self.work.mkdir(parents=True, exist_ok=True)
        if code is not None:
            script = f"_run_{uuid.uuid4().hex[:8]}.py"
            (self.work / script).write_text(code, encoding="utf-8")
        if not script or "/" in script or script.startswith("."):
            raise ValueError("INVALID_SCRIPT: give a file name inside the work directory")
        command = ["unshare", "--user", "--map-root-user", "--mount", "--net", "--fork",
                   "sh", "-c", SETUP, "sandbox", script, *[str(a) for a in args]]
        env = dict(PATH="/usr/bin:/bin", SANDBOX_WORK=str(self.work), SANDBOX_CPU=str(self.cpu_seconds))
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=self.timeout, env=env)
            result = dict(exit_code=proc.returncode, stdout=proc.stdout[-self.max_output:],
                          stderr=proc.stderr[-2000:], timed_out=False)
        except subprocess.TimeoutExpired as error:
            result = dict(exit_code=None, stdout=(error.stdout or b"")[-self.max_output:].decode(errors="replace")
                          if isinstance(error.stdout, bytes) else str(error.stdout or "")[-self.max_output:],
                          stderr="TIMEOUT", timed_out=True)
        finally:
            if code is not None:
                (self.work / script).unlink(missing_ok=True)
        result["files_in_work_dir"] = sorted(p.name for p in self.work.iterdir())[:50]
        return result


def clear(work_dir="sandbox/work"):
    path = Path(work_dir)
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)
    return os.fspath(path)
