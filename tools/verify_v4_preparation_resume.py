"""Live checkpoint recovery across isolated AlgoXRay server processes."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/src"))
from algoxray.v4_contracts import digest
from algoxray.v4_preparation import PreparationStore
from algoxray.v4_run_report import sha


@contextmanager
def server(root, image, label):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = {**os.environ, "ALGOXRAY_V4_IMAGE": image, "ALGOXRAY_V4_PACKAGE_STORE": str(root / "packages"),
           "ALGOXRAY_V4_PREPARATION_STORE": str(root / "preparation"),
           "PYTHONPATH": str(ROOT / "backend/src") + os.pathsep + os.environ.get("PYTHONPATH", "")}
    with (root / (label + ".log")).open("wb") as log:
        process = subprocess.Popen([sys.executable, "-m", "algoxray.cli", "serve", "--port", str(port)],
                                   cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10, trust_env=False) as client:
                for _ in range(120):
                    try:
                        response = client.get("/api/session")
                    except httpx.TransportError:
                        if process.poll() is not None:
                            raise RuntimeError("Verification server failed to start")
                        time.sleep(.1)
                        continue
                    response.raise_for_status()
                    client.headers["X-AlgoXRay-Token"] = response.json()["custom_code_token"]
                    break
                else:
                    raise RuntimeError("Verification server did not become ready")
                yield client
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def post(client, endpoint, body):
    response = client.post("/api/v4/preparation/" + endpoint, json=body)
    response.raise_for_status()
    return response.json()


def finish(client, starting, timeout):
    deadline = time.monotonic() + timeout
    current = starting
    while current["status"] in ("queued", "running", "cancelling"):
        if time.monotonic() >= deadline:
            raise RuntimeError("Preparation job exceeded verification deadline")
        time.sleep(.5)
        current = post(client, "status", {"job_id": current["job_id"]})
    return current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    package = json.loads((ROOT / "fixtures/v4_catalog/cf4a.json").read_bytes())
    params = {"package_key": digest(package), "worker_calls": 5, "wall_seconds": 150,
              "cases": 32, "mutants": 3, "model_steps": 2, "matrix_calls": 8}
    records = PreparationStore(root / "preparation/artifacts")
    with server(root, args.image, "before-restart") as client:
        partial = finish(client, post(client, "start", params), 30)
        assert partial["status"] == "partial" and partial["stop_reason"] == "worker_budget", partial
        assert partial["tests"] and partial["resumable"], partial
        before = records.load(partial["artifact_key"])
    with server(root, args.image, "after-restart") as client:
        restored = post(client, "status", {"job_id": partial["job_id"]})
        assert restored == partial
        result = finish(client, post(client, "start", {**params, "worker_calls": 110, "resume_job": restored["job_id"]}), 175)
        assert result["status"] == "completed", result
        after = records.load(result["artifact_key"])
        published = post(client, "publish", {"job_id": result["job_id"], "owner_reviewed": True})
        assert published["prepared_tests"] == len(after["tests"])
    preserved = {row["id"] for row in before["tests"]}
    assert preserved <= {row["id"] for row in after["tests"]}
    reference = sha(package["reference"])
    assert all(call["input_sha256"] not in preserved or call["source_sha256"] != reference
               for call in after["workers"][len(before["workers"]):])
    summary = {"status": "passed", "retained_tests": len(preserved), "published_tests": published["prepared_tests"],
               "previous_worker_calls": len(before["workers"]), "total_worker_calls": len(after["workers"]),
               "model_actions": after["quality"]["model_successes"]}
    (root / "report.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
