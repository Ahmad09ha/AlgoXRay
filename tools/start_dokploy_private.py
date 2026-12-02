"""Fail-closed preflight for a trusted, SSH-only demo on a dedicated Linux VPS."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOCKET = "unix:///run/algoxray-worker.sock"
PROBE = """from pathlib import Path
p = Path('/sys/fs/cgroup')
for name in ('memory.max', 'memory.swap.max', 'cpu.max', 'pids.max'):
    print((p / name).read_text().strip())
"""


def validate_daemon(info):
    if not any("name=rootless" == str(option).split(",")[0] for option in (info.get("SecurityOptions") or [])):
        raise ValueError("Dedicated worker Docker daemon must be rootless")
    if str(info.get("CgroupVersion")) != "2" or info.get("CgroupDriver") != "systemd":
        raise ValueError("Worker requires cgroup v2 with systemd")


def validate_probe(result):
    if result.get("status") != "ok" or result.get("cleanup_confirmed") is not True:
        raise ValueError("Rootless worker execution or cleanup failed")
    lines = result.get("stdout", "").splitlines()
    if len(lines) != 4:
        raise ValueError("Worker resource-limit probe failed")
    memory, swap, cpu, pids = lines
    quota, period = cpu.split()
    if int(memory) != 128 * 1024 * 1024 or int(swap) != 0 or int(pids) != 32:
        raise ValueError("Worker memory, swap or process limits are not enforced")
    if int(period) <= 0 or int(quota) * 2 != int(period):
        raise ValueError("Worker CPU limit is not enforced")


def main():
    from algoxray.v4_isolation import execute_stdio

    if os.environ.get("DOCKER_HOST") != SOCKET:
        raise ValueError("Use only the dedicated rootless worker socket")
    if os.environ.get("ALGOXRAY_CUSTOM_CODE") != "1":
        raise ValueError("Private trusted-code mode must be explicitly configured")
    image = os.environ.get("ALGOXRAY_V4_IMAGE", "")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("Set the explicitly pinned rootless worker image ID")
    info = json.loads(subprocess.check_output(
        ["docker", "info", "--format", "{{json .}}"], text=True, timeout=30
    ))
    validate_daemon(info)
    subprocess.run(["docker", "image", "inspect", image], check=True,
                   stdout=subprocess.DEVNULL, timeout=30)
    validate_probe(execute_stdio(PROBE, "", image=image, seconds=3, trace_limit=0))
    if (ROOT / "results/v4-packages/.catalog.json").is_file():
        subprocess.run([sys.executable, str(ROOT / "tools/revalidate_published_suites.py"),
                        "--data-root", str(ROOT / "results"), "--image", image],
                       cwd=ROOT, check=True)
    print("Private worker preflight passed. SSH tunnel only: port 8014.", flush=True)
    os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "algoxray.api:app",
                            "--host", "127.0.0.1", "--port", "8014", "--no-proxy-headers"])


if __name__ == "__main__":
    main()
