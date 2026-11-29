"""Operator-only development entry point for private preparation experiments."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/src"))

from algoxray.v4_preparation import PreparationLimits, PreparationStore, prepare, replay
from algoxray.v4_provider import OllamaProvider


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="Pinned local Docker image ID")
    parser.add_argument("--package", required=True, type=Path, help="Reviewed catalog package JSON")
    parser.add_argument("--store", type=Path, default=ROOT / "results/private-preparation")
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--worker-calls", type=int, default=256)
    parser.add_argument("--cases", type=int, default=40)
    parser.add_argument("--mutants", type=int, default=6)
    parser.add_argument("--model-steps", type=int, default=8)
    parser.add_argument("--matrix-calls", type=int, default=64)
    commands = parser.add_subparsers(dest="operation", required=True)
    start = commands.add_parser("prepare")
    start.add_argument("--seed", type=int, default=2026)
    use = commands.add_parser("replay")
    use.add_argument("--key", required=True)
    use.add_argument("--source", type=Path, required=True)
    use.add_argument("--suite", choices=("core", "extended"), default="core")
    args = parser.parse_args()
    package = json.loads(args.package.read_text(encoding="utf-8"))
    store = PreparationStore(args.store)
    limits = PreparationLimits(wall_seconds=args.seconds, worker_calls=args.worker_calls,
                               cases=args.cases, mutants=args.mutants, model_steps=args.model_steps, matrix_calls=args.matrix_calls)
    if args.operation == "prepare":
        result = prepare(package, provider=OllamaProvider(), seed=args.seed, limits=limits, image=args.image)
        key = store.save(result)
        print(json.dumps({"key": key, "status": result["status"], "stop_reason": result["stop_reason"],
                          "quality": result["quality"], "tests": len(result["tests"]), "core": len(result["core"]),
                          "workers": len(result["workers"])}, ensure_ascii=True))
    else:
        result = replay(package, store.load(args.key), args.source.read_text(encoding="utf-8"),
                        suite=args.suite, limits=limits, image=args.image)
        print(json.dumps({k: v for k, v in result.items() if k not in ("workers", "results")}, ensure_ascii=True))


if __name__ == "__main__":
    main()
