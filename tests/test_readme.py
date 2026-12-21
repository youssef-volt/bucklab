"""Every table in the README is compared in full against what the code produces now.

A number the code can no longer make fails here, which is the only thing that keeps a public README
honest between regenerations.
"""

import base64
import pathlib
import re

import bench

ROOT = pathlib.Path(__file__).resolve().parent.parent
README = ROOT / "README.md"


def block(name):
    src = README.read_text()
    start, end = "<!-- %s:start -->" % name, "<!-- %s:end -->" % name
    assert start in src and end in src, "the %s block is missing" % name
    return src[src.index(start) + len(start):src.index(end)].strip()


def test_design_table_matches():
    assert block("design") == bench.md_design(bench.design_table()).strip()


def test_approx_table_matches():
    assert block("approx") == bench.md_approx(bench.closed_vs_sim()).strip()


def test_closed_vs_sim_table_matches():
    assert block("closed_vs_sim") == bench.md_closed_vs_sim(bench.closed_vs_sim()).strip()


def test_efficiency_table_matches():
    assert block("efficiency") == bench.md_efficiency(bench.efficiency_sweep()).strip()


def test_rectifier_table_matches():
    assert block("rectifier") == bench.md_rectifier(bench.rectifier_table()).strip()


def test_rectifier_resolution_table_matches():
    assert block("rectifier_res") == bench.md_rectifier_resolution(
        bench.rectifier_resolution()).strip()


def test_saturation_table_matches():
    assert block("saturation") == bench.md_saturation(bench.saturation_table()).strip()


def test_step_table_matches():
    assert block("steps") == bench.md_steps(bench.step_table()).strip()


def test_page_carries_the_figure_and_no_network_references():
    page = (ROOT / "docs" / "index.html").read_text()
    assert "data:image/png;base64," in page
    assert not re.search(r"https?://", page), "the page must stand on its own"
    payload = page.split("data:image/png;base64,", 1)[1].split('"', 1)[0]
    png = base64.b64decode(payload)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(png) > 20000


def test_results_file_matches_a_fresh_run():
    import json
    data = json.loads((ROOT / "results" / "bench.json").read_text())
    fresh = bench.closed_vs_sim()
    assert data["closed_vs_sim"]["vout_sim"] == fresh["vout_sim"]
    assert data["closed_vs_sim"]["duty"] == fresh["duty"]


def test_dead_time_table_matches():
    assert block("dead_time") == bench.md_dead_time(bench.dead_time_table()).strip()
