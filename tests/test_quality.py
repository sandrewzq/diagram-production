"""Behavioral checks for automatic routing, strict validation and SVG fidelity."""
from __future__ import annotations

import copy
import itertools
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import diagram, extract_svg


def graph(lanes, pairs):
    nodes = [{"id": chr(97 + i), "column": i, "lane": lane} for i, lane in enumerate(lanes)]
    edges = [{"from": a, "to": b, "kind": "return" if a > b else "flow"} for a, b in pairs.split()]
    return {"nodes": nodes, "edges": edges}


def layout_for(data):
    layout, errors = diagram.prepare(diagram.normalize(copy.deepcopy(data)))
    return layout, errors + diagram.check(layout)


class Quality(unittest.TestCase):
    def valid(self, spec):
        layout, issues = layout_for(spec)
        self.assertEqual(issues, [])
        self.assertFalse(layout.get("quality_warnings"))
        return layout

    def rejects(self, spec, diagnostic):
        self.assertIn(diagnostic, " ".join(layout_for(spec)[1]))

    def test_documented_specs(self):
        for name in ["README.md", "references/spec-format.md"]:
            with self.subTest(name=name):
                snippets = re.findall(r"(?:~~~|```)json\s+(.*?)\s*(?:~~~|```)", (ROOT / name).read_text(), re.S)
                self.assertTrue(snippets)
                for snippet in snippets:
                    self.valid(json.loads(snippet))

    def test_routing(self):
        for lanes, pairs in [("01", "ab ba"), ("000", "ab bc ac"), ("012", "ab bc ca"),
                             ("0001", "ab ac bd cd da"), ("0102", "ab ac bd cd da"), ("0102", "ab bc cd db")]:
            with self.subTest(lanes=lanes, edges=pairs):
                spec = graph(lanes, pairs)
                layout = self.valid(spec)
                self.assertEqual(len(diagram.visible_edge_paths(layout)), len(spec["edges"]))
                self.assertEqual(diagram.render(layout), diagram.render(self.valid(spec)))

    def test_four_column_lane_combinations(self):
        topologies = ("ab bc cd", "ab bc cd da", "ab bc cd db", "ab ac bd cd da", "ab bc cd dc",
                      "ab bc cd ca", "ab ac bd cd", "ab bc cd ac", "ab bc cd bd")
        for rest in itertools.product("012", repeat=3):
            lanes = "0" + "".join(rest)
            for pairs in topologies:
                with self.subTest(lanes=lanes, edges=pairs):
                    self.valid(graph(lanes, pairs))

    def test_procurement(self):
        spec = graph("01023", "ab bc ca bd db de")
        spec["nodes"][2]["column"] = 1
        spec["nodes"][3]["column"] = 2
        spec["nodes"][4]["column"] = 3
        for i in (1, 3):
            spec["nodes"][i]["kind"] = "decision"
        for edge, label in zip(spec["edges"], ["提交", "驳回", "修改重提", "通过", "复核退回", "通过"]):
            edge["label"] = label
        spec["edges"][1]["kind"] = "return"
        self.valid(spec)
        # A direct resubmission gives the manager a fifth relation.
        spec["edges"][2]["to"] = "b"
        self.valid(spec)

    def test_two_review_cycles(self):
        """A second round trip should not force resubmission around the whole chart."""
        spec = graph("010200", "ab bd bc cb de ed ef")
        titles = ["提交工单", "客服初审", "补充资料", "工程师处理", "客户验收", "已关闭"]
        for node, column, title in zip(spec["nodes"], [0, 1, 2, 2, 3, 4], titles):
            node.update(column=column, title=title)
        for i in (1, 4):
            spec["nodes"][i]["kind"] = "decision"
        for edge, label in zip(spec["edges"], ["", "通过", "驳回", "补充资料", "", "未通过", "通过"]):
            edge.update(label=label, kind="return" if label in ("驳回", "未通过") else "flow")
        layout = self.valid(spec)
        _, path = diagram.visible_edge_paths(layout)[3]
        self.assertEqual(len(path), 3)
        self.assertTrue(all(layout["positions"]["b"]["x"] <= x <= layout["positions"]["c"]["x"]
                            for x, y in path))
        self.compare(diagram.svg(layout), diagram.svg(self.valid(extract_svg.extract_svg(diagram.svg(layout)))), 0)

    def test_geometry(self):
        data = {"nodes": [{"id": "a", "x": 100, "y": 144}, {"id": "b", "x": 500, "y": 200}],
                "lanes": [{"id": "l", "name": "l", "height": 280}],
                "edges": [{"from": "a", "to": "b", "route": [[290,183],[330,183],[595,100],[595,200]]}]}
        self.rejects(data, "non-orthogonal")
        self.assertIn("L 595.0 100.0 V 200.0", diagram.svg(layout_for(data)[0]))
        data["edges"][0]["route"] = [[290,183],[330,183],[330,-10],[595,-10],[595,200]]
        self.rejects(data, "edge-out-of-viewbox")
        self.rejects({"nodes": [{"id": "a", "x": 1300, "y": 144}], "_viewbox": [800,400]}, "node-out-of-viewbox")

    def test_layout_and_validation_are_independent(self):
        nodes = [{"id": "a", "kind": "decision", "title": "通过？"}]
        for extra in ({}, {"number": "3"}, {"figure_meta": "test"}, {"_viewbox": [800,400]},
                      {"_legacy_swimlane": True}):
            self.rejects(dict(extra, nodes=nodes), "decision-without-path")
            self.rejects(dict(extra, columns=[{"nodes": nodes}]), "decision-without-path")
        spec = graph("01", "ab")
        a = self.valid(spec)
        b = self.valid(dict(spec, number="3", figure_meta="Test", _viewbox=[800,400]))
        self.assertEqual(a["positions"], b["positions"])
        c = self.valid({"columns": [{"nodes": [node]} for node in spec["nodes"]], "edges": spec["edges"]})
        self.assertEqual(a["positions"], c["positions"])

    def test_annotations(self):
        spec = {"type": "sequence", "participants": [{"id":"a"}, {"id":"b"}],
                "messages": [{"from":"a", "to":"b", "label":"one"}, {"from":"b", "to":"a", "label":"two"}],
                "annotations": [{"text":"a", "after":1}, {"text":"b", "after":1}]}
        layout = self.valid(spec)
        a, b = layout["annotations"]
        self.assertLess(a["y"] + a["height"], b["y"])
        self.assertLess(b["y"] + b["height"], layout["messages"][1]["y"] - 15)
        spec["messages"].pop()
        spec["annotations"] = [{"text":"a"}, {"text":"b"}]
        self.valid(spec)
        for item in spec["annotations"]:
            item["y"] = 118
        self.rejects(spec, "annotation-overlap")
        self.rejects({"type":"sequence", "participants":[{"id":"p","x":-20,"y":10}]}, "participant-out-of-viewbox")

    def compare(self, before, after, expected):
        with tempfile.TemporaryDirectory() as work:
            a, b = Path(work)/"a.html", Path(work)/"b.html"
            a.write_text(before)
            b.write_text(after)
            result = subprocess.run([sys.executable, str(ROOT/"scripts/verify_render.py"), str(a), str(b)],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
            self.assertIn("DIFFERENT" if expected else "MATCH", result.stdout)

    def test_read_only_diagnosis(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            report = root / "report.html"
            seq = diagram.svg(self.valid(json.loads((ROOT / "examples/sequence.json").read_text())))
            lanes = diagram.svg(self.valid(graph("01", "ab ba")))
            report.write_text(seq + lanes)
            before = report.stat().st_mtime_ns
            cli = [sys.executable, str(ROOT / "scripts/diagram.py"), str(report), "--diagnose", "--svg-index", "1"]
            result = subprocess.run(cli, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("a.right -> b.top", result.stdout)
            self.assertIn("b.left -> a.bottom", result.stdout)
            for flag in ("-o", "--png"):
                result = subprocess.run(cli + [flag, str(report)], text=True, capture_output=True)
                self.assertEqual(result.returncode, 2)
            self.assertEqual(report.stat().st_mtime_ns, before)
            self.assertEqual(report.read_text(), seq + lanes)
            self.assertEqual(list(root.iterdir()), [report])

    def test_pinned_route(self):
        spec = graph("01", "ab ba")
        spec["edges"][0]["route"] = [[284, 183], [313, 183], [313, 383], [342, 383]]
        layout = self.valid(spec)
        self.assertEqual(diagram.visible_edge_paths(layout)[0][1], [tuple(p) for p in spec["edges"][0]["route"]])

    def test_legacy_unmarked_edges(self):
        for filename in ("swimlane", "system-map", "data-flow"):
            spec = json.loads((ROOT / f"examples/{filename}.json").read_text())
            source = diagram.svg(self.valid(spec))
            old = re.sub(r' data-[\w-]+="[^"]*"', "", source)
            restored = extract_svg.extract_svg(old)
            self.assertEqual([e["kind"] for e in restored["edges"]],
                             [e.get("kind", "flow") for e in spec["edges"]])
            self.compare(old, diagram.svg(self.valid(restored)), 0)

    def test_corrupt_svg(self):
        for name, changes in {
            "swimlane": [(r'(<path class="edge" d=")[^"]+', "M 1 1 H 2"),
                         (r'(<polygon class="node decision" points=")[^"]+', "1,1 2,2 3,3 4,4"),
                         (r'(<rect class="node [^"]*"[^>]*?width=")[\d.]+', "8"),
                         (r'(<path class="edge"[^>]*?stroke=")[^"]+', "red"),
                         (r'(<path class="edge"[^>]*?data-to=")[^"]+', "wrong"),
                         (r'(marker-end=")[^"]+', "none"),
                         (r'(stroke-dasharray=")[^"]+', "none")],
            "sequence": [(r'(<line class="msg"[^>]*?x2=")[\d.]+', "1")]
        }.items():
            svg = diagram.svg(self.valid(json.loads((ROOT/f"examples/{name}.json").read_text())))
            for pattern, bad in changes:
                with self.subTest(pattern=pattern):
                    modified = re.sub(pattern, lambda m: m[1] + bad, svg, count=1)
                    self.assertNotEqual(modified, svg)
                    self.compare(svg, modified, 1)

    def test_semantic_roundtrip(self):
        for name in ("swimlane", "sequence", "data-flow", "system-map"):
            with self.subTest(name=name):
                spec = json.loads((ROOT/f"examples/{name}.json").read_text())
                seq = name == "sequence"
                links = "messages" if seq else "edges"
                if seq:
                    spec[links][0]["kind"] = "request"
                svg = diagram.svg(self.valid(spec))
                restored = extract_svg.extract_svg(svg)
                def relations(data):
                    return [(e["from"], e["to"], e.get("kind", "flow"), e.get("label", "")) for e in data[links]]
                self.assertEqual(relations(spec), relations(restored))
                self.compare(svg, diagram.svg(layout_for(restored)[0]), 0)

    def test_multiline_and_legacy(self):
        data = graph("01", "ab")
        data["nodes"][0].update(title="审核合同金额并核对供应商的资质是否满足要求", sub="第一行\n第二行",
                                meta="经办人", tag="信息", kind="system")
        data["lanes"] = [{"id":"0","name":"A","style":"people"}, {"id":"1","name":"B","style":"people"}]
        data["edges"][0].update(kind="response", label="回传")
        svg = diagram.svg(self.valid(data))
        spec = extract_svg.extract_svg(svg)
        self.assertEqual([lane["id"] for lane in spec["lanes"]], ["0", "1"])
        item = spec["columns"][0]["nodes"][0]
        self.assertEqual(item["title"].replace("\n",""), data["nodes"][0]["title"])
        self.assertEqual(item["sub"], "第一行\n第二行")
        self.assertEqual(item["kind"], "system")
        self.assertEqual((item["meta"], item["tag"]), ("经办人", "信息"))
        self.compare(svg, diagram.svg(self.valid(spec)), 0)
        old = re.sub(r' data-[\w-]+="[^"]*"', "", svg)
        legacy = extract_svg.extract_svg(old)
        self.assertEqual(legacy["edges"][0]["kind"], "response")
        self.assertEqual(legacy["columns"][0]["nodes"][0]["title"].replace("\n",""), data["nodes"][0]["title"])


if __name__ == "__main__":
    unittest.main()
