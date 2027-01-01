import re

import pytest
from click.testing import CliRunner

from concore_cli.cli import cli


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(cli, ["init", "proj"])
    assert result.exit_code == 0, result.output
    return tmp_path / "proj"


def _labels(project):
    text = (project / "workflow.graphml").read_text(encoding="utf-8")
    return re.findall(r"<y:NodeLabel[^>]*>([^<]*)</y:NodeLabel>", text)


def test_add_node_adds_source_and_graph_entry(project):
    result = CliRunner().invoke(cli, ["add-node", str(project), "--lang", "cpp"])
    assert result.exit_code == 0, result.output
    assert (
        (project / "src" / "script2.cpp")
        .read_text()
        .startswith('#include "concore.hpp"')
    )
    assert _labels(project) == ["N1:script.py", "N2:script2.cpp"]


def test_add_node_picks_unused_names(project):
    for _ in range(2):
        result = CliRunner().invoke(cli, ["add-node", str(project), "--lang", "python"])
        assert result.exit_code == 0, result.output
    assert _labels(project) == ["N1:script.py", "N2:script2.py", "N3:script3.py"]
    assert (project / "src" / "script2.py").is_file()
    assert (project / "src" / "script3.py").is_file()


def test_add_node_renames_java_class_to_match_file(project):
    for _ in range(2):
        CliRunner().invoke(cli, ["add-node", str(project), "--lang", "java"])
    # Script.java would share its port files with script.py on Windows/macOS
    assert "public class Script2 {" in (project / "src" / "Script2.java").read_text()
    second = (project / "src" / "Script3.java").read_text()
    assert "public class Script3 {" in second
    assert "public class Script2 {" not in second


def test_added_node_is_placed_below_existing_nodes(project):
    CliRunner().invoke(cli, ["add-node", str(project), "--lang", "octave"])
    text = (project / "workflow.graphml").read_text(encoding="utf-8")
    ys = [int(y) for y in re.findall(r'<y:Geometry[^>]*\by="(\d+)"', text)]
    assert ys == [100, 200]


def test_add_node_uses_the_files_own_graphics_key_and_line_endings(project):
    wf = project / "workflow.graphml"
    text = wf.read_text(encoding="utf-8").replace('"d6"', '"d4"').replace("\n", "\r\n")
    wf.write_bytes(text.encode("utf-8"))
    result = CliRunner().invoke(cli, ["add-node", str(project), "--lang", "verilog"])
    assert result.exit_code == 0, result.output
    data = wf.read_bytes().decode("utf-8")
    assert data.count('<data key="d4">') == 2
    assert 'key="d6"' not in data
    assert "\r\n" in data and "\n" not in data.replace("\r\n", "")


def test_workflow_still_validates_after_adding_nodes(project):
    for lang in ("cpp", "octave"):
        CliRunner().invoke(cli, ["add-node", str(project), "--lang", lang])
    result = CliRunner().invoke(
        cli,
        [
            "validate",
            str(project / "workflow.graphml"),
            "--source",
            str(project / "src"),
        ],
    )
    assert "has no filename" not in result.output
    assert "Missing source file" not in result.output
    assert "share the name" not in result.output


def test_add_node_requires_a_project(tmp_path):
    result = CliRunner().invoke(cli, ["add-node", str(tmp_path), "--lang", "python"])
    assert result.exit_code == 1
    assert "No workflow.graphml" in result.output


def test_add_node_rejects_unknown_language(project):
    result = CliRunner().invoke(cli, ["add-node", str(project), "--lang", "cobol"])
    assert result.exit_code != 0


def test_add_node_single_line_graphml(tmp_path):
    wf = tmp_path / "workflow.graphml"
    wf.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns" '
        'xmlns:y="http://www.yworks.com/xml/graphml">'
        '<key id="d6" for="node" yfiles.type="nodegraphics"/>'
        '<graph edgedefault="directed" id="1">'
        '<node id="n1"><data key="d6"><y:ShapeNode>'
        "<y:NodeLabel>N1:script.py</y:NodeLabel>"
        "</y:ShapeNode></data></node>"
        "</graph></graphml>",
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "script.py").write_text("", encoding="utf-8")

    result = CliRunner().invoke(cli, ["add-node", str(tmp_path), "--lang", "cpp"])
    assert result.exit_code == 0, result.output

    updated = wf.read_text(encoding="utf-8")
    assert updated.startswith('<?xml version="1.0"')
    assert _labels(tmp_path) == ["N1:script.py", "N2:script2.cpp"]

    val = CliRunner().invoke(
        cli, ["validate", str(wf), "--source", str(tmp_path / "src")]
    )
    assert val.exit_code == 0, val.output


def test_add_node_single_line_graph_with_trailing_crlf(tmp_path):
    wf = tmp_path / "workflow.graphml"
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns" '
        'xmlns:y="http://www.yworks.com/xml/graphml">'
        '<key id="d6" for="node" yfiles.type="nodegraphics"/>'
        '<graph edgedefault="directed" id="1">'
        '<node id="n1"><data key="d6"><y:ShapeNode>'
        "<y:NodeLabel>N1:script.py</y:NodeLabel>"
        "</y:ShapeNode></data></node>"
        "</graph>\r\n</graphml>\r\n"
    )
    wf.write_bytes(content.encode("utf-8"))
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "script.py").write_text("", encoding="utf-8")

    result = CliRunner().invoke(cli, ["add-node", str(tmp_path), "--lang", "python"])
    assert result.exit_code == 0, result.output

    raw = wf.read_bytes().decode("utf-8")
    assert raw.startswith('<?xml version="1.0"')
    assert "\r\n" in raw and "\n" not in raw.replace("\r\n", "")
    assert _labels(tmp_path) == ["N1:script.py", "N2:script2.py"]


def test_add_node_same_line_markup_before_closing_graph(tmp_path):
    wf = tmp_path / "workflow.graphml"
    wf.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns" '
        'xmlns:y="http://www.yworks.com/xml/graphml">'
        '<key id="d6" for="node" yfiles.type="nodegraphics"/>'
        '<graph edgedefault="directed" id="1">'
        '<node id="n1"><data key="d6"><y:ShapeNode>'
        "<y:NodeLabel>N1:script.py</y:NodeLabel>"
        "</y:ShapeNode></data></node>"
        "</graph></graphml>\n",
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "script.py").write_text("", encoding="utf-8")

    result = CliRunner().invoke(cli, ["add-node", str(tmp_path), "--lang", "java"])
    assert result.exit_code == 0, result.output

    updated = wf.read_text(encoding="utf-8")
    assert (
        updated.index("<graph ") < updated.index('id="n2"') < updated.index("</graph>")
    )
    assert _labels(tmp_path) == ["N1:script.py", "N2:Script2.java"]


def test_init_wizard_gives_each_language_its_own_stem(tmp_path, monkeypatch):
    from concore_cli.commands.init import init_project_interactive

    monkeypatch.chdir(tmp_path)
    init_project_interactive("proj", ["python", "octave", "java"], _Quiet())
    project = tmp_path / "proj"
    assert _labels(project) == ["N1:script.py", "N2:script2.m", "N3:Script3.java"]
    java = (project / "src" / "Script3.java").read_text()
    assert "public class Script3 {" in java
    result = CliRunner().invoke(
        cli,
        [
            "validate",
            str(project / "workflow.graphml"),
            "--source",
            str(project / "src"),
        ],
    )
    assert "share the name" not in result.output


class _Quiet:
    def print(self, *args, **kwargs):
        pass
