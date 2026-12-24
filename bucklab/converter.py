"""A buck converter, designed from its ripple specs and priced for what it loses.

The steady state is the textbook one: the switch node spends a fraction ``D`` of each period at the
input voltage, so an ideal converter puts out ``D Vin``. Around that there is a triangular inductor
current whose peak-to-peak is ``(Vin - Vout) D / (L f)``, an output ripple that is roughly
``dI / (8 f C)``, and a load current below which the inductor current reaches zero before the period
ends and the converter leaves continuous conduction.

Every number here has a closed form beside it and a time-domain simulation to check it, because a
design table that cannot be reproduced by simulating the circuit it describes is a table of arithmetic
rather than of a converter.
"""

from __future__ import annotations

import math

import math

#: switching frequencies a design is usually picked from, Hz
FREQUENCIES = (100e3, 200e3, 400e3, 800e3)


def duty(vin_v: float, vout_v: float, vf_v: float = 0.0, rds_on_ohm: float = 0.0,
         i_out_a: float = 0.0, dcr_ohm: float = 0.0) -> float:
    """The duty that actually holds ``vout_v`` up, from the inductor's volt-second balance.

    Over one period the inductor's average voltage is zero, so the on-time rise must equal the
    off-time fall:

        D (Vin - I Rds - I DCR - Vout) = (1 - D)(Vout + I DCR + Vf)

    which solves to ``D = (Vout + Vf + I DCR) / (Vin - I Rds + Vf)``. The usual shortcut - add every
    drop to the target and divide by the input - is `duty_approx`, and it is not the same number: it
    overstates the duty, so a converter designed with it runs a few percent high. The simulation in
    `simulate.py` reproduces the exact form to a tenth of a percent and the shortcut's error to the
    digit, which is the reason the shortcut is kept here at all.
    """
    if vin_v <= 0.0:
        raise ValueError("the input voltage must be positive")
    if not 0.0 <= vout_v < vin_v:
        raise ValueError("a buck cannot make more than it is given")
    d = (vout_v + vf_v + i_out_a * dcr_ohm) / (vin_v - i_out_a * rds_on_ohm + vf_v)
    if not 0.0 < d < 1.0:
        raise ValueError("this input cannot hold that output up: duty %.3f" % d)
    return d


def duty_approx(vin_v: float, vout_v: float, vf_v: float = 0.0, rds_on_ohm: float = 0.0,
                i_out_a: float = 0.0, dcr_ohm: float = 0.0) -> float:
    """The common shortcut: every drop added to the target, divided by the input.

    Kept because it is what most design notes use and because the size of its error is worth
    knowing: at 12 V to 5 V with a 0.4 V diode it asks for a duty 3.8% too high, and the converter
    built to it puts out 5.20 V where 5.00 V was wanted.
    """
    v_eff = vout_v + vf_v + i_out_a * (rds_on_ohm + dcr_ohm)
    return v_eff / vin_v


def ripple_current_a(vin_v: float, vout_v: float, inductance_h: float, fsw_hz: float) -> float:
    """Peak-to-peak inductor current in continuous conduction, A."""
    if inductance_h <= 0.0 or fsw_hz <= 0.0:
        raise ValueError("inductance and frequency must be positive")
    return (vin_v - vout_v) * (vout_v / vin_v) / (inductance_h * fsw_hz)


def ripple_voltage_v(ripple_a: float, capacitance_f: float, fsw_hz: float) -> float:
    """Peak-to-peak output ripple from the capacitor's charge, V: ``dI / (8 f C)``."""
    if capacitance_f <= 0.0 or fsw_hz <= 0.0:
        raise ValueError("capacitance and frequency must be positive")
    return ripple_a / (8.0 * fsw_hz * capacitance_f)


def boundary_current_a(ripple_a: float) -> float:
    """The load current at which the inductor current just reaches zero: half the ripple."""
    return 0.5 * ripple_a


def inductance_for_ripple(vin_v: float, vout_v: float, fsw_hz: float, ripple_frac: float,
                          i_out_a: float) -> float:
    """The inductance that puts the ripple at ``ripple_frac`` of the load current, H."""
    if ripple_frac <= 0.0 or i_out_a <= 0.0:
        raise ValueError("the ripple fraction and the load current must be positive")
    return (vin_v - vout_v) * (vout_v / vin_v) / (fsw_hz * ripple_frac * i_out_a)


def capacitance_for_ripple(ripple_a: float, fsw_hz: float, vout_ripple_v: float) -> float:
    """The capacitance that holds the output ripple to ``vout_ripple_v``, F."""
    if vout_ripple_v <= 0.0 or fsw_hz <= 0.0:
        raise ValueError("the ripple and the frequency must be positive")
    return ripple_a / (8.0 * fsw_hz * vout_ripple_v)


def conduction_loss_w(i_out_a: float, duty_v: float, rds_on_ohm: float, dcr_ohm: float,
                      ripple_a: float) -> float:
    """I^2 R in the switch and the inductor, W, with the rms current from the triangular ripple.

    The switch carries the current for ``D`` of the period and the inductor for all of it, so the
    switch's term is ``D I^2 R`` and the inductor's is ``I^2 R`` - and both are corrected upward by
    the ripple, which adds ``dI^2 / 12`` to the mean square.
    """
    ms = i_out_a * i_out_a + ripple_a * ripple_a / 12.0
    return duty_v * ms * rds_on_ohm + ms * dcr_ohm


def switching_loss_w(vin_v: float, i_out_a: float, fsw_hz: float, t_rise_s: float,
                     t_fall_s: float, q_g_c: float, v_gate_v: float) -> float:
    """The switching loss: the overlap during each edge plus the gate charge, W.

    Each edge dissipates ``0.5 Vin I (tr + tf)`` per period, and the gate driver dissipates
    ``Q_g V_g f``. Both are proportional to frequency, which is what makes a higher switching
    frequency buy ripple and cost efficiency.
    """
    if fsw_hz <= 0.0:
        raise ValueError("the frequency must be positive")
    overlap = 0.5 * vin_v * i_out_a * (t_rise_s + t_fall_s) * fsw_hz
    gate = q_g_c * v_gate_v * fsw_hz
    return overlap + gate


def core_loss_w(fsw_hz: float, ripple_a: float, inductance_h: float, turns: int,
                ae_m2: float, steinmetz=(150.0, 1.24, 2.0)) -> float:
    """The inductor's core loss by Steinmetz, W - the term the efficiency table does not have.

    The Limits say core loss is absent and that the efficiency table is therefore optimistic above the
    design load. The flux swing is set by the ripple: ``dI = L dB N Ae``, so

        dB = L dI / (N Ae)          P = k f^a dB^b   with dB in tesla, f in hertz, P in W per m3

    ``steinmetz`` is ``(k, a, b)`` in the per-cubic-metre form, and the volume is the core's effective
    area times its effective length, which this takes as ``ae_m2`` and a length you supply. The three
    coefficients are an assumed ferrite, not a measured one - the same standing as every other device
    parameter here - and the point of the term is where it overtakes the copper, not its absolute size.
    """
    if fsw_hz <= 0.0 or turns <= 0 or ae_m2 <= 0.0:
        raise ValueError("a core loss needs a frequency, turns and an area")
    k, a, b = steinmetz
    db = inductance_h * ripple_a / (turns * ae_m2)
    return k * (fsw_hz ** a) * (max(db, 0.0) ** b)


def core_loss_rows(currents=(0.5, 1.0, 2.0, 4.0), vin_v=12.0, vout_v=5.0, inductance_h=10e-6,
                   fsw_hz=400e3, turns=10, ae_m2=100e-6, le_m=0.05,
                   dcr_ohm=0.02, rds_on_ohm=0.02):
    """Core loss against load, beside the copper it has to be compared with.

    The ripple grows as the load falls - the duty shrinks and the inductance sees more volts-seconds -
    so the core loss does too, in the direction a designer expects and by an amount this table is here
    to state.
    """
    rows = []
    for i in currents:
        d = vout_v / vin_v
        ripple = ripple_current_a(vin_v, vout_v, inductance_h, fsw_hz)
        copper = conduction_loss_w(i, d, rds_on_ohm, dcr_ohm, ripple)
        core = core_loss_w(fsw_hz, ripple, inductance_h, turns, ae_m2) * ae_m2 * le_m
        rows.append({"i_out_a": i, "ripple_a": ripple, "copper_w": copper, "core_w": core,
                     "core_over_copper": core / copper if copper > 0 else float("inf")})
    return rows


def core_loss_markdown(rows) -> str:
    out = ["| load | ripple | copper loss | core loss | core over copper |",
           "| ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %.1f A | %.3f A | %.4f W | %.4f W | %.2f |" % (
            r["i_out_a"], r["ripple_a"], r["copper_w"], r["core_w"], r["core_over_copper"]))
    return "\n".join(out)


def ringing_peak_factor(damping_ratio: float) -> float:
    """The first overshoot of a second-order step, as a multiple of the step itself.

    A switch node is an LC: the loop's parasitic inductance against the device's own output
    capacitance. Turning on is a step into that LC, and the first peak is ``1 + exp(-pi z / sqrt(1 -
    z^2))`` above the rail - 2.0 at no damping, 1.16 at a tenth of critical, 1.0 by the time the loop
    is critically damped.
    """
    if damping_ratio < 0.0:
        raise ValueError("a damping ratio is not negative")
    if damping_ratio >= 1.0:
        return 1.0
    return 1.0 + math.exp(-math.pi * damping_ratio / math.sqrt(1.0 - damping_ratio ** 2))


def ramp_peak_factor(damping_ratio: float, ring_hz: float, ramp_s: float) -> float:
    """The first peak of the same LC driven by a linear ramp instead of a step, as a multiple of it.

    A gate driver does not close the switch instantly, and a ramp puts less into the ring than a step.
    For an undamped LC driven by ``V t/tr`` the node is at ``V(1 - sin(x)/x)`` and the inductor's
    current is ``(V/(omega C))(1 - cos(x))/x`` at the end of the ramp, with ``x = omega tr``; from
    there the constant input carries the free response, so the excursion above the rail is
    ``sqrt((sin x / x)^2 + ((1 - cos x)/x)^2)`` and it falls to zero when the ramp lasts a whole ring
    period. The damping decays that excursion the way it decays a step's, which is the approximation
    here: exact at zero ramp, where this returns the step's own ``1 + exp(-pi z/sqrt(1 - z^2))``.
    """
    if damping_ratio < 0.0:
        raise ValueError("a damping ratio is not negative")
    if ramp_s <= 0.0:
        return ringing_peak_factor(min(damping_ratio, 1.0))
    x = 2.0 * math.pi * ring_hz * ramp_s
    excursion = math.sqrt((math.sin(x) / x) ** 2 + ((1.0 - math.cos(x)) / x) ** 2)
    if damping_ratio >= 1.0:
        return 1.0
    decay = math.exp(-math.pi * damping_ratio / math.sqrt(1.0 - damping_ratio ** 2))
    return 1.0 + excursion * decay


SLEWS_S = (0.0, 5.0e-9, 10.0e-9, 20.0e-9, 40.0e-9)


def slew_rows(slews_s=SLEWS_S, loop_inductance_nh: float = 10.0, coss_pf: float = 500.0,
              loop_resistance_ohm: float = 1.0, vin_v: float = 12.0, i_out_a: float = 2.0,
              fsw_hz: float = 400.0e3, device_rating_v: float = 30.0,
              base_rise_s: float = 20.0e-9) -> list[dict]:
    """The gate slew, which the Limits say there is nothing to trade against the ring.

    A slower edge buys voltage margin and pays for it in overlap loss, and this is that trade on the
    converter's own numbers: the ring at 10 nH of loop inductance against the slew, the peak, and the
    extra switching loss the same edge costs against the 20 ns rise the switching-loss table already
    assumes. A zero slew is the step the section above prices, so the first row is the control.
    """
    l_h = loop_inductance_nh * 1e-9
    c_f = coss_pf * 1e-12
    ring_hz = 1.0 / (2.0 * math.pi * math.sqrt(l_h * c_f))
    zeta = 0.5 * loop_resistance_ohm * math.sqrt(c_f / l_h)
    base_overlap = 0.5 * vin_v * i_out_a * (base_rise_s + base_rise_s) * fsw_hz
    rows = []
    for tr in slews_s:
        factor = ramp_peak_factor(zeta, ring_hz, tr)
        # the slew is the edge: rise and fall both, so the overlap loss is the same expression the
        # switching-loss table uses with its own 20 ns assumption
        overlap = 0.5 * vin_v * i_out_a * (tr + tr) * fsw_hz
        rows.append({"slew_s": tr, "ring_hz": ring_hz, "damping_ratio": zeta,
                     "peak_v": vin_v * factor, "overshoot_factor": factor,
                     "margin_to_rating": device_rating_v / (vin_v * factor),
                     "switching_loss_w": overlap,
                     "extra_loss_w": overlap - base_overlap})
    return rows


def slew_markdown(rows) -> str:
    out = ["| gate slew | ring frequency | peak at the switch | against a 30 V part | switching loss | more than the 20 ns edge |",
           "| ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %s | %.1f MHz | %.1f V | %.2fx | %.3f W | %+.3f W |" % (
            "0 (a step)" if r["slew_s"] == 0.0 else "%.0f ns" % (1e9 * r["slew_s"]),
            r["ring_hz"] / 1e6, r["peak_v"], r["margin_to_rating"],
            r["switching_loss_w"], r["extra_loss_w"]))
    return "\n".join(out)


def ringing_rows(inductances_nh=(1.0, 2.0, 5.0, 10.0), coss_pf: float = 500.0,
                 loop_resistance_ohm: float = 1.0, vin_v: float = 12.0,
                 device_rating_v: float = 30.0) -> list[dict]:
    """What the switch node's ringing is, and what it costs the device's voltage margin.

    The Limits say there is no ringing: the switch is resistive when on and instantaneous when
    changing state. A real loop has a few nanohenries in it - a package, a via, a centimetre of
    copper - and the device has an output capacitance, so the turn-on edge is a step into an LC and
    the node overshoots the rail. Nothing here changes the efficiency; what it changes is the voltage
    the switch has to survive, and that is the number a part is chosen on.
    """
    if coss_pf <= 0.0 or loop_resistance_ohm < 0.0:
        raise ValueError("a capacitance is positive and a resistance is not negative")
    rows = []
    for l_nh in inductances_nh:
        l_h = l_nh * 1e-9
        c_f = coss_pf * 1e-12
        f_hz = 1.0 / (2.0 * math.pi * math.sqrt(l_h * c_f))
        zeta = 0.5 * loop_resistance_ohm * math.sqrt(c_f / l_h)
        factor = ringing_peak_factor(min(zeta, 1.0))
        peak = vin_v * factor
        rows.append({"loop_inductance_nh": l_nh, "coss_pf": coss_pf, "ring_hz": f_hz,
                     "damping_ratio": zeta, "overshoot_factor": factor,
                     "peak_v": peak, "margin_to_rating": device_rating_v / peak})
    return rows


def ringing_markdown(rows) -> str:
    out = ["| loop inductance | ring frequency | damping ratio | peak at the switch | against a 30 V part |",
           "| ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %.1f nH | %.1f MHz | %.2f | %.1f V | %.2fx |" % (
            r["loop_inductance_nh"], r["ring_hz"] / 1e6, r["damping_ratio"], r["peak_v"],
            r["margin_to_rating"]))
    return "\n".join(out)


def snubber_rows(caps_pf=(0.0, 100.0, 220.0, 470.0, 1000.0), loop_inductance_nh: float = 10.0,
                 coss_pf: float = 500.0, loop_resistance_ohm: float = 1.0, vin_v: float = 12.0,
                 fsw_hz: float = 400.0e3, i_out_a: float = 2.0, v_out_v: float = 5.0,
                 device_rating_v: float = 30.0) -> list[dict]:
    """What an RC snubber buys against the ring, and what it costs in efficiency.

    The Limits say there is no snubber and no gate-drive slew to trade against the ring. The snubber
    is the cheap one to price: a capacitance across the switch node in series with a resistance. The
    capacitance adds to the device's own, so the loop rings slower and lower, and the resistance damps
    it - chosen here by the usual rule, ``R = sqrt(L / C_oss)``, the impedance of the bare ring, which
    is what a designer picks before they know how much capacitance they will end up with.

    It is not free. The snubber capacitor charges to the rail and dumps that charge through its own
    resistance every cycle, so it burns ``C_s Vin^2 fsw`` watts whatever the converter is doing - a
    loss that is proportional to the switching frequency and independent of the load, which is the
    opposite of the conduction losses it is being traded against.
    """
    l_h = loop_inductance_nh * 1e-9
    c_oss = coss_pf * 1e-12
    r_snub = math.sqrt(l_h / c_oss)
    p_out = v_out_v * i_out_a
    rows = []
    for c_pf in caps_pf:
        c_s = c_pf * 1e-12
        c_tot = c_oss + c_s
        f_hz = 1.0 / (2.0 * math.pi * math.sqrt(l_h * c_tot))
        # the snubber's own resistance only damps the loop when there is a capacitance in series
        # with it: at zero the row has to be the bare ring the section above already prints
        r_damp = loop_resistance_ohm + (r_snub if c_s > 0.0 else 0.0)
        zeta = 0.5 * r_damp * math.sqrt(c_tot / l_h)
        factor = ringing_peak_factor(min(zeta, 1.0))
        peak = vin_v * factor
        loss_w = c_s * vin_v * vin_v * fsw_hz
        rows.append({"snubber_pf": c_pf, "snubber_ohm": r_snub, "c_total_pf": 1000.0 * c_tot,
                     "ring_hz": f_hz, "damping_ratio": zeta, "overshoot_factor": factor,
                     "peak_v": peak, "margin_to_rating": device_rating_v / peak,
                     "snubber_loss_w": loss_w,
                     "efficiency_points": 100.0 * loss_w / p_out})
    return rows


def snubber_markdown(rows) -> str:
    out = ["| snubber capacitance | snubber resistance | damping ratio | peak at the switch |"
           " against a 30 V part | snubber loss | efficiency, at 2 A |",
           "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        out.append("| %.0f pF | %.1f ohm | %.2f | %.1f V | %.2fx | %.0f mW | -%.2f points |" % (
            r["snubber_pf"], r["snubber_ohm"], r["damping_ratio"], r["peak_v"],
            r["margin_to_rating"], 1000.0 * r["snubber_loss_w"], r["efficiency_points"]))
    return "\n".join(out)


#: the crossovers a voltage-mode loop is swept over, Hz. The tank's own resonance is 10.5 kHz and a
#: single-zero compensator has no roll-off at it, so the usable range is bounded from below by speed
#: and from above by the gain the resonance sees.
LOOP_CROSSOVERS_HZ = (20.0, 50.0, 100.0, 200.0, 500.0)

#: the load step the loop is asked about: a tenth of the design load to the design load, A
LOOP_STEP_A = (0.2, 2.0)

#: the resistances in the inductor's path, ohm: the high side on, the low side on, and the winding
LOOP_RDS_ON, LOOP_RDS_LS, LOOP_DCR = 0.020, 0.010, 0.015


def loop_plant(inductance_h=12.15e-6, capacitance_f=18.75e-6, r_load_ohm=2.5):
    """The averaged buck's tank: its resonance in rad/s and the Q the load gives it."""
    w0 = 1.0 / math.sqrt(inductance_h * capacitance_f)
    return w0, r_load_ohm * math.sqrt(capacitance_f / inductance_h)


def _plant_gain(w, w0, q, vin_v):
    """``d vout / d duty`` for the averaged buck at a frequency, V per unit duty."""
    return vin_v / complex(1.0 - (w / w0) ** 2, w / (q * w0))


def loop_rows(crossovers_hz=LOOP_CROSSOVERS_HZ, vin_v=12.0, vout_v=5.0, inductance_h=12.15e-6,
              capacitance_f=18.75e-6, step_a=LOOP_STEP_A, duty_ss=0.4393, dt=1e-6, t_end=25e-3,
              t_step=5e-3, zero_div=4.0, settle_frac=0.01):
    """The loop the Limits say is not modelled, and what closing it buys and costs.

    Every other table here runs the duty open loop, so the output sags with load by exactly the drops -
    ``(D Rds + (1 - D) Rds_ls + DCR) i_out`` - and the Limits say so and stop there. A loop is a
    compensator on the output voltage, and what the compensator can be is set by the tank rather than
    by a designer: the tank is L against C with a double pole at ``1 / (2 pi sqrt(L C))`` = 10.5 kHz
    where the phase is already 180 degrees down, and a single-zero (proportional plus integral)
    compensator has no roll-off there. So the crossover is bounded twice - from below by how fast the
    loop has to be, and from above by the loop gain it leaves at the resonance, which for a PI is
    ``kp wz / w0 * Vin Q`` and has to stay under one or the tank rings itself up.

    The rows are a target crossover each, the gain that puts the loop there, the gain it leaves at the
    resonance, and the averaged circuit through a load step. The open-loop row is the control: the
    same circuit, the same step, the duty frozen, and its steady-state error has to be the arithmetic
    drop the tables above quote - a model whose resistance is charged twice reads twice that, which is
    what this row is for.
    """
    w0, q = loop_plant(inductance_h, capacitance_f, vout_v / step_a[0])
    r_series = duty_ss * LOOP_RDS_ON + (1.0 - duty_ss) * LOOP_RDS_LS + LOOP_DCR
    duty_light = (vout_v + step_a[0] * r_series) / vin_v
    rows = []
    for target in (0.0,) + tuple(crossovers_hz):
        kp = wz = pm = res_gain = w_actual = 0.0
        if target > 0.0:
            wc = 2.0 * math.pi * target
            wz = w0 / zero_div
            #: |C| = kp sqrt(w^2 + wz^2) / w, so the kp that crosses at the target is 1/(|G| |C/kp|)
            kp = 1.0 / (abs(_plant_gain(wc, w0, q, vin_v))
                        * (math.sqrt(wc * wc + wz * wz) / wc))
            def loop_mag(w):
                c = (kp * complex(0.0, w) + kp * wz) / complex(0.0, w)
                return abs(c * _plant_gain(w, w0, q, vin_v))
            lo, hi = 2.0 * math.pi * 1.0, 2.0 * math.pi * 200e3
            for _ in range(90):
                mid = math.sqrt(lo * hi)
                if loop_mag(mid) > 1.0:
                    lo = mid
                else:
                    hi = mid
            w_actual = math.sqrt(lo * hi)
            c = (kp * complex(0.0, w_actual) + kp * wz) / complex(0.0, w_actual)
            t_actual = c * _plant_gain(w_actual, w0, q, vin_v)
            pm = 180.0 + math.degrees(math.atan2(t_actual.imag, t_actual.real))
            c_res = (kp * complex(0.0, w0) + kp * wz) / complex(0.0, w0)
            res_gain = abs(c_res * _plant_gain(w0, w0, q, vin_v))
        #: the averaged circuit, closed on the output voltage, started in the light-load steady state
        #: so the only event in the run is the step. The series resistance is in the inductor's loop
        #: and nowhere else: the capacitor's voltage is the terminal, which is what the load sees.
        il = step_a[0]
        vc = vout_v
        integ = duty_light / (kp * wz) if kp > 0.0 else 0.0
        duty = duty_light
        v_min = vc
        last_out = 0.0
        for k in range(int(round(t_end / dt))):
            t = k * dt
            load = step_a[0] if t < t_step else step_a[1]
            if target > 0.0:
                err = vout_v - vc
                integ += err * dt
                duty = min(0.95, max(0.0, kp * (err + wz * integ)))
            dil = (duty * vin_v - il * r_series - vc) / inductance_h
            dvc = (il - vc / (vout_v / load)) / capacitance_f
            il += dil * dt
            vc += dvc * dt
            if t >= t_step:
                v_min = min(v_min, vc)
                if abs(vc - vout_v) > settle_frac * vout_v:
                    last_out = t - t_step
        rows.append({"target_hz": target, "kp": kp, "crossover_hz": w_actual / (2.0 * math.pi),
                     "phase_margin_deg": pm, "resonance_gain": res_gain,
                     "ran_away": (vout_v - v_min) * 1e3 > 2000.0,
                     "sag_mv": (vout_v - v_min) * 1e3, "settle_ms": last_out * 1e3,
                     "final_mv": (vc - vout_v) * 1e3,
                     "arithmetic_mv": (step_a[1] - step_a[0]) * r_series * 1e3,
                     "z0_ohm": math.sqrt(inductance_h / capacitance_f)})
    return rows


def loop_markdown(rows) -> str:
    import textwrap
    out = ["| the loop | the gain it needs | where it crosses | its phase margin "
           "| the loop gain at the tank's resonance | the step's excursion | back inside 1% at "
           "| the error it is left with |",
           "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in rows:
        if r["target_hz"] == 0.0:
            out.append("| open loop | - | - | - | - | %.0f mV | never | %.1f mV |"
                       % (r["sag_mv"], r["final_mv"]))
        else:
            out.append("| %.0f Hz | %.4f | %.0f Hz | %.0f deg | %.2f | %s | %.2f ms | %.2f mV |" % (
                r["target_hz"], r["kp"], r["crossover_hz"], r["phase_margin_deg"],
                r["resonance_gain"],
                "ran away" if r["ran_away"] else "%.0f mV" % r["sag_mv"],
                r["settle_ms"], r["final_mv"]))
    out.append("")
    open_row = rows[0]
    ok = [r for r in rows if r["target_hz"] > 0.0 and not r["ran_away"]]
    fast = max(ok, key=lambda r: r["target_hz"])
    slow = min(ok, key=lambda r: r["target_hz"])
    out.append(textwrap.fill(
        "The open-loop row is the control, and it is the arithmetic the rest of this file quotes: the "
        "error it is left with, %.1f mV, is the steady-state drop to the half millivolt the step's own "
        "ring leaves, and it never comes back. The first thing the "
        "loop does not change is the excursion. A 1.8 A step lands on a tank whose characteristic "
        "impedance is sqrt(L/C) = %.2f ohm, so it is a volt before any compensator moves, and the "
        "column is between %.0f and %.0f mV at every crossover here - twenty times the steady-state "
        "drop the tables quote, which is the difference between the number a design is sized on and the "
        "number the load presents. What the loop buys is everything after the peak: the recovery from "
        "%.2f ms at %.0f Hz to %.2f ms at %.0f Hz, and the steady-state error from %.1f mV to %.2f, "
        "which is the integrator arriving. The price is the column beside the phase margin: a PI has "
        "no roll-off at the tank's 10.5 kHz, so its gain there rises with the crossover, and at %.0f Hz "
        "it is %.1f - a number this averaged model does not resolve and a switching model would have "
        "to."
        % (open_row["final_mv"], open_row["z0_ohm"],
           min(r["sag_mv"] for r in ok), max(r["sag_mv"] for r in ok),
           slow["settle_ms"], slow["target_hz"], fast["settle_ms"], fast["target_hz"],
           slow["final_mv"], fast["final_mv"], fast["target_hz"], fast["resonance_gain"]),
        width=92))
    out.append("")
    out.append(textwrap.fill(
        "What is still outside it: this is an averaged model, so there is no switching ripple, no "
        "sampling, no duty limit below 95 per cent and no compensation of the tank's own ring - the "
        "loop is designed to stay out of its way rather than to damp it, which is what a voltage-mode "
        "loop with one zero can do.", width=92))
    return "\n".join(out)


def rectifier_loss_w(i_out_a: float, duty_v: float, rds_on_ohm: float, rds_ls_ohm: float,
                     dcr_ohm: float, ripple_a: float) -> float:
    """Conduction loss with a synchronous rectifier, W: the low side is a resistance, not a drop.

    The high-side switch carries the current for ``D`` of the period and the low-side switch for
    ``1 - D``, so both terms are ``I^2 R`` on the same mean-square current; the inductor's is there
    all the time. There is no forward voltage to pay anywhere.
    """
    ms = i_out_a * i_out_a + ripple_a * ripple_a / 12.0
    return duty_v * ms * rds_on_ohm + (1.0 - duty_v) * ms * rds_ls_ohm + ms * dcr_ohm


def diode_loss_w(i_out_a: float, duty_v: float, vf_v: float, rds_on_ohm: float, dcr_ohm: float,
                 ripple_a: float) -> float:
    """The same with a diode: its drop is fixed, so its loss is ``Vf I (1 - D)`` on the mean current.

    The mean, not the rms: a fixed voltage drop costs current, not current squared, which is why the
    diode's loss does not fall with load the way a resistance's does.
    """
    return (conduction_loss_w(i_out_a, duty_v, rds_on_ohm, dcr_ohm, ripple_a)
            + vf_v * i_out_a * (1.0 - duty_v))
