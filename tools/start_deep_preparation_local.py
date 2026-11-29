"""Start the deep-preparation worktree on a separate local port and storage."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8014)
    parser.add_argument("--image", help="Explicit pinned local worker ID; otherwise use this worktree runtime file")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        raise SystemExit("Invalid local port")
    image = args.image
    if image is None:
        config = ROOT / "results/v4-runtime.json"
        if not config.is_file():
            raise SystemExit("Prepare this worktree worker with tools/prepare_v4_worker.py or pass --image")
        image = json.loads(config.read_text(encoding="utf-8"))["image_id"]
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise SystemExit("Use a pinned image ID")
    subprocess.run(["docker", "image", "inspect", image], check=True, stdout=subprocess.DEVNULL)
    private = ROOT / "results/private-deps"
    paths = [str(ROOT / "backend/src")]
    if private.is_dir():
        paths.append(str(private))
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(paths), "ALGOXRAY_V4_IMAGE": image,
           "ALGOXRAY_V4_PACKAGE_STORE": str(ROOT / "results/v4-packages"),
           "ALGOXRAY_V4_PREPARATION_STORE": str(ROOT / "results/v4-preparation"),
           "ALGOXRAY_V4_REPAIR_STORE": str(ROOT / "results/v4-repairs")}
    # Fail closed before serving a stale suite. Exact engine/package/image
    # certificates avoid repeating the oracle checks on ordinary restarts.
    if (ROOT / "results/v4-packages/.catalog.json").is_file():
        subprocess.run([sys.executable, str(ROOT / "tools/revalidate_published_suites.py"),
                        "--data-root", str(ROOT / "results"), "--image", image],
                       cwd=ROOT, env=env, check=True)
    print(f"Operator: http://127.0.0.1:{args.port}/v4 | Student: http://127.0.0.1:{args.port}/v4/catalog", flush=True)
    raise SystemExit(subprocess.call([sys.executable, "-m", "algoxray.cli", "serve", "--port", str(args.port)], cwd=ROOT, env=env))


if __name__ == "__main__":
    main()
