"""Run tools/verify_dynamic_journey.py with the literal rules switched off (RULE_COUNT_AR.md).

Switched off, in memory only (no file changes, no bytecode written, so
engine_revision is unchanged):
  1. every source template: problem_engine_v3.source_candidate and the three
     template checks compile_ir calls directly return None;
  2. the literal review exceptions of v4_draft_review.review_draft listed in
     COMPLEXITY_AUDIT_AR.md: a regular expression or a comparison that contains
     one of MARKERS behaves as "no match".

All arguments are passed to verify_dynamic_journey unchanged, e.g.

    python -I tools/journey_without_literals.py --set heldout --cache D:\\icips-dynamic-runs\\sources-heldout
        --output D:\\icips-dynamic-runs\\r4-h1-without-literals --image sha256:...
"""
import ast
import importlib.abc
import importlib.machinery
import importlib.util
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "backend" / "src"
sys.dont_write_bytecode = True

MARKERS = (
    "zeroes and a single number one",            # 263A
    "each line contains (\\w+) integers",         # 263A
    "is a correct sum of numbers",                # 339A
    "the strings are of the same length",
    "Then the i-th character",
    "It is guaranteed that this string is not empty.",
    'characters "0" and "1"',
    "Vowels are letters",
)
ABLATED = []


def _marked(node):
    return any(isinstance(c, ast.Constant) and isinstance(c.value, str) and any(m in c.value for m in MARKERS)
               for c in ast.walk(node))


class Ablate(ast.NodeTransformer):
    def visit_Call(self, node):
        f = node.func
        if (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "re"
                and node.args and _marked(node.args[0])):
            ABLATED.append(("re", node.lineno))
            return ast.copy_location(ast.Constant(None), node)
        self.generic_visit(node)
        return node

    def visit_Compare(self, node):
        if any(isinstance(x, ast.Constant) and _marked(x) for x in [node.left, *node.comparators]):
            ABLATED.append(("compare", node.lineno))
            return ast.copy_location(ast.Constant(False), node)
        self.generic_visit(node)
        return node


class Loader(importlib.machinery.SourceFileLoader):
    def get_code(self, fullname):
        path = self.get_filename(fullname)
        tree = Ablate().visit(ast.parse(self.get_data(path).decode("utf-8"), path))
        ast.fix_missing_locations(tree)
        return compile(tree, path, "exec", dont_inherit=True)


class Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname != "algoxray.v4_draft_review":
            return None
        file = SRC / "algoxray" / "v4_draft_review.py"
        return importlib.util.spec_from_file_location(fullname, file, loader=Loader(fullname, str(file)))


def main():
    # R6: the templates and literal review exceptions were deleted from the engine, so the
    # ordinary journey is now the journey without literals. Kept for the R4/R5 record only.
    if not (SRC / "algoxray" / "problem_engine_source.py").exists():
        raise SystemExit("Obsolete since R6: literal rules were removed; run tools/verify_dynamic_journey.py directly.")
    sys.meta_path.insert(0, Finder())
    sys.path.insert(0, str(SRC))
    from algoxray import problem_engine_v3 as engine
    engine.source_candidate = lambda statement: None
    for name in ("positive_steps_candidate", "balanced_flow_candidate", "exact_decimal_candidate"):
        setattr(engine, name, lambda statement, base: None)
    print("literal rules off: templates + %d review sites %s" % (len(ABLATED), sorted({line for _, line in ABLATED})), flush=True)
    # R4 replaced the 263A and 339A sentences with general rules (counted grids,
    # listed separator alphabets); the five remaining literal sites must still be found.
    if len(ABLATED) < 5:
        raise SystemExit("Expected at least 5 literal review sites; the source changed. Not running.")
    sys.argv = [str(ROOT / "tools" / "verify_dynamic_journey.py")] + sys.argv[1:]
    sys.path.insert(0, str(ROOT / "tools"))
    runpy.run_path(sys.argv[0], run_name="__main__")


if __name__ == "__main__":
    main()
