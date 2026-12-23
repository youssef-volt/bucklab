"""The converter in the time domain: two states, three phases, and a diode that will not go backwards.

The closed forms in `converter.py` are the textbook ones, and the only way to know they describe the
circuit they claim to is to run that circuit and compare. This integrates the inductor current and the
output voltage over many switching periods: the switch closed, the switch open with the diode carrying
the current, and - once the current reaches zero - neither conducting, which is discontinuous
conduction and is where a light load stops behaving like the continuous form.

The integrator is classical RK4 at a step fine enough that halving it changes nothing at the printed
precision; `step_check` measures that rather than asserting it.

Two details decide whether the answer is the circuit's or the transient's. The run starts at the
analytic steady state rather than at a guess, because a lossless-ish LC tank rings for hundreds of
periods and a one-period window would report the ring's slope as a steady-state number. And the
averages are taken over many whole periods while the ripple is taken over one, because a converter
whose loop is open can beat against its own resonance.
"""

from __future__ import annotations


def steady_vout(vin_v, duty_v, i_out_a=0.0, rds_on_ohm=0.0, dcr_ohm=0.0, vf_v=0.0):
    """The output voltage the volt-second balance gives for this duty, V."""
    return duty_v * (vin_v - i_out_a * rds_on_ohm) - i_out_a * dcr_ohm - (1.0 - duty_v) * vf_v


def run(vin_v: float, duty_v: float, inductance_h: float, capacitance_f: float, fsw_hz: float,
        i_out_a: float, rds_on_ohm: float = 0.0, dcr_ohm: float = 0.0, vf_v: float = 0.0,
        settle_periods: int = 2000, settle_steps: int = 400, measure_periods: int = 20,
        steps_per_period: int = 1000, trace: bool = False, rds_ls_ohm: float | None = None,
        solve_steady: bool = True,
        l_sat_a: float | None = None, c_esr_ohm: float = 0.0,
        dead_time_s: float = 0.0, dead_time_high_s: float | None = None,
        body_diode_vf_v: float = 0.7, q_rr_c: float = 0.0):
    """Integrate the converter and report what the last periods did.

    The run settles at a coarse step - the tank's ring is slow and its amplitude is what matters -
    and then measures at a fine one, so the step size is spent where the answer is read rather than
    where the transient is dying. Returns the mean output voltage and mean input current over the
    last `measure_periods` periods,
    the peak-to-peak ripple of the inductor current and of the output voltage over the final period,
    and whether the current reached zero in it - the difference between continuous and
    discontinuous conduction.

    ``l_sat_a`` makes the inductor saturate: its inductance falls as ``L0 / (1 + (i / l_sat)^2)``, so at
    the saturation current the core has half the inductance it is designed with. That is the smooth
    form of a knee rather than a datasheet curve, and it is the one thing in the Limits' inductor
    entry that changes a design decision rather than a number: the ripple is inversely proportional to
    L, so a core that saturates at the design current grows the ripple that saturates it further.

    ``c_esr_ohm`` puts a resistance in series with the output capacitor. The capacitor's own voltage
    is unchanged by it - a series resistance carries no mean current, so the mean output does not
    move - but the terminal the load sees is ``vc + ESR (iL - iout)``, which is the ripple the
    datasheet's ESR term is about, and the current through it dissipates ``ESR i^2``. Off at zero,
    and then every number is the one this file already reported.

    ``dead_time_s`` puts a gap between the two switches of a synchronous rectifier: for that long
    after the high side turns off, and again after the low side turns off, neither switch is on and
    the inductor current freewheels through a body diode. ``dead_time_high_s`` sets the first gap
    separately, so an asymmetric driver can be priced; it defaults to the same. During the low-side
    gap the node sits at ``-vf`` and during the high-side gap at ``vin + vf``, which is why a
    symmetric dead time costs volt-seconds but an asymmetric one shifts the output as well. The
    model assumes the current is positive through the gap, which is true above the design load and
    not true at no load. Zero is no gap at all, and then every number is the one this file reported.

    ``rds_ls_ohm`` swaps the diode for a synchronous rectifier: the off-time drop becomes a
    resistance rather than a fixed forward voltage, and the low-side switch conducts in both
    directions, so the inductor current may go negative and the converter stays in continuous
    conduction at any load. There is no dead time and no body-diode drop in this model, which is the
    same optimism the diode case already carries. The input current is still counted only while the
    high-side switch is on, so energy pushed back into the input during the off-time is not credited:
    at these duties the current is positive almost all of the off-time, and the bench says so.
    """
    if inductance_h <= 0.0 or capacitance_f <= 0.0 or fsw_hz <= 0.0:
        raise ValueError("L, C and f must be positive")
    if not 0.0 < duty_v < 1.0:
        raise ValueError("the duty must be inside (0, 1)")
    if steps_per_period < 10:
        raise ValueError("at least ten steps per period")
    period = 1.0 / fsw_hz
    dt = period / steps_per_period
    on_steps = int(round(duty_v * steps_per_period))
    sync = rds_ls_ohm is not None
    dead_hi_s = dead_time_s if dead_time_high_s is None else dead_time_high_s
    if (dead_time_s > 0.0 or dead_hi_s > 0.0) and not sync:
        raise ValueError("a diode converter has no dead time to add")
    v_off = (i_out_a * rds_ls_ohm) if sync else vf_v
    il = i_out_a
    vc = steady_vout(vin_v, duty_v, i_out_a, rds_on_ohm, dcr_ohm, v_off)

    def inductance(il):
        if l_sat_a is None:
            return inductance_h
        return inductance_h / (1.0 + (il / l_sat_a) ** 2)

    def deriv(il, vc, on, dead=None):
        l_now = inductance(il)
        if dead:
            # neither switch is on, so the current finds a body diode. A positive current is pulled
            # out of the node, which puts the node one drop below ground through the low-side diode;
            # a negative one pushes charge into the node, which puts it one drop above the input
            # through the high-side diode.
            if il >= 0.0:
                return ((-vc - il * dcr_ohm - body_diode_vf_v) / l_now,
                        (il - i_out_a) / capacitance_f)
            return ((vin_v + body_diode_vf_v - vc - il * dcr_ohm) / l_now,
                    (il - i_out_a) / capacitance_f)
        if on:
            dil = (vin_v - vc - il * (rds_on_ohm + dcr_ohm)) / l_now
        elif sync:
            dil = (-vc - il * (dcr_ohm + rds_ls_ohm)) / l_now
        elif il > 0.0:
            dil = (-vc - il * dcr_ohm - vf_v) / l_now
        else:
            dil = 0.0
        return dil, (il - i_out_a) / capacitance_f

    def advance(il, vc, on, h, dead=False):
        if not on and not dead and il <= 0.0 and not sync:
            return 0.0, vc - i_out_a * h / capacitance_f
        k1 = deriv(il, vc, on, dead)
        k2 = deriv(il + 0.5 * h * k1[0], vc + 0.5 * h * k1[1], on, dead)
        k3 = deriv(il + 0.5 * h * k2[0], vc + 0.5 * h * k2[1], on, dead)
        k4 = deriv(il + h * k3[0], vc + h * k3[1], on, dead)
        nxt_il = il + h * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]) / 6.0
        nxt_vc = vc + h * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]) / 6.0
        if not on and nxt_il < 0.0 and not sync:
            nxt_il = 0.0
        return nxt_il, nxt_vc

    def phases(n_steps):
        hi_dead = int(round(dead_hi_s / period * n_steps))
        lo_dead = int(round(dead_time_s / period * n_steps))
        on = int(round(duty_v * n_steps))

        def phase(i):
            # 0 high side on, 1 low-side body diode, 2 low side on, 3 high-side body diode
            k = i % n_steps
            if k < on - hi_dead:
                return 0
            if k < on:
                return 1
            if k < n_steps - lo_dead:
                return 2
            return 3
        return phase

    def split(ph):
        # ``on`` means the high-side switch is on, which is the only phase that draws input current;
        # the low-side phase is the "off" branch of the same inductor equation. During a dead gap
        # the current decides which body diode carries it, so the gap is flagged and the sign of the
        # current picks the diode inside ``deriv``.
        return ph == 0, (ph == 1 or ph == 3)

    def integrate(state, n_periods, n_steps):
        il, vc = state
        dt = period / n_steps
        phase = phases(n_steps)
        for i in range(n_periods * n_steps):
            on, dead = split(phase(i))
            il, vc = advance(il, vc, on, dt, dead)
        return il, vc

    def one_period(state, n_steps):
        il_s, vc_s = state
        h = period / n_steps
        phase = phases(n_steps)
        for i in range(n_steps):
            on, dead = split(phase(i))
            il_s, vc_s = advance(il_s, vc_s, on, h, dead)
        return il_s, vc_s

    def periodic_state(n_steps, iters=12, tol=1e-11):
        """The state a period returns to, by Newton on the period map.

        Settling into it instead is what made the step size decide the answer: the tank ring is
        barely damped (no ESR on the capacitor), so a zero-state start still carries a residual after
        thousands of periods, and whichever residual a fixed settle window catches is what the last
        period then measures. Solving the map removes the transient rather than waiting it out.
        """
        s = [il, vc]
        for _ in range(iters):
            p = one_period(s, n_steps)
            f = [p[0] - s[0], p[1] - s[1]]
            if abs(f[0]) < tol and abs(f[1]) < tol:
                return s, True
            ei = 1e-7 * max(1.0, abs(s[0]))
            ev = 1e-7 * max(1.0, abs(s[1]))
            pi = one_period((s[0] + ei, s[1]), n_steps)
            pv = one_period((s[0], s[1] + ev), n_steps)
            a11 = (pi[0] - p[0]) / ei - 1.0
            a21 = (pi[1] - p[1]) / ei
            a12 = (pv[0] - p[0]) / ev
            a22 = (pv[1] - p[1]) / ev - 1.0
            det = a11 * a22 - a12 * a21
            if det == 0.0:
                return s, False
            d0 = (a22 * f[0] - a12 * f[1]) / det
            d1 = (-a21 * f[0] + a11 * f[1]) / det
            s = [s[0] - d0, s[1] - d1]
            if abs(d0) < tol and abs(d1) < tol:
                return s, True
        return s, False

    steady_solved = False
    if solve_steady:
        solved, ok = periodic_state(steps_per_period)
        if ok:
            il, vc = solved
            steady_solved = True
    if not steady_solved:
        il, vc = integrate((il, vc), settle_periods, settle_steps)

    n_steps = steps_per_period
    dt = period / n_steps
    on_steps = int(round(duty_v * n_steps))
    s_il = s_vc = s_in = 0.0
    n = 0
    il_lo = il_hi = il
    vc_lo = vc_hi = vc
    vt_lo = vt_hi = vc
    sum_i2_esr = 0.0
    sum_body = 0.0
    phase = phases(n_steps)
    trace_t, trace_il, trace_vc = [], [], []
    total = measure_periods * n_steps
    last_from = total - n_steps
    for i in range(total):
        ph = phase(i)
        on, dead = split(ph)
        if dead:
            sum_body += body_diode_vf_v * abs(il) * dt
        il, vc = advance(il, vc, on, dt, dead)
        s_il += il
        s_vc += vc
        if ph == 0:
            s_in += il
        n += 1
        if i >= last_from:
            il_lo, il_hi = min(il_lo, il), max(il_hi, il)
            vc_lo, vc_hi = min(vc_lo, vc), max(vc_hi, vc)
            vt = vc + c_esr_ohm * (il - i_out_a)
            vt_lo, vt_hi = min(vt_lo, vt), max(vt_hi, vt)
            sum_i2_esr += (il - i_out_a) ** 2
        if trace:
            trace_t.append((i + 1) * dt)
            trace_il.append(il)
            trace_vc.append(vc)
    out = {
        "vout_mean_v": s_vc / n,
        "i_in_mean_a": s_in / n,
        "i_l_mean_a": s_il / n,
        "vout_ripple_v": (vt_hi - vt_lo) if c_esr_ohm else (vc_hi - vc_lo),
        "vcap_ripple_v": vc_hi - vc_lo,
        "c_esr_ohm": c_esr_ohm,
        "esr_loss_w": c_esr_ohm * sum_i2_esr / n_steps,
        "il_ripple_a": il_hi - il_lo,
        "il_min_a": il_lo,
        "dcm": il_lo <= 1e-9,
        "settle_periods": settle_periods,
        "settle_steps": settle_steps,
        "steady_solved": steady_solved,
        "steps_per_period": steps_per_period,
        "measured_periods": measure_periods,
        "dead_time_s": dead_time_s, "dead_time_high_s": dead_hi_s,
        "body_diode_loss_w": sum_body / (measure_periods * period),
        #: the low side's body diode is conducting during the dead time, and when the high side turns
        #: on it has to sweep that junction's stored charge out at the input voltage. The charge is a
        #: property of the diode, so the loss is Q_rr * Vin per cycle - one number per cycle, not a
        #: waveform: this model does not put the recovery current into the trace, and it is priced
        #: here instead. Zero charge is zero loss and leaves every other number in this repository
        #: exactly where it was.
        "rr_loss_w": q_rr_c * vin_v * fsw_hz,
    }
    if trace:
        out.update({"t": trace_t, "il": trace_il, "vout": trace_vc})
    return out


def step_check(vin_v=12.0, duty_v=0.4393, inductance_h=12.15e-6, capacitance_f=18.75e-6,
               fsw_hz=400e3, i_out_a=2.0, steps=(500, 1000, 2000)):
    """The same run at three step sizes: a number the mesh decides is not a number."""
    out = []
    for n in steps:
        r = run(vin_v, duty_v, inductance_h, capacitance_f, fsw_hz, i_out_a,
                rds_on_ohm=0.020, dcr_ohm=0.015, vf_v=0.40, settle_periods=1500,
                settle_steps=400, measure_periods=20, steps_per_period=n)
        out.append({"steps": n, **r})
    return out
