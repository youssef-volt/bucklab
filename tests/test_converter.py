"""The closed forms, and the simulation that has to agree with them."""

import math

import pytest

from bucklab import converter as cv
from bucklab import simulate as sim

VIN, VOUT, IOUT, FSW = 12.0, 5.0, 2.0, 400e3
RDS, DCR, VF = 0.020, 0.015, 0.40


def design():
    l_h = cv.inductance_for_ripple(VIN, VOUT, FSW, 0.30, IOUT)
    di = cv.ripple_current_a(VIN, VOUT, l_h, FSW)
    return l_h, cv.capacitance_for_ripple(di, FSW, 0.010), di


def test_ideal_duty_is_the_voltage_ratio():
    assert cv.duty(12.0, 5.0) == pytest.approx(5.0 / 12.0)
    assert cv.duty(24.0, 3.3) == pytest.approx(3.3 / 24.0)


def test_duty_solves_the_volt_second_balance():
    d = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=IOUT, dcr_ohm=DCR)
    assert sim.steady_vout(VIN, d, IOUT, RDS, DCR, VF) == pytest.approx(VOUT, abs=1e-12)


def test_the_shortcut_asks_for_more_duty_than_the_balance():
    exact = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=IOUT, dcr_ohm=DCR)
    approx = cv.duty_approx(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=IOUT, dcr_ohm=DCR)
    assert approx > exact
    vout = sim.steady_vout(VIN, approx, IOUT, RDS, DCR, VF)
    assert vout > VOUT * 1.02, "the shortcut should visibly overshoot the target"


def test_duty_rejects_an_output_above_the_input():
    with pytest.raises(ValueError):
        cv.duty(5.0, 12.0)


def test_ripple_falls_with_inductance_and_frequency():
    base = cv.ripple_current_a(VIN, VOUT, 12e-6, FSW)
    assert cv.ripple_current_a(VIN, VOUT, 24e-6, FSW) == pytest.approx(base / 2)
    assert cv.ripple_current_a(VIN, VOUT, 12e-6, 2 * FSW) == pytest.approx(base / 2)


def test_inductance_for_ripple_is_the_inverse():
    l_h = cv.inductance_for_ripple(VIN, VOUT, FSW, 0.30, IOUT)
    assert cv.ripple_current_a(VIN, VOUT, l_h, FSW) == pytest.approx(0.30 * IOUT)


def test_capacitance_for_ripple_is_the_inverse():
    c_f = cv.capacitance_for_ripple(0.6, FSW, 0.010)
    assert cv.ripple_voltage_v(0.6, c_f, FSW) == pytest.approx(0.010)


def test_boundary_is_half_the_ripple():
    assert cv.boundary_current_a(0.6) == pytest.approx(0.3)


def test_switching_loss_is_linear_in_frequency():
    a = cv.switching_loss_w(VIN, IOUT, 200e3, 12e-9, 8e-9, 9e-9, 5.0)
    b = cv.switching_loss_w(VIN, IOUT, 400e3, 12e-9, 8e-9, 9e-9, 5.0)
    assert b == pytest.approx(2 * a)


def test_conduction_loss_rises_with_ripple():
    flat = cv.conduction_loss_w(IOUT, 0.44, RDS, DCR, 0.0)
    rippled = cv.conduction_loss_w(IOUT, 0.44, RDS, DCR, 0.6)
    assert rippled > flat
    assert rippled - flat == pytest.approx(0.44 * (0.6 ** 2 / 12) * RDS + (0.6 ** 2 / 12) * DCR)


def test_simulation_reproduces_the_output_voltage():
    l_h, c_f, _ = design()
    d = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=IOUT, dcr_ohm=DCR)
    r = sim.run(VIN, d, l_h, c_f, FSW, IOUT, RDS, DCR, VF, steps_per_period=1000)
    assert r["vout_mean_v"] == pytest.approx(VOUT, rel=0.005)
    assert not r["dcm"]


def test_simulation_reproduces_the_inductor_ripple():
    l_h, c_f, _ = design()
    d = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=IOUT, dcr_ohm=DCR)
    r = sim.run(VIN, d, l_h, c_f, FSW, IOUT, RDS, DCR, VF, steps_per_period=1000)
    # the ripple from the balance, not from the ideal duty: (Vin - Vout - I R) D / (L f)
    v = sim.steady_vout(VIN, d, IOUT, RDS, DCR, VF)
    di = (VIN - v - IOUT * (RDS + DCR)) * d / (l_h * FSW)
    assert r["il_ripple_a"] == pytest.approx(di, rel=0.02)


def test_the_step_size_holds_the_output_voltage():
    l_h, c_f, _ = design()
    d = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=IOUT, dcr_ohm=DCR)
    got = [sim.run(VIN, d, l_h, c_f, FSW, IOUT, RDS, DCR, VF, steps_per_period=n)["vout_mean_v"]
           for n in (500, 1000, 2000)]
    assert max(got) - min(got) < 0.005 * VOUT


def test_the_simulation_finds_the_conduction_boundary():
    l_h, c_f, di = design()
    boundary = cv.boundary_current_a(di)
    d = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=IOUT, dcr_ohm=DCR)
    below = sim.run(VIN, d, l_h, c_f, FSW, 0.4 * boundary, RDS, DCR, VF, steps_per_period=800)
    above = sim.run(VIN, d, l_h, c_f, FSW, 2.0 * boundary, RDS, DCR, VF, steps_per_period=800)
    assert below["dcm"] is True
    assert above["dcm"] is False


def test_light_load_lifts_the_output_in_an_open_loop():
    l_h, c_f, _ = design()
    d = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=IOUT, dcr_ohm=DCR)
    light = sim.run(VIN, d, l_h, c_f, FSW, 0.1, RDS, DCR, VF, steps_per_period=800)
    assert light["dcm"] is True
    assert light["vout_mean_v"] > VOUT * 1.3


def test_efficiency_stays_under_one():
    l_h, c_f, _ = design()
    for load in (0.2, 1.0, 2.0, 3.0):
        d = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=load, dcr_ohm=DCR)
        r = sim.run(VIN, d, l_h, c_f, FSW, load, RDS, DCR, VF, steps_per_period=800)
        p_out = r["vout_mean_v"] * load
        p_in = VIN * r["i_in_mean_a"]
        assert 0.5 < p_out / p_in < 1.0


def test_efficiency_falls_as_the_load_rises():
    l_h, c_f, _ = design()
    got = []
    for load in (1.0, 2.0, 3.0):
        d = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=load, dcr_ohm=DCR)
        r = sim.run(VIN, d, l_h, c_f, FSW, load, RDS, DCR, VF, steps_per_period=1000)
        got.append((r["vout_mean_v"] * load) / (VIN * r["i_in_mean_a"]))
    assert got[0] > got[2], "the diode's drop should cost more at three amps than at one"


# --- the synchronous rectifier: the Limits' "8% of the output" claim, run as a circuit

RDS_LS = 0.010


def _run(load, sync, steps=1000, measure_periods=20):
    l_h, c_f, di = design()
    if sync:
        duty = cv.duty(VIN, VOUT, vf_v=load * RDS_LS, rds_on_ohm=RDS, i_out_a=load, dcr_ohm=DCR)
        r = sim.run(VIN, duty, l_h, c_f, FSW, load, rds_on_ohm=RDS, dcr_ohm=DCR, vf_v=0.0,
                    steps_per_period=steps, measure_periods=measure_periods, rds_ls_ohm=RDS_LS)
    else:
        duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=load, dcr_ohm=DCR)
        r = sim.run(VIN, duty, l_h, c_f, FSW, load, rds_on_ohm=RDS, dcr_ohm=DCR, vf_v=VF,
                    steps_per_period=steps, measure_periods=measure_periods)
    return r, duty, di


def test_the_saving_is_four_to_five_percent_of_the_output():
    # the Limits said the diode was 8% of the output; it conducts for (1 - D) of the period, so the
    # saving is nearer four. Both ends of this check move with the model: change Vf and it moves.
    for load in (1.0, 2.0, 3.0):
        _, duty_d, di = _run(load, sync=False)
        _, duty_s, _ = _run(load, sync=True)
        saving = (cv.diode_loss_w(load, duty_d, VF, RDS, DCR, di)
                  - cv.rectifier_loss_w(load, duty_s, RDS, RDS_LS, DCR, di))
        p_out = VOUT * load
        assert 0.03 < saving / p_out < 0.05, (load, saving / p_out)


def test_with_no_drop_at_all_the_two_models_agree():
    # the control: if the rectifier's drop is zero in both, the off-time branch cannot matter
    l_h, c_f, _ = design()
    duty = cv.duty(VIN, VOUT, vf_v=0.0, rds_on_ohm=RDS, i_out_a=2.0, dcr_ohm=DCR)
    a = sim.run(VIN, duty, l_h, c_f, FSW, 2.0, rds_on_ohm=RDS, dcr_ohm=DCR, vf_v=0.0,
                steps_per_period=800, measure_periods=50)
    b = sim.run(VIN, duty, l_h, c_f, FSW, 2.0, rds_on_ohm=RDS, dcr_ohm=DCR, vf_v=0.0,
                steps_per_period=800, measure_periods=50, rds_ls_ohm=0.0)
    assert abs(a["vout_mean_v"] - b["vout_mean_v"]) < 1e-3
    assert abs(a["i_in_mean_a"] - b["i_in_mean_a"]) < 1e-3


def test_the_synchronous_efficiency_is_the_closed_form_at_every_window():
    # this used to print 100.15% at twenty periods and be blamed on the window. It was the state: with
    # the periodic steady state solved the window stops mattering, and the check is that it does not.
    l_h, c_f, di = design()
    duty = cv.duty(VIN, VOUT, vf_v=1.0 * RDS_LS, rds_on_ohm=RDS, i_out_a=1.0, dcr_ohm=DCR)
    loss = cv.rectifier_loss_w(1.0, duty, RDS, RDS_LS, DCR, di)
    runs = {mp: sim.run(VIN, duty, l_h, c_f, FSW, 1.0, rds_on_ohm=RDS, dcr_ohm=DCR, vf_v=0.0,
                        steps_per_period=1000, measure_periods=mp, rds_ls_ohm=RDS_LS)
            for mp in (20, 50, 100)}
    eff = {mp: 100.0 * r["vout_mean_v"] * 1.0 / (VIN * r["i_in_mean_a"]) for mp, r in runs.items()}
    p_out = runs[20]["vout_mean_v"] * 1.0
    closed = 100.0 * (1.0 - loss / p_out)
    assert all(e < 100.0 for e in eff.values()), eff
    assert max(eff.values()) - min(eff.values()) < 0.02, eff
    assert all(abs(e - closed) < 0.2 for e in eff.values()), (eff, closed)


def test_the_synchronous_rectifier_holds_the_output_at_light_load():
    # the diode converter cannot sink current, so at 50 mA it sits far above its target; a
    # synchronous one conducts backwards, absorbs the charge, and holds the output
    diode, _, _ = _run(0.05, sync=False, steps=800, measure_periods=50)
    sync, _, _ = _run(0.05, sync=True, steps=800, measure_periods=50)
    assert diode["vout_mean_v"] > 1.5 * VOUT
    assert abs(sync["vout_mean_v"] - VOUT) < 0.1
    assert sync["il_min_a"] < 0.0


# --- a saturating core: the output does not move, the peak does

def test_a_saturating_core_leaves_the_output_alone_and_grows_the_ripple():
    from bucklab import simulate as sim
    l_h, c_f, _ = design()
    rows = []
    for sat in (None, 3.0):
        duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=4.0, dcr_ohm=DCR)
        rows.append(sim.run(VIN, duty, l_h, c_f, FSW, 4.0, rds_on_ohm=RDS, dcr_ohm=DCR, vf_v=VF,
                            steps_per_period=800, l_sat_a=sat))
    linear, sat = rows
    assert abs(sat["vout_mean_v"] - linear["vout_mean_v"]) < 0.01
    assert sat["il_ripple_a"] > 2.5 * linear["il_ripple_a"], (linear["il_ripple_a"],
                                                             sat["il_ripple_a"])


def test_the_saturation_knee_is_where_it_is_told_to_be():
    # the control: the inductance the model uses is the one the formula names, at the saturation current
    from bucklab import simulate as sim
    l_h, c_f, _ = design()
    duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=3.0, dcr_ohm=DCR)
    half = sim.run(VIN, duty, l_h, c_f, FSW, 3.0, rds_on_ohm=RDS, dcr_ohm=DCR, vf_v=VF,
                   steps_per_period=800, l_sat_a=3.0)
    linear = sim.run(VIN, duty, l_h, c_f, FSW, 3.0, rds_on_ohm=RDS, dcr_ohm=DCR, vf_v=VF,
                     steps_per_period=800)
    # the ripple is inversely proportional to L, so at the knee it must be between one and two times
    # the linear one: L at 3 A is half L0, but the ripple is the mean of L over the swing
    ratio = half["il_ripple_a"] / linear["il_ripple_a"]
    assert 1.5 < ratio < 2.5, ratio


def test_the_ripple_grows_monotonically_as_the_core_gets_smaller():
    import bench as B
    rows = [r for r in B.saturation_table(loads=(4.0,)) if r["l_sat_a"] is not None]
    di = [r["di_a"] for r in rows]
    assert di == sorted(di), di

# --- the output capacitor's ESR: ripple and loss, priced apart ------------------------------
ESR_SWEEP = (0.0, 0.005, 0.010, 0.020, 0.050)


def _esr_run(esr, load=IOUT):
    l_h, c_f, _ = design()
    duty = cv.duty(VIN, VOUT, vf_v=VF, rds_on_ohm=RDS, i_out_a=load, dcr_ohm=DCR)
    return sim.run(VIN, duty, l_h, c_f, FSW, load, rds_on_ohm=RDS,
                   dcr_ohm=DCR, vf_v=VF, steps_per_period=800, c_esr_ohm=esr)


def test_esr_zero_is_the_number_the_file_already_reported():
    r = _esr_run(0.0)
    assert r["vout_ripple_v"] == r["vcap_ripple_v"]
    assert r["esr_loss_w"] == 0.0


def test_the_capacitors_own_ripple_does_not_move_with_its_resistance():
    caps = [_esr_run(e)["vcap_ripple_v"] for e in ESR_SWEEP]
    assert max(caps) - min(caps) < 1e-6


def test_the_esr_term_is_a_floor_on_the_terminal_ripple_and_the_sum_is_a_ceiling():
    # both terms are driven by the same triangular capacitor current, and the ESR term is zero where
    # the capacitor's voltage is at an extreme, so neither the sum nor the quadrature is the answer
    r = _esr_run(0.020)
    esr_term = 0.020 * r["il_ripple_a"]
    quadrature = math.sqrt(r["vcap_ripple_v"] ** 2 + esr_term ** 2)
    assert r["vout_ripple_v"] > r["vcap_ripple_v"]
    assert r["vout_ripple_v"] > esr_term
    assert r["vout_ripple_v"] < r["vcap_ripple_v"] + esr_term
    # and the quadrature sits above it too, by about a seventh at this resistance
    assert 0.05 < (quadrature - r["vout_ripple_v"]) / r["vout_ripple_v"] < 0.30, (
        quadrature, r["vout_ripple_v"])
    # at 50 mOhm the ESR term dominates and the terminal ripple is it, to a thousandth
    big = _esr_run(0.050)
    assert abs(big["vout_ripple_v"] - 0.050 * big["il_ripple_a"]) / (0.050 * big["il_ripple_a"]) < 0.01


def test_the_esr_loss_is_its_resistance_times_the_mean_square_capacitor_current():
    r = _esr_run(0.020)
    triangular = 0.020 * r["il_ripple_a"] ** 2 / 12.0
    assert abs(r["esr_loss_w"] - triangular) / triangular < 0.2


def test_the_esr_does_not_move_the_efficiency_at_this_scale():
    base = _esr_run(0.0)
    worst = _esr_run(0.050)
    p_out = VOUT * IOUT
    assert abs(100.0 * p_out / (VIN * worst["i_in_mean_a"])
               - 100.0 * p_out / (VIN * base["i_in_mean_a"])) < 0.01


def test_core_loss_follows_steinmetz_and_vanishes_with_no_ripple():
    from bucklab import converter as C
    base = C.core_loss_w(400e3, 0.729, 10e-6, 10, 100e-6)
    # the frequency exponent, the flux exponent and the zero
    assert abs(C.core_loss_w(800e3, 0.729, 10e-6, 10, 100e-6) / base - 2.0 ** 1.24) < 1e-9
    assert abs(C.core_loss_w(400e3, 2 * 0.729, 10e-6, 10, 100e-6) / base - 2.0 ** 2.0) < 1e-9
    assert C.core_loss_w(400e3, 0.0, 10e-6, 10, 100e-6) == 0.0


def test_core_loss_is_not_a_correction_on_this_converter():
    from bucklab import converter as C
    rows = C.core_loss_rows()
    by = {r["i_out_a"]: r for r in rows}
    # the ripple does not move with load here, so the core loss does not either
    assert all(abs(r["core_w"] - rows[0]["core_w"]) < 1e-12 for r in rows)
    # and at the design load it is larger than the copper, which is the finding
    assert by[2.0]["core_over_copper"] > 1.0
    # with a control that makes it move: four times the core area is a quarter of the flux swing and
    # a sixteenth of the loss per cubic metre (core_loss_w is per m3; core_loss_rows multiplies by the
    # core's own volume)
    base = C.core_loss_w(400e3, 0.729, 10e-6, 10, 100e-6)
    assert abs(C.core_loss_w(400e3, 0.729, 10e-6, 10, 400e-6) / base - 1.0 / 16.0) < 1e-9


def test_the_readme_quotes_the_core_loss_table():
    import pathlib
    from bucklab import converter as C
    text = pathlib.Path(__file__).resolve().parent.parent.joinpath("README.md").read_text()
    for line in C.core_loss_markdown(C.core_loss_rows()).splitlines():
        if line.startswith("|"):
            assert line in text, line


def test_the_ringing_peak_is_two_vin_undamped_and_nothing_once_critically_damped():
    from bucklab import converter as C
    assert abs(C.ringing_peak_factor(0.0) - 2.0) < 1e-12
    assert C.ringing_peak_factor(1.0) == 1.0
    assert C.ringing_peak_factor(1.5) == 1.0
    # and it falls monotonically in between, which is the whole shape of the thing
    factors = [C.ringing_peak_factor(z) for z in (0.0, 0.1, 0.25, 0.5, 0.9)]
    assert all(b < a for a, b in zip(factors, factors[1:])), factors


def test_the_ring_frequency_is_the_lc_it_says_it_is():
    from bucklab import converter as C
    for r in C.ringing_rows(inductances_nh=(1.0, 10.0)):
        want = 1.0 / (2.0 * 3.141592653589793
                      * (r["loop_inductance_nh"] * 1e-9 * r["coss_pf"] * 1e-12) ** 0.5)
        assert abs(r["ring_hz"] - want) / want < 1e-12
        assert r["peak_v"] > 12.0
        assert abs(r["margin_to_rating"] - 30.0 / r["peak_v"]) < 1e-12


def test_a_longer_loop_rings_slower_and_higher():
    from bucklab import converter as C
    rows = C.ringing_rows()
    for a, b in zip(rows, rows[1:]):
        assert b["ring_hz"] < a["ring_hz"]
        assert b["peak_v"] > a["peak_v"]


def test_the_readme_quotes_the_ringing_table():
    import pathlib
    from bucklab import converter as C
    text = pathlib.Path(__file__).resolve().parent.parent.joinpath("README.md").read_text()
    for line in C.ringing_markdown(C.ringing_rows()).splitlines():
        if line.startswith("|"):
            assert line in text, line


def test_a_zero_picofarad_snubber_is_the_bare_ring():
    """The control: with no snubber the row has to be the ring section's own number."""
    from bucklab import converter as cv
    bare = cv.snubber_rows(caps_pf=(0.0,), loop_inductance_nh=10.0)[0]
    ring = cv.ringing_rows(inductances_nh=(10.0,))[0]
    assert abs(bare["peak_v"] - ring["peak_v"]) < 1e-9, (bare, ring)
    assert abs(bare["damping_ratio"] - ring["damping_ratio"]) < 1e-12


def test_a_snubber_takes_the_peak_down_and_the_loss_is_the_charge():
    from bucklab import converter as cv
    rows = cv.snubber_rows()
    peaks = [r["peak_v"] for r in rows]
    assert peaks == sorted(peaks, reverse=True), peaks
    # the loss is the snubber capacitance charged to the rail every cycle, and nothing else
    for r in rows[1:]:
        expected = r["snubber_pf"] * 1e-12 * 12.0 ** 2 * 400.0e3
        assert abs(r["snubber_loss_w"] - expected) < 1e-12, r
    # and the first hundred picofarads buy most of the peak, which is the claim the section makes
    assert rows[0]["peak_v"] - rows[1]["peak_v"] > 0.6 * (rows[0]["peak_v"] - rows[-1]["peak_v"])


def test_a_zero_slew_is_the_step_the_ringing_section_prices():
    """The control: a zero gate slew has to return the ring section's own 10 nH peak."""
    from bucklab import converter as cv
    rows = cv.slew_rows(slews_s=(0.0,), loop_inductance_nh=10.0)
    ring = cv.ringing_rows(inductances_nh=(10.0,))[0]
    assert abs(rows[0]["peak_v"] - ring["peak_v"]) < 1e-9, (rows[0], ring)
    # and at zero ramp the factor is the step's own, with the same damping the ring section uses
    assert abs(rows[0]["overshoot_factor"] - (1.0 + 2.718281828459045 ** (
        -3.141592653589793 * rows[0]["damping_ratio"] / (1 - rows[0]["damping_ratio"] ** 2) ** 0.5))) < 1e-12


def test_a_slower_edge_takes_the_peak_down_and_costs_overlap():
    from bucklab import converter as cv
    rows = cv.slew_rows()
    peaks = [r["peak_v"] for r in rows]
    assert peaks == sorted(peaks, reverse=True), peaks
    losses = [r["switching_loss_w"] for r in rows]
    assert losses == sorted(losses), losses
    # the loss is the overlap, V*I*(tr+tf)*fsw/2, with both edges the same
    for r in rows:
        expected = 0.5 * 12.0 * 2.0 * 2.0 * r["slew_s"] * 400.0e3
        assert abs(r["switching_loss_w"] - expected) < 1e-12, r


def test_the_ramp_factor_is_exact_at_a_step_and_falls_to_zero_at_a_period():
    from bucklab import converter as cv
    # a step is the unmodified 1 + exp(-pi*z/sqrt(1-z^2))
    step = cv.ramp_peak_factor(0.3, 71.2e6, 0.0)
    assert abs(step - (1.0 + 2.718281828459045 ** (-3.141592653589793 * 0.3 / (1 - 0.09) ** 0.5))) < 1e-9
    # an edge as long as a whole ring period cancels the overshoot entirely
    period = 1.0 / (71.2e6)
    assert abs(cv.ramp_peak_factor(0.0, 71.2e6, period) - 1.0) < 0.02



def test_the_open_loop_control_is_the_arithmetic_drop_and_not_twice_it():
    """The control the loop section is read against, and the model error that made it read 109 mV.

    The step's steady-state error has to be the drop the rest of the file quotes - (2 - 0.2) A times
    the series resistance - and an earlier version of this section read exactly twice it, because the
    resistance was in the inductor's loop and again in the terminal relation. This checks the row
    against the arithmetic rather than against itself.
    """
    rows = cv.loop_rows()
    open_row = rows[0]
    assert abs(open_row["final_mv"] + open_row["arithmetic_mv"]) < 1.0, open_row
    assert open_row["settle_ms"] > 19.0, open_row          # it never comes back


def test_the_loop_does_not_touch_the_excursion_and_does_buy_the_recovery():
    rows = cv.loop_rows()
    closed = [r for r in rows if r["target_hz"] > 0.0]
    assert all(abs(r["sag_mv"] - rows[0]["sag_mv"]) < 0.25 * rows[0]["sag_mv"] for r in closed), \
        [(r["target_hz"], round(r["sag_mv"], 1)) for r in closed]
    settles = [r["settle_ms"] for r in closed]
    assert settles == sorted(settles, reverse=True), settles
    assert closed[-1]["settle_ms"] < 0.8 * closed[0]["settle_ms"], settles
    assert abs(closed[-1]["final_mv"]) < 0.1 < abs(closed[0]["final_mv"]), \
        [(r["target_hz"], round(r["final_mv"], 2)) for r in closed]


def test_the_resonance_gain_rises_with_the_crossover_and_is_the_bound():
    rows = [r for r in cv.loop_rows() if r["target_hz"] > 0.0]
    gains = [r["resonance_gain"] for r in rows]
    assert gains == sorted(gains), gains
    assert gains[0] < 0.5 and gains[-1] > 3.0, gains


# --- the loop with the switching in it ----------------------------------------------------
_LOOP_SW = sim.loop_switching_rows()
_BY_CROSS = {r["crossover_hz"]: r for r in _LOOP_SW}


def test_the_open_loop_switching_row_is_the_arithmetic_sag():
    """The control: with the duty frozen the switching run has to land on the open-loop drop."""
    row = _BY_CROSS[0.0]
    assert row["kp"] == 0.0
    assert abs(row["settled_v"] - 4.9788) < 0.005, row
    assert row["settled"] is True, row


def test_the_switching_loop_settles_where_the_averaged_model_said_it_would_ring():
    """At the top of the averaged range the resonance gain is 5.95, and the switching loop holds."""
    row = _BY_CROSS[500.0]
    assert abs(row["resonance_gain"] - 5.95) < 0.01, row
    assert row["settled"] is True, row
    assert abs(row["settled_v"] - 5.0) < 0.002, row


def test_the_switching_loop_is_still_settling_where_the_averaged_gain_is_nineteen():
    """Past the averaged section's own range, and past a resonance gain that would ring itself up."""
    row = _BY_CROSS[2000.0]
    assert row["resonance_gain"] > 18.0, row
    assert row["settled"] is True, row
    assert abs(row["settled_v"] - 5.0) < 0.002, row


def test_the_ring_after_the_step_falls_as_the_crossover_rises():
    """A faster loop kills the tank's ring instead of letting it build, which is the whole answer."""
    settled = [r for r in _LOOP_SW if r["settled"] and r["crossover_hz"] > 0.0]
    ring = [r["ring_pp_v"] for r in settled]
    assert ring[0] > ring[-1], (ring[0], ring[-1])
    assert ring[0] > 3.0 * ring[-1], ring


def test_the_slow_row_is_reported_as_still_converging_and_not_as_unstable():
    row = _BY_CROSS[20.0]
    assert row["settled"] is False, row
    assert row["settled_v"] > 4.4, row          # it is on its way to the reference, not diverging

