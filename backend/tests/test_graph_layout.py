"""Graph drawings on the student page: trees without crossings, fewer crossings elsewhere, stable."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

LAYOUT = Path(__file__).resolve().parents[2] / "web" / "static" / "v4-graph-layout.js"
SCRIPT = r"""
const fs = require("fs");
global.window = {};
eval(fs.readFileSync(process.argv[1], "utf8"));
const L = window.GraphLayout;
const margin = {x: 30, top: 32, bottom: 38};
const segs = m => m.edges.filter(([a, b]) => a !== b);
const circle = m => new Map(m.vertices.map((id, i) => { const a = 2 * Math.PI * i / m.vertices.length - Math.PI / 2;
  return [id, [240 + 170 * Math.cos(a), 145 + 96 * Math.sin(a)]]; }));
const tree = {vertices: [...Array(20).keys()].map(i => i + 1), edges: [[1,2],[1,3],[1,4],[2,5],[2,6],[3,7],[3,8],[4,9],[4,10],
  [5,11],[6,12],[7,13],[7,14],[8,15],[9,16],[10,17],[11,18],[12,19],[14,20]]};
const graph = {vertices: [...Array(12).keys()].map(i => i + 1), edges: [[1,2],[1,3],[2,4],[3,5],[4,6],[5,7],[6,8],[7,9],[8,10],
  [9,11],[10,12],[1,12],[3,8],[2,9],[5,11]]};
const out = {};
for (const [name, m] of Object.entries({tree, graph})) {
  const a = L.layout(m, {width: 480, height: 300, margin}), b = L.layout(m, {width: 480, height: 300, margin});
  const pts = [...a.points.values()];
  let gap = Infinity;
  for (let i = 0; i < pts.length; i++) for (let j = i + 1; j < pts.length; j++) gap = Math.min(gap, Math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]));
  out[name] = {badness: L.badness(a.points, m.vertices, segs(m), 15), circle: L.badness(circle(m), m.vertices, segs(m), 15),
    same: JSON.stringify([...a.points]) === JSON.stringify([...b.points]), gap,
    inside: pts.every(([x, y]) => x >= 0 && y >= 0 && x <= a.width && y <= a.height), depthOf1: a.points.get(1)[1], depthOf20: a.points.get(20)?.[1]};
}
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_layout_is_clear_and_stable():
    result = json.loads(subprocess.run(["node", "-e", SCRIPT, str(LAYOUT)], capture_output=True, text=True,
                                       check=True, timeout=60).stdout)
    tree, graph = result["tree"], result["graph"]
    assert tree["badness"] == 0 and tree["circle"] > 0
    assert tree["depthOf1"] < tree["depthOf20"]
    assert graph["badness"] < graph["circle"]
    for item in (tree, graph):
        assert item["same"] and item["inside"] and item["gap"] >= 40
