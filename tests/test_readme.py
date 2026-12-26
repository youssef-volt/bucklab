"""Every table in the README is compared in full against what the code produces now.

A number the code can no longer make fails here, which is the only thing that keeps a public README
honest between regenerations.
"""

import base64
import math
import pathlib
import re
import sys

from bucklab import simulate as sim

import bench

ROOT = pathlib.Path(__file__).resolve().parent.parent
README = ROOT / "README.md"


def block(name):
    src = README.read_text()
    start, end = "<!-- %s:start -->" % name, "<!-- %s:end -->" % name
    assert start in src and end in src, "the %s block is missing" % name
    return src[src.index(start) + len(start):src.index(end)].strip()


def test_snubber_table_matches():
    from bucklab import converter as cv
    text = (ROOT / "README.md").read_text()
    rows = cv.snubber_rows(vin_v=bench.VIN, fsw_hz=bench.FSW, i_out_a=bench.IOUT,
                           v_out_v=bench.VOUT)
    for line in cv.snubber_markdown(rows).splitlines():
        assert line in text, line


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


def test_rr_table_matches():
    assert block("rr") == bench.rr_markdown(bench.rr_sweep()).strip()


def test_the_recovery_loss_is_the_charge_times_the_input_voltage_per_cycle():
    import json
    rows = bench.rr_sweep(charges=(0.0, 20e-9))
    assert rows[0]["rr_loss_mw"] == 0.0
    # Q_rr * Vin * fsw, in mW: 20 nC at 12 V and 400 kHz is 96 mW
    assert abs(rows[1]["rr_loss_mw"] - 96.0) < 1e-6, rows[1]
    # and it costs efficiency rather than adding any: the charge is a loss, so the column falls
    assert rows[1]["efficiency_pct"] < rows[0]["efficiency_pct"]
    # the circuit is the same one at every charge, so the diode loss does not move
    assert abs(rows[1]["body_diode_mw"] - rows[0]["body_diode_mw"]) < 1e-9


def test_slew_table_matches():
    from bucklab import converter as cv
    assert block("slew") == cv.slew_markdown(cv.slew_rows()).strip()


def test_ripple_window_table_matches():
    rows = bench.ripple_window_rows()
    assert block("ripple_window") == bench.ripple_window_markdown(rows).strip()
    # the claim the section makes: both ripples are converged, and the voltage ripple is the formula's
    # real-duty value rather than the ideal one - 4.4% above it, and nowhere near the 2.5x the same
    # table reported while the run was settled from a mean current
    assert max(r["di_over_closed"] for r in rows) - min(r["di_over_closed"] for r in rows) < 0.02
    assert max(r["dv_over_closed"] for r in rows) - min(r["dv_over_closed"] for r in rows) < 0.01
    assert all(1.02 < r["dv_over_closed"] < 1.08 for r in rows), [round(r["dv_over_closed"], 3) for r in rows]


def test_the_input_capacitor_carries_the_switch_current_not_the_load():
    """The RMS is Iout sqrt(D (1 - D)): zero at the ends of the duty range, largest at half."""
    rows = bench.input_cap_rows(loads=(2.0,), esrs=(0.010,))
    r = rows[0]
    d = r["duty"]
    assert abs(r["i_rms_a"] - 2.0 * math.sqrt(d * (1.0 - d))) < 1e-12
    # and the closed form's own ends: a duty of zero or one carries nothing
    assert 2.0 * math.sqrt(0.0 * 1.0) == 0.0 and 2.0 * math.sqrt(1.0 * 0.0) == 0.0
    # it is largest at half duty, which this converter's 0.42 is close to
    assert 2.0 * math.sqrt(0.5 * 0.5) > r["i_rms_a"]


def test_the_capacitor_loss_is_the_esr_and_the_square_of_that_current():
    rows = bench.input_cap_rows(loads=(0.5, 2.0), esrs=(0.010, 0.050))
    for r in rows:
        assert abs(r["loss_w"] - r["i_rms_a"] ** 2 * r["esr_ohm"]) < 1e-15, r
    # the control: no ESR, no loss, and the efficiency column is exactly what it was
    zero = bench.input_cap_rows(loads=(2.0,), esrs=(0.0,))[0]
    assert zero["loss_w"] == 0.0 and zero["efficiency_cost_points"] == 0.0


def test_the_readme_quotes_the_input_capacitor_table():
    for line in bench.input_cap_markdown(bench.input_cap_rows()).splitlines():
        if line.startswith("|"):
            assert line in README.read_text(), line


def test_every_section_the_generator_can_write_owns_a_readme_block():
    """A section with no block writes nothing, and a section that writes nothing cannot be checked."""
    text = README.read_text()
    missing = [b for _n, _f, blocks in bench.SECTIONS for b in blocks
               if ("<!-- %s:start -->" % b) not in text or ("<!-- %s:end -->" % b) not in text]
    assert not missing, missing


def test_and_every_block_in_the_readme_is_a_section_the_generator_can_write():
    """The other direction, which is the one that had gone wrong: two blocks in this README were
    written by nobody - reverse recovery and core loss had functions and no caller - so a full run
    never refreshed them and they could drift with no check to notice."""
    owned = {b for _n, _f, blocks in bench.SECTIONS for b in blocks}
    found = set(re.findall(r"<!-- ([a-z_]+):start -->", README.read_text()))
    assert found <= owned, sorted(found - owned)


def test_a_section_run_is_one_section_and_the_file_keeps_the_rest():
    """`--only <name>` has to be able to regenerate one table without the other thirteen."""
    names = [n for n, _f, _b in bench.SECTIONS]
    assert len(set(names)) == len(names), "a section name is not unique"
    import subprocess
    out = subprocess.run([sys.executable, "-c",
                          "import bench, json; d = bench.main(only='input_cap'); "
                          "print(sorted(d.keys()))"],
                         capture_output=True, text=True,
                         cwd=str(pathlib.Path(__file__).resolve().parents[1]))
    assert out.returncode == 0, out.stderr
    keys = out.stdout.strip().splitlines()[-1]
    # the run kept every section the committed results carry and added its own
    assert "input_cap" in keys and "efficiency" in keys, keys



def test_the_tanks_ring_is_the_frequency_the_components_give():
    """f0 = 1 / (2 pi sqrt(L C)) against the design, and the damping is the load's."""
    rows = bench.ring_rows(load_scales=(1.0, 4.0), windows=(20,))
    d = bench.design()
    f0 = 1.0 / (2.0 * math.pi * math.sqrt(d["l_h"] * d["c_f"]))
    assert abs(rows[0]["f0_hz"] / f0 - 1.0) < 1e-12, (rows[0]["f0_hz"], f0)
    # and the ring's period really is longer than the window every other table averages over
    assert rows[0]["ring_periods_in_window"] < 1.0, rows[0]["ring_periods_in_window"]
    # Q falls with the load, because the damping is the load resistance
    assert rows[0]["q"] > rows[-1]["q"], (rows[0]["q"], rows[-1]["q"])


def test_the_readme_quotes_the_ring_table():
    rows = bench.ring_rows()
    for line in bench.ring_markdown(rows).splitlines():
        if line.startswith("|"):
            assert line in README.read_text(), line

def test_ripple_step_is_the_integrator_and_not_the_window():
    """The spread the window table shows is the run's own step change, not the converter's ring.

    Two things have to hold for that to be the claim rather than a story: with both phases on one
    step grid the reported ripple must stop depending on the window, and the current ripple must not
    care which grid the run settled on - the switching is right in both runs, so a voltage ripple that
    moves while the current ripple does not is a ring and not a ripple.
    """
    case = bench.ripple_step_rows()
    rows = case["rows"]
    same = [r["dv_same_v"] for r in rows]
    split = [r["dv_split_v"] for r in rows]
    closed = rows[0]["dv_closed_v"]
    # one grid: within 6% of the formula at every window, and within 1% of itself
    assert all(abs(v / closed - 1.0) < 0.06 for v in same), [round(v * 1e3, 3) for v in same]
    assert max(same) / min(same) - 1.0 < 0.01, [round(v * 1e3, 3) for v in same]
    # the split grid: more than twice as wide a spread as the one-grid run
    assert max(split) / min(split) - 1.0 > 1.0, [round(v * 1e3, 3) for v in split]
    # the control: the current ripple is the switch's and does not move with the grid
    assert max(r["di_same_a"] for r in rows) / min(r["di_same_a"] for r in rows) - 1.0 < 0.01
    assert max(r["di_split_a"] for r in rows) / min(r["di_split_a"] for r in rows) - 1.0 < 0.01
    # the step the two grids differ by is the duty quantisation, in volts
    assert abs(case["step_v"]) > 0.005, case["step_v"]
    # and the README quotes the table and the paragraph that reads it
    assert bench.ripple_step_markdown(case) in README.read_text()


def test_the_readme_quotes_the_switching_loop_table():
    text = README.read_text()
    for line in sim.loop_switching_markdown(sim.loop_switching_rows()).splitlines():
        assert line in text, line

def test_no_limits_sentence_says_a_thing_is_absent_and_then_prices_it():
    """An edit that cuts a sentence in half leaves the Limits claiming both.

    This is the defect the series carried in five repositories on 26 December: a sentence that
    says a thing is "still absent" and, in the same breath, cites the section that prices it.
    """
    import pathlib
    import re
    text = pathlib.Path(__file__).resolve().parents[1].joinpath("README.md").read_text()
    limits = re.search(r"^## Limits\n(.*?)(?=^## |\Z)", text, re.S | re.M).group(1)
    bad = [s.strip()[:100] for s in re.split(r"(?<=\.)\s+", limits.replace("\n", " "))
           if re.search(r"still absent|still missing|is missing|not modelled", s, re.I)
           and re.search(r"priced in the section|is in now|priced now", s, re.I)]
    assert not bad, bad
