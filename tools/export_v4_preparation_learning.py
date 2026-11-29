"""Export a private development-only corpus; never train or upload it."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/src"))
from algoxray.v4_preparation import PreparationStore
from algoxray.v4_preparation_learning import development_records, export_records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--artifact-store", required=True, type=Path)
    parser.add_argument("--artifact-key", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--rights-basis", required=True)
    parser.add_argument("--development-only", action="store_true", required=True)
    args = parser.parse_args()
    package = json.loads(args.package.read_text(encoding="utf-8"))
    artifact = PreparationStore(args.artifact_store).load(args.artifact_key)
    records = development_records(package, artifact, image=args.image, rights_basis=args.rights_basis,
                                  eligible_development=args.development_only)
    print(json.dumps(export_records(args.output, records), ensure_ascii=True))


if __name__ == "__main__":
    main()
