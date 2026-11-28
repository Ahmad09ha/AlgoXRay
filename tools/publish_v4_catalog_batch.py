"""Review and publish a local batch through the catalog's curator endpoints."""
import argparse
import json
import urllib.error
import urllib.request
from pathlib import Path

from algoxray.v4_contracts import validate_package


def request(base, path, *, token=None, payload=None):
    headers = {"Content-Type": "application/json", "X-AlgoXRay-Token": token} if token else {}
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    call = urllib.request.Request(base + path, data=body, headers=headers)
    try:
        with urllib.request.urlopen(call, timeout=180) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = json.load(error).get("detail", "request failed")
        raise ValueError(f"HTTP {error.code}: {detail}") from None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("packages", type=Path, nargs="+")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--reviewed", action="store_true",
                        help="Confirm the operator reviewed the included sources, contracts and controls.")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Invalid loopback port")

    base = f"http://127.0.0.1:{args.port}"
    token = request(base, "/api/session")["custom_code_token"] if args.reviewed else None
    failed = 0
    for file in args.packages:
        try:
            package = validate_package(json.loads(file.read_text(encoding="utf-8")))
            if "catalog" not in package:
                raise ValueError("Missing catalog metadata")
            status = "valid_draft"
            if token:
                approval = request(base, "/api/v4/packages/approve", token=token,
                                   payload={"package": package, "owner_reviewed": True})
                if not approval.get("key"):
                    raise ValueError("Reference did not pass its controls")
                published = request(base, "/api/v4/catalog/publish", token=token,
                                    payload={"package_key": approval["key"], "enabled": True})
                status = published["status"]
            print(json.dumps({"file": str(file), "id": package["manifest"]["id"], "status": status}, ensure_ascii=False))
        except (ValueError, OSError) as error:
            failed += 1
            print(json.dumps({"file": str(file), "status": "failed", "error": str(error)}, ensure_ascii=False))
    raise SystemExit(bool(failed))


if __name__ == "__main__":
    main()
