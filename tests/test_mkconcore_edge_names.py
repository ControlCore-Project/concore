import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("mode", ["posix", "windows", "docker"])
def test_dash_v_in_edge_name_preserves_ports_and_script_paths(tmp_path, mode):
    graph = tmp_path / "workflow.graphml"
    graph.write_text("""<graphml xmlns:y="http://www.yworks.com/xml/graphml">
      <graph edgedefault="directed">
        <node id="a"><data><y:NodeLabel>C:controller.py</y:NodeLabel></data></node>
        <node id="b"><data><y:NodeLabel>P:pm.py</y:NodeLabel></data></node>
        <edge source="a" target="b"><data><y:EdgeLabel>signal-v1</y:EdgeLabel></data></edge>
        <edge source="a" target="b"><data><y:EdgeLabel>feedback</y:EdgeLabel></data></edge>
      </graph>
    </graphml>""")
    out = tmp_path / "study"
    subprocess.run(
        [sys.executable, ROOT / "mkconcore.py", graph, ROOT / "demo", out, mode],
        cwd=ROOT,
        check=True,
    )

    expected = {"signal-v1": 1, "feedback": 2}
    for mapping in ("controller.oport", "pm.iport"):
        assert ast.literal_eval((out / "src" / mapping).read_text()) == expected

    suffix = ".bat" if mode == "windows" else ""
    for script in ("clear", "maxtime", "params", "unlock"):
        assert "signal-v1" in (out / (script + suffix)).read_text()

    if mode == "docker":
        run = (out / "run").read_text()
        assert "feedback:/out2 " in run
        assert "feedback:/in2:ro" in run
    else:
        build = (out / ("build" + suffix)).read_text()
        assert "in2" in build
        assert "out2" in build
