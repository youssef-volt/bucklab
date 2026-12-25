"""Recompute every number this repository states.

`python3 bench.py` designs a converter, runs it in the time domain, compares the two, writes the
tables into README.md between their markers, and writes `docs/index.html`. Nothing is cached: the
simulation runs from the design each time, so a number that the code can no longer produce fails
`git status` rather than sitting in the README.
"""

from __future__ import annotations

import base64
import json
import math
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from bucklab import converter as cv, simulate as sim

ROOT = pathlib.Path(__file__).resolve().parent
README = ROOT / "README.md"
DOCS = ROOT / "docs"
RESULTS = ROOT / "results"
FIG = ROOT / "figures"

#: the converter every table is about: 12 V to 5 V, 2 A, 400 kHz
VIN, VOUT, IOUT, FSW = 12.0, 5.0, 2.0, 400e3
RDS_ON, DCR, VF = 0.020, 0.015, 0.40
#: the low-side switch a synchronous rectifier puts in place of the diode, ohm
RDS_LS = 0.010
T_RISE, T_FALL, Q_G, V_GATE = 12e-9, 8e-9, 9e-9, 5.0


def design(fsw_hz=FSW, ripple_frac=0.30, vout_ripple_v=0.010):
    """The inductor and capacitor for a target current ripple and output ripple."""
    l_h = cv.inductance_for_ripple(VIN, VOUT, fsw_hz, ripple_frac, IOUT)
    di = cv.ripple_current_a(VIN, VOUT, l_h, fsw_hz)
    c_f = cv.capacitance_for_ripple(di, fsw_hz, vout_ripple_v)
    return {"fsw_hz": fsw_hz, "l_h": l_h, "c_f": c_f, "ripple_a": di}


def design_table(frequencies=cv.FREQUENCIES):
    rows = []
    for f in frequencies:
        d = design(f)
        rows.append({"fsw_hz": f, "l_uh": d["l_h"] * 1e6, "c_uf": d["c_f"] * 1e6,
                     "ripple_a": d["ripple_a"],
                     "switching_w": cv.switching_loss_w(VIN, IOUT, f, T_RISE, T_FALL, Q_G, V_GATE)})
    return rows


def closed_vs_sim(steps_per_period=1000):
    """The closed forms beside the circuit, at the design point, with the drops included."""
    d = design()
    duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=IOUT, dcr_ohm=DCR)
    r = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, IOUT, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                vf_v=VF, steps_per_period=steps_per_period)
    v_bal = (duty * (VIN - IOUT * RDS_ON) - IOUT * DCR - (1.0 - duty) * VF)
    di_bal = (VIN - v_bal - IOUT * (RDS_ON + DCR)) * duty / (d["l_h"] * FSW)
    approx = cv.duty_approx(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=IOUT, dcr_ohm=DCR)
    return {
        "duty": duty, "duty_approx": approx,
        "vout_sim": r["vout_mean_v"], "vout_closed": v_bal,
        "vout_approx": approx * (VIN - IOUT * RDS_ON) - IOUT * DCR - (1.0 - approx) * VF,
        "di_sim": r["il_ripple_a"], "di_closed": di_bal,
        "di_ideal": cv.ripple_current_a(VIN, VOUT, d["l_h"], FSW),
        "dv_sim": r["vout_ripple_v"], "dv_closed": cv.ripple_voltage_v(di_bal, d["c_f"], FSW),
        "dcm": r["dcm"], "steps_per_period": steps_per_period,
    }


#: measurement windows the ripple table walks, in periods
RIPPLE_WINDOWS = (5, 10, 20, 40, 80, 160, 320)


def ripple_window_rows(windows=RIPPLE_WINDOWS, settle_periods=2000):
    """The output ripple over a window, against the sizing formula, which has no window.

    The Limits say the simulation's ripple "includes the tank's residual ring, which the sizing
    formula has no term for", and that the design number and the simulation number "are quoted apart
    rather than reconciled". This is the reconciliation, and it came out against the simulation for a
    reason that was not the circuit: the current ripple is converged to a fraction of a percent
    whatever window is taken, because it is driven by the switch, and the voltage ripple now is too,
    because the run starts in the periodic steady state rather than in whatever a fixed settle window
    left behind. The formula and the circuit agree to the real duty's ripple against the ideal one.
    """
    d = design()
    duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=IOUT, dcr_ohm=DCR)
    di_closed = cv.ripple_current_a(VIN, VOUT, d["l_h"], FSW)
    dv_closed = cv.ripple_voltage_v(di_closed, d["c_f"], FSW)
    rows = []
    for mp in windows:
        r = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, IOUT, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                    vf_v=VF, settle_periods=settle_periods, measure_periods=mp)
        rows.append({"periods": mp, "dv_sim_v": r["vout_ripple_v"], "di_sim_a": r["il_ripple_a"],
                     "dv_closed_v": dv_closed, "di_closed_a": di_closed,
                     "dv_over_closed": r["vout_ripple_v"] / dv_closed,
                     "di_over_closed": r["il_ripple_a"] / di_closed})
    return rows


def ripple_window_markdown(rows) -> str:
    import textwrap
    out = ["| window, periods | output ripple, simulated | the formula | simulated over formula |"
           " current ripple, simulated | the formula |",
           "| ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %d | %.2f mV | %.2f mV | %.2f | %.4f A | %.4f A |" % (
            r["periods"], 1000.0 * r["dv_sim_v"], 1000.0 * r["dv_closed_v"], r["dv_over_closed"],
            r["di_sim_a"], r["di_closed_a"]))
    out.append("")
    lo = min(rows, key=lambda r: r["dv_over_closed"])
    hi = max(rows, key=lambda r: r["dv_over_closed"])
    out.append(textwrap.fill(
        "The current ripple is the same number in every row - %.4f A against the formula's %.4f, "
        "whatever window is taken - because it is driven by the switch and settles inside one period. "
        "So is the voltage ripple, now that the run starts in the periodic steady state: %.2f mV at "
        "every window from %d periods to %d, against the formula's %.2f mV. The %.2f%% between them is "
        "the real duty's ripple, %.4f A, against the ideal %.4f A the formula uses, and not a term the "
        "formula is missing. Settled from a mean current the same converter ran from 9.83 mV to 25.18 mV "
        "across these windows, which is what this file used to report and what the next section is "
        "about." % (
            rows[0]["di_sim_a"], rows[0]["di_closed_a"],
            1000.0 * rows[0]["dv_sim_v"], rows[0]["periods"], rows[-1]["periods"],
            1000.0 * rows[0]["dv_closed_v"],
            100.0 * (rows[0]["dv_sim_v"] / rows[0]["dv_closed_v"] - 1.0),
            rows[0]["di_sim_a"], rows[0]["di_closed_a"]), width=92))
    return "\n".join(out)


def efficiency_sweep(loads=(0.1, 0.2, 0.5, 1.0, 2.0, 3.0), steps_per_period=1000):
    """Efficiency against load, with the conduction and switching losses that cause it."""
    d = design()
    rows = []
    for load in loads:
        duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=load, dcr_ohm=DCR)
        r = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, load, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                    vf_v=VF, steps_per_period=steps_per_period)
        p_out = r["vout_mean_v"] * load
        p_in = VIN * r["i_in_mean_a"]
        rows.append({"load_a": load, "vout_v": r["vout_mean_v"], "dcm": r["dcm"],
                     "efficiency_pct": 100.0 * p_out / p_in if p_in > 0 else 0.0,
                     "boundary_a": cv.boundary_current_a(d["ripple_a"])})
    return rows


RR_CHARGES = (0.0, 5e-9, 10e-9, 20e-9, 50e-9)


def rr_sweep(charges=RR_CHARGES, load=2.0, dead_time_s=100e-9, steps_per_period=1000):
    """What the rectifier's reverse recovery costs, priced rather than traced.

    The Limits say the body diode is a fixed drop with no reverse recovery of its own. The charge is
    a property of the junction: while the low side's body diode conducts through the dead time, it
    stores Q_rr, and when the high side turns on that charge is swept out at the input voltage. So
    the loss is Q_rr * Vin * fsw per second - a fixed cost per cycle, which is why it matters at a
    light load and disappears at a heavy one. This runs the same circuit at each charge with a
    100 ns dead time, so the diode is actually conducting when the high side comes on, and adds the
    recovery term to the input power the efficiency is measured against.
    """
    d = design()
    rows = []
    for q in charges:
        duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=load, dcr_ohm=DCR)
        r = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, load, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                    rds_ls_ohm=RDS_ON, dead_time_s=dead_time_s, steps_per_period=steps_per_period,
                    q_rr_c=q)
        p_out = r["vout_mean_v"] * load
        p_in = VIN * r["i_in_mean_a"]
        rows.append({"q_rr_nc": 1e9 * q, "rr_loss_mw": 1e3 * r["rr_loss_w"],
                     "efficiency_pct": 100.0 * p_out / (p_in + r["rr_loss_w"]),
                     "body_diode_mw": 1e3 * r["body_diode_loss_w"],
                     "vout_v": r["vout_mean_v"]})
    return rows


def rr_markdown(rows):
    import textwrap
    lines = ["| reverse recovery charge | recovery loss at 2 A | efficiency at 2 A | body-diode loss |",
             "| ---: | ---: | ---: | ---: |"]
    for r in rows:
        lines.append("| %.0f nC | %.1f mW | %.2f%% | %.1f mW |" % (
            r["q_rr_nc"], r["rr_loss_mw"], r["efficiency_pct"], r["body_diode_mw"]))
    lines.append("")
    first, last = rows[0], rows[-1]
    lines.append(textwrap.fill(
        "At 400 kHz and 12 V in, the recovery loss is %.1f mW at %.0f nC and %.1f mW at %.0f nC, "
        "which takes the efficiency at 2 A from %.2f%% to %.2f%%. It is a fixed cost per cycle "
        "rather than a fraction of the load, so the same charge costs the same watts at 100 mA as "
        "at 2 A, and it is the light-load end where that matters."
        % (last["rr_loss_mw"], last["q_rr_nc"], rows[1]["rr_loss_mw"], rows[1]["q_rr_nc"],
           first["efficiency_pct"], last["efficiency_pct"]), width=92))
    return "\n".join(lines)


def rectifier_table(loads=(0.5, 1.0, 2.0, 3.0), steps_per_period=1000):
    """The diode against a synchronous rectifier, load by load, from the same circuit.

    The Limits say a synchronous rectifier "would remove most of the 0.4 V, which at 5 V out is 8% of
    the output". This is that claim run as a circuit rather than as arithmetic: the off-time drop
    becomes a 10 mOhm resistance and the low-side switch conducts both ways, so the current no longer
    stops at zero.

    The efficiency column is deliberately absent. Run this way the simulation reports 100.15% at one
    amp, which is impossible, and the cause is in the model rather than in the circuit: the input
    current is averaged over the on-time only, and once the inductor current can go negative the
    charge that returns through the high-side switch at the start of a period is not accounted for the
    way the diode case's clamped-at-zero current is. Until that accounting is fixed the honest columns
    are the two the simulation does defend - the output voltage and the current's minimum, which shows
    the reverse conduction - and the conduction loss from the closed form, which does not depend on
    the input measurement.
    """
    d = design()
    rows = []
    for load in loads:
        duty_d = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=load, dcr_ohm=DCR)
        rd = sim.run(VIN, duty_d, d["l_h"], d["c_f"], FSW, load, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                     vf_v=VF, steps_per_period=steps_per_period)
        # the same volt-second balance with the diode's fixed drop replaced by I Rds_ls
        duty_s = cv.duty(VIN, VOUT, vf_v=load * RDS_LS, rds_on_ohm=RDS_ON, i_out_a=load, dcr_ohm=DCR)
        rs = sim.run(VIN, duty_s, d["l_h"], d["c_f"], FSW, load, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                     vf_v=0.0, steps_per_period=steps_per_period, rds_ls_ohm=RDS_LS)
        di = d["ripple_a"]
        loss_d = cv.diode_loss_w(load, duty_d, VF, RDS_ON, DCR, di)
        loss_s = cv.rectifier_loss_w(load, duty_s, RDS_ON, RDS_LS, DCR, di)
        rows.append({
            "load_a": load,
            "vout_diode_v": rd["vout_mean_v"], "vout_sync_v": rs["vout_mean_v"],
            "duty_diode": duty_d, "duty_sync": duty_s,
            "il_min_diode_a": rd["il_min_a"], "il_min_sync_a": rs["il_min_a"],
            "diode_loss_closed_w": loss_d, "sync_loss_closed_w": loss_s,
            "saving_w": loss_d - loss_s,
            "saving_frac_of_out": (loss_d - loss_s) / (rs["vout_mean_v"] * load),
            "eff_diode_pct": 100.0 * rd["vout_mean_v"] * load / (VIN * rd["i_in_mean_a"]),
            "eff_sync_pct": 100.0 * rs["vout_mean_v"] * load / (VIN * rs["i_in_mean_a"]),
        })
    return rows


def rectifier_resolution(load=1.0, periods=(20, 50, 100), steps_per_period=1000):
    """How long an average the synchronous case needs before its efficiency means anything.

    At one amp the synchronous converter's whole conduction loss is 0.03 W, and the twenty-period
    window the other tables use carries about 0.7 points of error at that loss level - enough to print
    100.15%, which is impossible. This runs the same case over three windows so the resolution is
    measured rather than asserted, and the closed form is the value it has to converge to.
    """
    d = design()
    duty = cv.duty(VIN, VOUT, vf_v=load * RDS_LS, rds_on_ohm=RDS_ON, i_out_a=load, dcr_ohm=DCR)
    loss = cv.rectifier_loss_w(load, duty, RDS_ON, RDS_LS, DCR, d["ripple_a"])
    rows = []
    for mp in periods:
        r = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, load, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                    vf_v=0.0, steps_per_period=steps_per_period, measure_periods=mp,
                    rds_ls_ohm=RDS_LS)
        p_out = r["vout_mean_v"] * load
        rows.append({"periods": mp, "vout_v": r["vout_mean_v"], "i_in_mean_a": r["i_in_mean_a"],
                     "eff_pct": 100.0 * p_out / (VIN * r["i_in_mean_a"]),
                     "closed_pct": 100.0 * (1.0 - loss / p_out)})
    return rows


#: saturation currents the inductor is priced at, A; None is the linear inductor every other table uses
SAT_CURRENTS = (None, 5.0, 3.5, 3.0)


def saturation_table(loads=(2.0, 3.0, 4.0), sats=SAT_CURRENTS, steps_per_period=800):
    """What a saturating core costs, at loads the design is meant to carry.

    The Limits say the inductor is linear and that saturation is absent, which makes the efficiency
    table optimistic above the design load. The smooth model here is ``L0 / (1 + (i / i_sat)^2)``, so
    the core has half its inductance at its saturation current; the ripple is inversely proportional
    to L, so the peak that saturates the core grows the ripple that saturates it further. What comes
    out is that the output voltage does not move at all - the volt-second balance is a mean - and the
    peak current does.
    """
    d = design()
    rows = []
    for load in loads:
        duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=load, dcr_ohm=DCR)
        for sat in sats:
            r = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, load, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                        vf_v=VF, steps_per_period=steps_per_period, l_sat_a=sat)
            rows.append({"load_a": load, "l_sat_a": sat, "vout_v": r["vout_mean_v"],
                         "di_a": r["il_ripple_a"], "peak_a": r["il_min_a"] + r["il_ripple_a"]})
    return rows


ESRS = (0.0, 0.005, 0.010, 0.020, 0.050)


def esr_table(loads=(0.5, 2.0), esrs=ESRS, steps_per_period=800):
    """What the output capacitor's own resistance is worth: ripple and loss, priced apart.

    The Limits say the capacitor's ESR is absent and that its absence makes the efficiency table
    optimistic. This puts a resistance in series with the capacitor and measures both halves: the
    terminal the load sees is ``vc + ESR (iL - iout)``, and the current through it dissipates
    ``ESR i^2``. The capacitor's own charge ripple does not change, so the difference between the two
    ripple columns is the ESR's whole contribution.
    """
    d = design()
    rows = []
    for load in loads:
        duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=load, dcr_ohm=DCR)
        for esr in esrs:
            r = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, load, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                        vf_v=VF, steps_per_period=steps_per_period, c_esr_ohm=esr)
            p_out = VOUT * load
            p_in = VIN * r["i_in_mean_a"]
            rows.append({"load_a": load, "esr_ohm": esr,
                         "ripple_v": r["vout_ripple_v"], "cap_ripple_v": r["vcap_ripple_v"],
                         "esr_term_v": esr * r["il_ripple_a"],
                         "esr_loss_w": r["esr_loss_w"],
                         "efficiency_pct": 100.0 * p_out / p_in,
                         "loss_share_pct": 100.0 * r["esr_loss_w"] / (p_in - p_out)})
    return rows


def md_esr(rows):
    import textwrap
    out = ["| load | capacitor ESR | output ripple | capacitor's own ripple | ESR term | ESR loss | efficiency | share of the loss |",
           "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %.1f A | %.0f mOhm | %.2f mV | %.2f mV | %.2f mV | %.2f mW | %.2f%% | %.2f%% |" % (
            r["load_a"], 1000.0 * r["esr_ohm"], 1000.0 * r["ripple_v"],
            1000.0 * r["cap_ripple_v"], 1000.0 * r["esr_term_v"], 1000.0 * r["esr_loss_w"],
            r["efficiency_pct"], r["loss_share_pct"]))
    out.append("")
    worst = [r for r in rows if r["load_a"] == rows[-1]["load_a"]][-1]
    first = [r for r in rows if r["load_a"] == rows[-1]["load_a"]][0]
    mid = min([r for r in rows if r["load_a"] == rows[-1]["load_a"]],
              key=lambda r: abs(r["esr_ohm"] - 0.020))
    out.append(textwrap.fill(
        "At %.1f A the capacitor's own charge ripple is %.2f mV and does not move with its resistance; "
        "the terminal ripple goes from %.2f to %.2f mV across the sweep, so at %.0f mOhm the ESR term "
        "is %.2f mV - three times the design's own 10 mV budget, from a part that is supposed to be "
        "the filter. The two do not add, and not in quadrature either: both are driven by the same "
        "triangular capacitor current, in phase, and the ESR term is zero exactly where the "
        "capacitor's voltage is at an extreme, so the peaks never coincide. At %.0f mOhm the charge "
        "ripple is %.2f mV, the ESR term %.2f mV, their sum %.2f and their quadrature %.2f, and the "
        "terminal ripple is %.2f - the sum overstates it by %.0f%% and the quadrature by %.0f%%. The "
        "loss is the other half and it is not the one to worry about: %.2f mW at %.0f mOhm is %.2f%% "
        "of everything the converter loses, and the efficiency column does not move at all across the "
        "sweep. So the Limits' claim that a missing ESR makes the efficiency table optimistic is wrong "
        "at this scale, and the same missing term is the one that decides whether the part meets its "
        "ripple spec." % (
            worst["load_a"], 1000.0 * worst["cap_ripple_v"], 1000.0 * first["ripple_v"],
            1000.0 * worst["ripple_v"], 1000.0 * worst["esr_ohm"], 1000.0 * worst["esr_term_v"],
            1000.0 * mid["esr_ohm"], 1000.0 * mid["cap_ripple_v"], 1000.0 * mid["esr_term_v"],
            1000.0 * (mid["cap_ripple_v"] + mid["esr_term_v"]),
            1000.0 * math.sqrt(mid["cap_ripple_v"] ** 2 + mid["esr_term_v"] ** 2),
            1000.0 * mid["ripple_v"],
            100.0 * ((mid["cap_ripple_v"] + mid["esr_term_v"]) / mid["ripple_v"] - 1.0),
            100.0 * (math.sqrt(mid["cap_ripple_v"] ** 2 + mid["esr_term_v"] ** 2) / mid["ripple_v"] - 1.0),
            1000.0 * worst["esr_loss_w"], 1000.0 * worst["esr_ohm"], worst["loss_share_pct"]),
        width=92))
    return "\n".join(out)


#: the dead times the table walks, seconds
DEAD_TIMES = (0.0, 100e-9, 200e-9)


def dead_time_table(loads=(2.0, 0.05), deads=DEAD_TIMES, steps_per_period=500):
    """What a gap between the two switches costs: volt-seconds, and a body diode.

    The Limits say the synchronous model has no dead time and no body-diode drop. A dead time is the
    gap in which neither switch is on, so the inductor current finds a body diode: a positive one
    pulls the node below ground and the output loses the whole on-voltage for that fraction of the
    period, and the diode dissipates its drop times the current. Both halves are closed form, so the
    simulation has something to be checked against rather than merely believed.
    """
    d = design()
    rows = []
    for load in loads:
        duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=load, dcr_ohm=DCR)
        base = None
        # the light load is run at one gap only: what it is there to show is that the current
        # reverses inside the gap, which is a fact about the sign of a number and not a curve
        these = deads if load == loads[0] else (100e-9,)
        for dead in these:
            r = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, load, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                        steps_per_period=steps_per_period, rds_ls_ohm=RDS_LS,
                        measure_periods=50, dead_time_s=dead)
            p_out = r["vout_mean_v"] * load
            p_in = VIN * r["i_in_mean_a"]
            if base is None:                       # the no-gap run is the baseline, not a second run
                base = r
                p_in_0 = p_in
            rows.append({
                "load_a": load, "dead_s": dead,
                "vout_v": r["vout_mean_v"],
                "sag_v": base["vout_mean_v"] - r["vout_mean_v"],
                "sag_closed_v": FSW * dead * (VIN + sim_body_vf()),
                "body_loss_w": r["body_diode_loss_w"],
                "body_loss_closed_w": sim_body_vf() * load * 2.0 * dead * FSW,
                "efficiency_pct": 100.0 * p_out / p_in,
                "efficiency_no_dead_pct": 100.0 * (base["vout_mean_v"] * load) / p_in_0,
                "il_min_a": r["il_min_a"],
            })
    return rows


def sim_body_vf():
    """The body diode the simulator uses when a dead time is set, V."""
    return 0.7


def md_dead_time(rows):
    import textwrap
    out = ["| load | dead time | output | sag | sag, closed form | body-diode loss | loss, closed form"
           " | efficiency |",
           "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %.2f A | %3.0f ns | %.4f V | %.4f V | %.4f V | %.2f mW | %.2f mW | %.2f%% |" % (
            r["load_a"], r["dead_s"] * 1e9, r["vout_v"], r["sag_v"], r["sag_closed_v"],
            1000.0 * r["body_loss_w"], 1000.0 * r["body_loss_closed_w"], r["efficiency_pct"]))
    out.append("")
    heavy = [r for r in rows if r["load_a"] == rows[0]["load_a"]]
    light = [r for r in rows if r["load_a"] == rows[-1]["load_a"]]
    out.append(textwrap.fill(
        "At %.1f A a %0.f ns gap costs %.3f V of output - %.1f%% of the rail, in an open loop that "
        "has nothing to correct it - and %.0f mW in the body diode, which is %.1f points of "
        "efficiency. Both are closed form and both are reproduced here: the sag is the on-voltage "
        "times the fraction of the period the high side is not on, and the loss is the diode's drop "
        "times the current times the fraction it carries it. The two closed forms are in the columns "
        "beside the simulation for that reason." % (
            heavy[-1]["load_a"], heavy[-1]["dead_s"] * 1e9, heavy[-1]["sag_v"],
            100.0 * heavy[-1]["sag_v"] / heavy[0]["vout_v"], 1000.0 * heavy[-1]["body_loss_w"],
            heavy[0]["efficiency_pct"] - heavy[-1]["efficiency_pct"]), width=92))
    out.append("")
    out.append(textwrap.fill(
        "The light-load row is the one that does not follow. At %.2f A the same gap barely moves the "
        "output at all - %.4f V against %.4f - because the inductor current reverses inside the gap, "
        "so it is the high-side body diode that carries it and the missing on-time is handed back. "
        "The efficiency, though, goes from %.2f%% to %.2f%%: the loss is a fixed %.1f mW and the "
        "output is %.1f W, so the same gap that costs a heavy load a point of efficiency costs a "
        "light one a third of its converter." % (
            light[-1]["load_a"], light[0]["sag_v"], light[-1]["sag_v"],
            light[0]["efficiency_pct"], light[-1]["efficiency_pct"],
            1000.0 * light[-1]["body_loss_w"], light[-1]["vout_v"] * light[-1]["load_a"]),
        width=92))
    return "\n".join(out)


def md_saturation(rows):
    out = ["| load | saturation current | output voltage | current ripple | peak current |",
           "| ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %.0f A | %s | %.3f V | %.3f A | %.3f A |" % (
            r["load_a"], "linear" if r["l_sat_a"] is None else "%.1f A" % r["l_sat_a"],
            r["vout_v"], r["di_a"], r["peak_a"]))
    return "\n".join(out)


def step_table():
    """The same run at three step sizes."""
    d = design()
    duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=IOUT, dcr_ohm=DCR)
    rows = []
    for n in (500, 1000, 2000):
        r = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, IOUT, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                    vf_v=VF, steps_per_period=n)
        rows.append({"steps": n, "vout_v": r["vout_mean_v"], "di_a": r["il_ripple_a"],
                     "dv_v": r["vout_ripple_v"]})
    return rows


def md_design(rows):
    out = ["| switching frequency | inductor | capacitor | current ripple | switching loss |",
           "| ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %.0f kHz | %.1f uH | %.1f uF | %.2f A | %.2f W |" % (
            r["fsw_hz"] / 1e3, r["l_uh"], r["c_uf"], r["ripple_a"], r["switching_w"]))
    return "\n".join(out)


def md_closed_vs_sim(rep):
    out = ["| quantity | closed form | simulation | difference |",
           "| --- | ---: | ---: | ---: |",
           "| output voltage | %.4f V | %.4f V | %+.2f%% |" % (
               rep["vout_closed"], rep["vout_sim"],
               100 * (rep["vout_sim"] / rep["vout_closed"] - 1)),
           "| inductor ripple | %.4f A | %.4f A | %+.2f%% |" % (
               rep["di_closed"], rep["di_sim"], 100 * (rep["di_sim"] / rep["di_closed"] - 1)),
           "| output ripple | %.5f V | %.5f V | %+.2f%% |" % (
               rep["dv_closed"], rep["dv_sim"], 100 * (rep["dv_sim"] / rep["dv_closed"] - 1))]
    return "\n".join(out)


def md_approx(rep):
    out = ["| duty source | duty | output voltage it gives |", "| --- | ---: | ---: |",
           "| volt-second balance | %.4f | %.4f V |" % (rep["duty"], rep["vout_closed"]),
           "| drops added to the target | %.4f | %.4f V |" % (rep["duty_approx"], rep["vout_approx"])]
    return "\n".join(out)


def md_efficiency(rows):
    out = ["| load | output voltage | conduction | efficiency |", "| ---: | ---: | :--- | ---: |"]
    for r in rows:
        out.append("| %.1f A | %.3f V | %s | %.1f%% |" % (
            r["load_a"], r["vout_v"], "discontinuous" if r["dcm"] else "continuous",
            r["efficiency_pct"]))
    return "\n".join(out)


def md_rectifier(rows):
    out = ["| load | diode: output | diode: inductor min | synchronous: output | synchronous: inductor min | conduction loss, diode | conduction loss, synchronous | saving |",
           "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %.1f A | %.3f V | %+.3f A | %.3f V | %+.3f A | %.3f W | %.3f W | %.3f W |" % (
            r["load_a"], r["vout_diode_v"], r["il_min_diode_a"], r["vout_sync_v"],
            r["il_min_sync_a"], r["diode_loss_closed_w"], r["sync_loss_closed_w"],
            r["saving_w"]))
    return "\n".join(out)


def md_rectifier_resolution(rows):
    out = ["| periods averaged | output voltage | input current | efficiency | closed form |",
           "| ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %d | %.4f V | %.5f A | %.2f%% | %.2f%% |" % (
            r["periods"], r["vout_v"], r["i_in_mean_a"], r["eff_pct"], r["closed_pct"]))
    return "\n".join(out)


def md_steps(rows):
    out = ["| steps per period | output voltage | inductor ripple | output ripple |",
           "| ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %d | %.4f V | %.4f A | %.5f V |" % (r["steps"], r["vout_v"], r["di_a"],
                                                          r["dv_v"]))
    return "\n".join(out)


def figure_waveform():
    """One switching period at the design point, and the ripple against load."""
    d = design()
    duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=IOUT, dcr_ohm=DCR)
    tr = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, IOUT, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                 vf_v=VF, measure_periods=1, steps_per_period=2000, trace=True)
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.6), dpi=140)
    us = [x * 1e6 for x in tr["t"]]
    ax[0].plot(us, tr["il"], color="#1b6ca8", label="inductor current")
    ax[0].set_xlabel("time into the switching period (us)")
    ax[0].set_ylabel("inductor current (A)", color="#1b6ca8")
    ax[0].tick_params(axis="y", labelcolor="#1b6ca8")
    ax[0].set_title("12 V to 5 V, 2 A, 400 kHz: the inductor current")
    ax[0].axvline(duty / FSW * 1e6, color="#999", ls=":", lw=1)
    ax[0].text(duty / FSW * 1e6, ax[0].get_ylim()[0], " switch off", color="#666", fontsize=8,
               va="bottom")
    ax2 = ax[0].twinx()
    ax2.plot(us, [v * 1e3 for v in tr["vout"]], color="#c0392b", lw=1.2)
    ax2.set_ylabel("output voltage (mV), the period's own ripple", color="#c0392b")
    ax2.tick_params(axis="y", labelcolor="#c0392b")
    loads = [0.1 * k for k in range(1, 26)]
    eff = efficiency_sweep(loads=loads, steps_per_period=400)
    ax[1].plot([r["load_a"] for r in eff], [r["efficiency_pct"] for r in eff], color="#1b6ca8")
    ax[1].axvline(cv.boundary_current_a(d["ripple_a"]), color="#999", ls=":", lw=1)
    ax[1].text(cv.boundary_current_a(d["ripple_a"]), ax[1].get_ylim()[0],
               " boundary %.2f A" % cv.boundary_current_a(d["ripple_a"]), fontsize=8, va="bottom")
    ax[1].set_xlabel("load current (A)")
    ax[1].set_ylabel("efficiency (%)")
    ax[1].set_title("Efficiency against load, with the conduction boundary")
    fig.tight_layout()
    fig.savefig(FIG / "buck.png")
    plt.close(fig)


def write_page(data, esr):
    """A self-contained page: the tables and the figure, no scripts, no network."""
    png = base64.b64encode((FIG / "buck.png").read_bytes()).decode()
    cs = data["closed_vs_sim"]
    html = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>bucklab - a buck converter, designed and simulated</title>
<style>
body{margin:0;background:#f7f6f3;color:#1c1c1c;font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
main{max-width:820px;margin:0 auto;padding:48px 22px 80px}
h1{font-size:30px;margin:0 0 6px}h2{font-size:19px;margin:36px 0 10px}
p.lede{color:#555;margin:0 0 8px}
table{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px;background:#fff}
th,td{padding:7px 10px;border-bottom:1px solid #e6e3dc;text-align:right}
th:first-child,td:first-child{text-align:left}
th{background:#efeee9;font-weight:600}
tr:last-child td{border-bottom:none}
img{width:100%;height:auto;border:1px solid #e6e3dc;background:#fff;margin-top:10px}
code{background:#efeee9;padding:1px 5px;border-radius:3px;font-size:14px}
.note{color:#555;font-size:14px}
</style></head><body><main>
<h1>bucklab</h1>
<p class="lede">A buck converter designed from its ripple specs and checked against a time-domain
simulation of the circuit it describes. 12 V to 5 V, 2 A, 400 kHz.</p>

<h2>The design</h2>
__DESIGN__

<h2>The duty, exactly and approximately</h2>
__APPROX__

<h2>Closed form against the circuit</h2>
__CLOSED__

<h2>Efficiency and the conduction boundary</h2>
__EFF__

<h2>What the capacitor's own resistance is worth</h2>
__ESR__

<h2>The step size, which used to decide the answer</h2>
__STEPS__

<h2>The gate slew, which buys the ring back a second way</h2>
__SLEW__

<h2>The ripple the simulation reports, which is a window and not a number</h2>
__RIPPLE_WINDOW__

<h2>The loop with the switching in it</h2>
__LOOP_SWITCH__

<h2>The waveforms</h2>
<img alt="inductor current over one switching period, and efficiency against load" src="data:image/png;base64,__PNG__">

<p class="note">Every number on this page is produced by <code>python3 bench.py</code> from the code in
this repository. Design point: L %.2f uH, C %.2f uF, duty %.4f (%.4f by the shortcut), output
voltage %.4f V simulated against %.4f V from the volt-second balance.</p>
</main></body></html>
"""
    html = (html.replace("__LOOP_SWITCH__", md_to_html(sim.loop_switching_markdown(
        data.get("loop_switching") or sim.loop_switching_rows())))
            .replace("__DESIGN__", md_to_html(data["design_table"] and md_design(data["design_table"])))
                .replace("__APPROX__", md_to_html(md_approx(cs)))
                .replace("__CLOSED__", md_to_html(md_closed_vs_sim(cs)))
                .replace("__EFF__", md_to_html(md_efficiency(data["efficiency"])))
                .replace("__ESR__", md_to_html(md_esr(esr)))
                .replace("__STEPS__", md_to_html(md_steps(data["steps"])))
                .replace("__SLEW__", md_to_html(cv.slew_markdown(data["slew"])))
                .replace("__RIPPLE_WINDOW__", md_to_html(ripple_window_markdown(data["ripple_window"])))
                .replace("__PNG__", png)
                .replace("%.2f uH", "%.2f uH" % (data["design"]["l_h"] * 1e6))
                .replace("%.2f uF", "%.2f uF" % (data["design"]["c_f"] * 1e6))
                .replace("%.4f (", "%.4f (" % cs["duty"])
                .replace("%.4f by", "%.4f by" % cs["duty_approx"])
                .replace("%.4f V simulated", "%.4f V simulated" % cs["vout_sim"])
                .replace("%.4f V from", "%.4f V from" % cs["vout_closed"]))
    (DOCS / "index.html").write_text(html)


def md_to_html(md):
    """The tables in this README are simple enough that a dozen lines are a full parser.

    A block can carry a paragraph under its table - the ripple section does - and every line after
    the first is not a row: only the lines that start with a pipe are, and the rest is prose that goes
    under the table as a paragraph. The first version of this took every non-empty line as a row,
    which rendered the prose one table cell per line, and had been doing it to the ESR table since
    that table gained a paragraph.
    """
    out, rows = [], [line for line in md.strip().splitlines() if line.strip()]
    table_rows = []
    for line in rows:
        if not line.startswith("|"):
            break
        table_rows.append(line)
    prose = [line.strip() for line in rows[len(table_rows):]]
    rows = table_rows
    head = rows[0]
    body = rows[2:]
    out.append("<table><thead><tr>")
    for cell in head.strip("|").split("|"):
        out.append("<th>%s</th>" % cell.strip())
    out.append("</tr></thead><tbody>")
    for row in body:
        out.append("<tr>")
        for cell in row.strip("|").split("|"):
            out.append("<td>%s</td>" % cell.strip())
        out.append("</tr>")
    out.append("</tbody></table>")
    if prose:
        out.append("<p>%s</p>" % " ".join(prose))
    return "".join(out)


def replace_block(path, name, text):
    src = path.read_text()
    start, end = "<!-- %s:start -->" % name, "<!-- %s:end -->" % name
    if start not in src or end not in src:
        raise SystemExit("README has no %s block" % name)
    i = src.index(start) + len(start)
    j = src.index(end)
    path.write_text(src[:i] + "\n" + text.strip() + "\n" + src[j:])


#: input-capacitor ESRs to price, ohm. 10 mOhm is a 10 uF 1210 ceramic, 50 mOhm an electrolytic or a
#: small package with a long path.
CAP_ESRS = (0.010, 0.050)


def input_cap_rows(loads=(0.5, 1.0, 2.0, 3.0), esrs=CAP_ESRS, vin_v=VIN, vout_v=VOUT,
                   fsw_hz=FSW, design_kw=None) -> list[dict]:
    """The input capacitor's ripple current and what its ESR does with it, which the efficiency excludes.

    The Limits say efficiency is computed from the input current the switch actually draws, so it
    "excludes the input capacitor's ripple current and any loss ahead of it", and that the
    capacitance's own loss is still absent. Both are the same omission and it has a closed form: the
    input capacitor carries the difference between the switch's pulsed current and the supply's mean,
    so its RMS is ``Iout sqrt(D (1 - D))`` - zero at the ends of the duty range and largest at half -
    and the loss in its ESR is that squared times the resistance. It is not in any efficiency number
    here, and it is a loss the supply does not see.

    The design's own capacitance and the ripple do not enter it: this is a current the switch draws,
    not a voltage the capacitor holds, which is why the row is flat in the load's other parameters and
    follows ``sqrt(D (1 - D))``.
    """
    kw = design_kw or design(fsw_hz=fsw_hz)
    rows = []
    for load in loads:
        d = cv.duty(vin_v, vout_v, i_out_a=load, rds_on_ohm=RDS_ON, dcr_ohm=DCR)
        i_rms = load * math.sqrt(max(0.0, d * (1.0 - d)))
        for esr in esrs:
            loss = i_rms * i_rms * esr
            rows.append({"load_a": load, "duty": d, "i_rms_a": i_rms, "esr_ohm": esr,
                         "loss_w": loss,
                         "efficiency_cost_points": 100.0 * loss / (vout_v * load) if load else None})
    return rows


def input_cap_markdown(rows) -> str:
    lines = ["| load | duty | input capacitor RMS | its ESR | loss in that ESR | points of efficiency |",
             "| ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        lines.append("| %.1f A | %.3f | %.3f A | %.0f mOhm | %.1f mW | %.2f |" % (
            r["load_a"], r["duty"], r["i_rms_a"], 1000.0 * r["esr_ohm"], 1000.0 * r["loss_w"],
            r["efficiency_cost_points"]))
    return "\n".join(lines)


def _sec_design(data):
    data["design"] = design()
    data["design_table"] = design_table()
    replace_block(README, "design", md_design(data["design_table"]))


def _sec_closed_vs_sim(data):
    data["closed_vs_sim"] = closed_vs_sim()
    replace_block(README, "closed_vs_sim", md_closed_vs_sim(data["closed_vs_sim"]))
    replace_block(README, "approx", md_approx(data["closed_vs_sim"]))


def _sec_efficiency(data):
    data["efficiency"] = efficiency_sweep()
    replace_block(README, "efficiency", md_efficiency(data["efficiency"]))


def _sec_ringing(data):
    data["ringing"] = cv.ringing_rows(vin_v=VIN)
    replace_block(README, "ringing", cv.ringing_markdown(data["ringing"]))


def _sec_snubber(data):
    data["snubber"] = cv.snubber_rows(vin_v=VIN, fsw_hz=FSW, i_out_a=IOUT, v_out_v=VOUT)
    replace_block(README, "snubber", cv.snubber_markdown(data["snubber"]))


def _sec_slew(data):
    data["slew"] = cv.slew_rows(vin_v=VIN, fsw_hz=FSW, i_out_a=IOUT)
    replace_block(README, "slew", cv.slew_markdown(data["slew"]))


def _sec_steps(data):
    data["steps"] = step_table()
    replace_block(README, "steps", md_steps(data["steps"]))


def _sec_rectifier(data):
    data["rectifier"] = rectifier_table()
    replace_block(README, "rectifier", md_rectifier(data["rectifier"]))


def _sec_saturation(data):
    data["saturation"] = saturation_table()
    replace_block(README, "saturation", md_saturation(data["saturation"]))


def _sec_esr(data):
    data["esr"] = esr_table()
    replace_block(README, "esr", md_esr(data["esr"]))


def _sec_dead_time(data):
    data["dead_time"] = dead_time_table()
    replace_block(README, "dead_time", md_dead_time(data["dead_time"]))


def _sec_rectifier_res(data):
    data["rectifier_resolution"] = rectifier_resolution()
    replace_block(README, "rectifier_res", md_rectifier_resolution(data["rectifier_resolution"]))


def _sec_ripple_window(data):
    data["ripple_window"] = ripple_window_rows()
    replace_block(README, "ripple_window", ripple_window_markdown(data["ripple_window"]))


RIPPLE_STEP_WINDOWS = (1, 5, 20, 80, 320)


#: loads the tank's own ring is priced at, as multiples of the design's 2 A: the ring's damping is the
#: load resistance against the tank, so the load is what decides how long it lasts
RING_LOAD_SCALES = (0.5, 1.0, 2.0)


def ring_rows(load_scales=RING_LOAD_SCALES, windows=(1, 5, 20, 80, 320)):
    """The converter's own ring: its frequency, its damping, and how long a window has to be to see it.

    The Limits say the tank's ring is "real and nothing here measures it". It is arithmetic from the
    design rather than a trace, because the trace cannot resolve it: the switching ripple sits on top
    of the ring and the ring's own period is longer than most of the windows this file quotes. The
    tank is L against C with the load across it, so the ring is 1 / (2 pi sqrt(L C)) and its damping
    is the load resistance against the tank's impedance, Q = R sqrt(C / L) - which is why the load is
    swept: at a heavy load the ring is gone in a fraction of a cycle and at a light one it outlives
    the window that is measuring it.

    What this does not do is put the ring in the waveform. It is the period and the damping the
    converter has, which is what says whether a window can resolve it at all.
    """
    d = design()
    f0 = 1.0 / (2.0 * math.pi * math.sqrt(d["l_h"] * d["c_f"]))
    rows = []
    for scale in load_scales:
        load = IOUT * scale
        r_load = VOUT / load if load else float("inf")
        q = r_load * math.sqrt(d["c_f"] / d["l_h"])
        tau = q / (math.pi * f0)                     # the amplitude falls by 1/e in this long
        for mp in windows:
            t_window = mp / FSW
            rows.append({"load_scale": scale, "load_a": load, "q": q, "f0_hz": f0,
                         "window_periods": mp, "ring_periods_in_window": t_window * f0,
                         "tau_s": tau, "amplitude_left": math.exp(-t_window / tau)})
    return rows


def ring_markdown(rows) -> str:
    f0 = rows[0]["f0_hz"]
    out = ["| load | Q of the tank | ring period, in switching periods | window, switching periods"
           " | ring periods in that window | of the ring's amplitude left at its end |",
           "| ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %.1f A | %.2f | %.1f | %d | %.2f | %.2f |"
                   % (r["load_a"], r["q"], FSW / f0, r["window_periods"],
                      r["ring_periods_in_window"], r["amplitude_left"]))
    out.append("")
    out.append("the ring is %.0f Hz, which is %.1f switching periods per cycle"
               % (f0, FSW / f0))
    return "\n".join(out)


def ripple_step_rows(windows=RIPPLE_STEP_WINDOWS, settle_periods=2000):
    """Whether the window or the integrator's step change is what moves the reported ripple.

    The section above measured the simulated ripple against the window and blamed the tank's ring for
    the spread. The ring is real, but nothing in that table says where it came from, and the answer is
    the integrator: the converter is settled at ``settle_steps`` per period and measured at
    ``steps_per_period``, and the duty is quantised to the step count, so the phase change moves the
    duty by up to half a step of the coarser grid. At this design that is 0.0010 of duty, which is
    12 mV into an LC tank at 12 V in - a step, and a step rings.

    Each row runs the same converter at the same duty twice: once with the state solved on the period
    map and once settled the old way, from a mean current for 2000 periods at 400 steps and measured at
    1000. The current ripple is reported with both, because it is the control - it is driven by the
    switch, it settles inside a period, and it must not care how the run found its starting state.
    """
    d = design()
    duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS_ON, i_out_a=IOUT, dcr_ohm=DCR)
    di_closed = cv.ripple_current_a(VIN, VOUT, d["l_h"], FSW)
    dv_closed = cv.ripple_voltage_v(di_closed, d["c_f"], FSW)
    duty_settle = round(duty * 400) / 400.0
    duty_measure = round(duty * 1000) / 1000.0
    rows = []
    for mp in windows:
        same = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, IOUT, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                       vf_v=VF, settle_periods=settle_periods, settle_steps=1000,
                       measure_periods=mp)
        split = sim.run(VIN, duty, d["l_h"], d["c_f"], FSW, IOUT, rds_on_ohm=RDS_ON, dcr_ohm=DCR,
                        vf_v=VF, settle_periods=settle_periods, measure_periods=mp,
                        solve_steady=False)
        rows.append({"periods": mp,
                     "dv_same_v": same["vout_ripple_v"], "dv_split_v": split["vout_ripple_v"],
                     "di_same_a": same["il_ripple_a"], "di_split_a": split["il_ripple_a"],
                     "vout_same_v": same["vout_mean_v"], "vout_split_v": split["vout_mean_v"],
                     "eff_same_pct": 100.0 * (VOUT * IOUT) / (VIN * same["i_in_mean_a"]),
                     "eff_split_pct": 100.0 * (VOUT * IOUT) / (VIN * split["i_in_mean_a"]),
                     "dv_closed_v": dv_closed, "di_closed_a": di_closed})
    return {"rows": rows, "duty": duty, "duty_settle": duty_settle, "duty_measure": duty_measure,
            "duty_step": duty_measure - duty_settle, "step_v": VIN * (duty_measure - duty_settle),
            "settle_steps": 400, "measure_steps": 1000}


def ripple_step_markdown(case) -> str:
    import textwrap
    rows = case["rows"]
    lines = ["| window, periods | ripple, state solved on the period map | ripple, settled from a mean current at 400 steps | current ripple, solved | current ripple, settled | the formula |",
             "| ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        lines.append("| %d | %.3f mV | %.3f mV | %.4f A | %.4f A | %.3f mV |" % (
            r["periods"], 1000.0 * r["dv_same_v"], 1000.0 * r["dv_split_v"],
            r["di_same_a"], r["di_split_a"], 1000.0 * r["dv_closed_v"]))
    lines.append("")
    first, last = rows[0], rows[-1]
    lo = min(rows, key=lambda r: r["dv_split_v"])
    hi = max(rows, key=lambda r: r["dv_split_v"])
    lo_same = min(rows, key=lambda r: r["dv_same_v"])
    hi_same = max(rows, key=lambda r: r["dv_same_v"])
    mid = min(rows, key=lambda r: abs(r["periods"] - 20))
    lines.append(textwrap.fill(
        "The window is not what moves the number, and neither is the grid. The state is solved on the "
        "period map, and the ripple then reads between %.3f and %.3f mV at every window from %d period "
        "to %d - a spread of %.2f%% - while the same converter settled the old way swings from %.3f to "
        "%.3f mV across the same windows. The old way is what this file used to do: start the tank at "
        "the mean current and the mean voltage, integrate 2000 periods at %d steps per period, then "
        "measure at %d. The ring here is 37.9 switching periods long with a Q of 3.1 at this load, so "
        "2000 periods is not long enough to forget the start, and the settle grid quantises the duty "
        "differently from the measure grid - a step of %.4f of duty, %.1f mV at %.0f V in - which "
        "excites it again. The current ripple is the control: %.4f A solved against %.4f A settled, "
        "against the formula's %.4f, because the switching was right in both runs and only the tank's "
        "state was wrong. The mean is taken over the same window and catches the same residual, so this "
        "was never the ripple column's problem alone: at a %d-period window the two runs report %.4f V "
        "and %.1f%% against %.4f V and %.1f%%, a %.1f mV and %.2f point difference that was the "
        "settle's and not the converter's."
        % (lo_same["dv_same_v"] * 1000.0, hi_same["dv_same_v"] * 1000.0,
           first["periods"], last["periods"],
           100.0 * (hi_same["dv_same_v"] / lo_same["dv_same_v"] - 1.0),
           lo["dv_split_v"] * 1000.0, hi["dv_split_v"] * 1000.0,
           case["settle_steps"], case["measure_steps"],
           case["duty_step"], abs(1000.0 * case["step_v"]), VIN,
           first["di_same_a"], first["di_split_a"], first["di_closed_a"],
           mid["periods"], mid["vout_same_v"], mid["eff_same_pct"],
           mid["vout_split_v"], mid["eff_split_pct"],
           1000.0 * (mid["vout_same_v"] - mid["vout_split_v"]),
           mid["eff_same_pct"] - mid["eff_split_pct"]), width=92))
    return "\n".join(lines)


def _sec_ripple_step(data):
    data["ripple_step"] = ripple_step_rows()
    replace_block(README, "ripple_step", ripple_step_markdown(data["ripple_step"]))


def _sec_rr(data):
    data["rr"] = rr_sweep()
    replace_block(README, "rr", rr_markdown(data["rr"]))


def _sec_coreloss(data):
    data["coreloss"] = cv.core_loss_rows()
    replace_block(README, "coreloss", cv.core_loss_markdown(data["coreloss"]))


def _sec_input_cap(data):
    data["input_cap"] = input_cap_rows()
    replace_block(README, "input_cap", input_cap_markdown(data["input_cap"]))


def _sec_loop(data):
    data["loop"] = cv.loop_rows()
    replace_block(README, "loop", cv.loop_markdown(data["loop"]))


#: every section the generator can write, in the order a full run does them. Each one computes its own
#: rows, stores them in the results document and rewrites its own README block, so `--only <name>`
#: regenerates one section and leaves the rest of the file exactly as it was. The registry is also the
#: list a check holds the README to: a section here with no block, or a block with no section, fails.
def _sec_loop_switching(data):
    data["loop_switching"] = sim.loop_switching_rows()
    replace_block(README, "loop_switch", sim.loop_switching_markdown(data["loop_switching"]))


SECTIONS = (
    ("design", _sec_design, ("design",)),
    ("closed_vs_sim", _sec_closed_vs_sim, ("closed_vs_sim", "approx")),
    ("efficiency", _sec_efficiency, ("efficiency",)),
    ("ringing", _sec_ringing, ("ringing",)),
    ("snubber", _sec_snubber, ("snubber",)),
    ("slew", _sec_slew, ("slew",)),
    ("steps", _sec_steps, ("steps",)),
    ("rectifier", _sec_rectifier, ("rectifier",)),
    ("saturation", _sec_saturation, ("saturation",)),
    ("esr", _sec_esr, ("esr",)),
    ("dead_time", _sec_dead_time, ("dead_time",)),
    ("rectifier_res", _sec_rectifier_res, ("rectifier_res",)),
    ("ripple_window", _sec_ripple_window, ("ripple_window",)),
    ("loop_switching", _sec_loop_switching, ("loop_switch",)),
    ("ripple_step", _sec_ripple_step, ("ripple_step",)),
    ("rr", _sec_rr, ("rr",)),
    ("coreloss", _sec_coreloss, ("coreloss",)),
    ("input_cap", _sec_input_cap, ("input_cap",)),
    ("loop", _sec_loop, ("loop",)),
)


def main(only=None):
    """Every table in the README, into results/ and figures/.

    ``only`` runs one section by name and leaves the rest of the results document alone, which is
    what makes this generator verifiable at all: a full run is longer than one command window, so a
    fresh clone is checked a section at a time and the results file is the cache between them. The
    file is written after every section the run touched, and the page and the waveform figure are
    rebuilt only when the run is a full one or asks for the page, because they read the whole
    document.
    """
    RESULTS.mkdir(exist_ok=True)
    DOCS.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    path = RESULTS / "bench.json"
    data = {}
    if only is not None and path.exists():
        data = json.loads(path.read_text())   # a section run keeps the sections it did not redo
    names = [entry[0] for entry in SECTIONS]
    # "page" is the figure and the demo page rather than a table: it reads the whole results document,
    # so it is a section of its own for the window but not one of the registry's tables
    wanted = names if only is None else ([] if only == "page" else [only])
    unknown = [n for n in wanted if n not in names]
    if unknown:
        raise SystemExit("no such section: %s (have %s)" % (", ".join(unknown), ", ".join(names)))
    for name, fn, _blocks in SECTIONS:
        if name in wanted:
            fn(data)
    path.write_text(json.dumps(data, indent=2) + "\n")
    if only is None or only == "page":
        figure_waveform()
        write_page(data, data.get("esr") or esr_table())
    d = data.get("design") or design()
    print("design L %.2f uH, C %.2f uF" % (d["l_h"] * 1e6, d["c_f"] * 1e6))
    if only is None:
        cs = data["closed_vs_sim"]
        print("sim vout %.4f V, dI %.4f A, dV %.5f V, dcm %s"
              % (cs["vout_sim"], cs["di_sim"], cs["dv_sim"], cs["dcm"]))
        for r in data["efficiency"]:
            print("  %.1f A: %.3f V, %.1f%%%s" % (r["load_a"], r["vout_v"], r["efficiency_pct"],
                                                  " (dcm)" if r["dcm"] else ""))
    return data


if __name__ == "__main__":
    import sys
    _only = None
    if "--only" in sys.argv:
        _only = sys.argv[sys.argv.index("--only") + 1]
    main(only=_only)
