# bucklab

A buck converter designed from its ripple specs, priced for what it loses, and checked against a
time-domain simulation of the circuit it claims to describe.

`bucklab` takes an input and output voltage, a load and a switching frequency and returns the
inductor and capacitor that meet a ripple target, the conduction and switching losses, and the
efficiency. Every closed form has a simulation beside it: the same converter is integrated period by
period with the switch, the diode and the load, and the two are compared in the tables below. Where
they disagree, the disagreement is stated rather than averaged away.

## Run it

```
python3 bench.py          # recompute every number below, rewrite the README tables and docs/index.html
python3 -m pytest -q      # the checks, against the closed forms and the simulation
```

`bench.py` is the only writer. It designs the converter, simulates it, writes `results/bench.json`,
`figures/buck.png` and `docs/index.html`, and replaces the marked blocks in this file. To reproduce
the committed state from nothing:

```
rm -rf results figures docs/index.html
python3 bench.py
git status --short          # must be empty
```

## The design

12 V to 5 V, 2 A, 30% current ripple, 10 mV output ripple, a 0.4 V diode, 20 mOhm in the switch and
15 mOhm in the inductor.

<!-- design:start -->
| switching frequency | inductor | capacitor | current ripple | switching loss |
| ---: | ---: | ---: | ---: | ---: |
| 100 kHz | 48.6 uH | 75.0 uF | 0.60 A | 0.03 W |
| 200 kHz | 24.3 uH | 37.5 uF | 0.60 A | 0.06 W |
| 400 kHz | 12.2 uH | 18.8 uF | 0.60 A | 0.11 W |
| 800 kHz | 6.1 uH | 9.4 uF | 0.60 A | 0.23 W |
<!-- design:end -->

Doubling the switching frequency halves both the inductor and the capacitor, and doubles the
switching loss: at 400 kHz the converter gives up 0.11 W to the edges and the gate, which is 1.1% of
the 10 W it delivers. That trade is the whole reason the frequency is a design choice rather than a
default.

## The duty, exactly and approximately

Most design notes add every drop to the target output and divide by the input. That is not the
volt-second balance, and the difference is not a rounding error.

<!-- approx:start -->
| duty source | duty | output voltage it gives |
| --- | ---: | ---: |
| volt-second balance | 0.4393 | 5.0000 V |
| drops added to the target | 0.4558 | 5.2041 V |
<!-- approx:end -->

The shortcut asks for a duty 3.8% too high, so a converter built to it runs at 5.20 V where 5.00 V
was wanted. The exact form comes from setting the inductor's on-time volt-seconds equal to its
off-time volt-seconds, and it is what the simulation reproduces.

## Closed form against the circuit

<!-- closed_vs_sim:start -->
| quantity | closed form | simulation | difference |
| --- | ---: | ---: | ---: |
| output voltage | 5.0000 V | 4.9954 V | -0.09% |
| inductor ripple | 0.6263 A | 0.6290 A | +0.43% |
| output ripple | 0.01044 V | 0.02518 V | +141.27% |
<!-- closed_vs_sim:end -->

The output voltage agrees to a tenth of a percent and the inductor ripple to four tenths. The output
ripple does not agree at all: the simulation reports 2.4 times what `dI / (8 f C)` says. That formula
is a sizing formula - it treats the capacitor's current as a symmetric triangle into a pure
capacitance - and it is the right number to size the capacitor with. It is not the ripple an open
loop actually has, because the tank here is barely damped: with 35 mOhm of series resistance and this
L and C the quality factor is about 23, and the ring the switching edges excite takes hundreds of
periods to die. Nothing in the formula has a term for that, and nothing in the circuit damps it. The
step table below shows the same quantity moving by a factor of two with the step size, which is the
signature of a number that is being read off a ring rather than off a period.

The ideal-ripple formula `(Vin - Vout) D / (L f)` uses the ideal duty. With a diode in the return
path the real duty is higher and the real ripple is 0.629 A where the ideal form says 0.600 A, so a
design aimed at 30% ripple lands at 31%.

## Efficiency and the conduction boundary

Below half the ripple current the inductor current reaches zero before the period ends, the diode
stops conducting, and the converter leaves continuous conduction. The output voltage then rises,
because the duty no longer sets it alone: at a tenth of the design load this converter, running open
loop at the duty it needs for 2 A, puts out 8.37 V instead of 5 V. That is not a fault in the model,
it is what a fixed duty does when the load stops drawing the current the duty was chosen for, and it
is the reason a converter has a feedback loop at all.

Efficiency peaks in the middle and falls at both ends. At full load the conduction loss dominates and
the diode's 0.4 V costs 8% of the output; at light load the switching loss and the gate charge, both
proportional to frequency, are spread over less output power.

<!-- efficiency:start -->
| load | output voltage | conduction | efficiency |
| ---: | ---: | :--- | ---: |
| 0.1 A | 8.365 V | discontinuous | 97.9% |
| 0.2 A | 6.377 V | discontinuous | 96.5% |
| 0.5 A | 4.993 V | continuous | 97.8% |
| 1.0 A | 4.995 V | continuous | 95.5% |
| 2.0 A | 4.995 V | continuous | 95.1% |
| 3.0 A | 4.997 V | continuous | 94.1% |
<!-- efficiency:end -->

## The step size is not a free parameter

<!-- steps:start -->
| steps per period | output voltage | inductor ripple | output ripple |
| ---: | ---: | ---: | ---: |
| 500 | 5.0082 V | 0.6279 A | 0.01048 V |
| 1000 | 4.9954 V | 0.6290 A | 0.02518 V |
| 2000 | 5.0018 V | 0.6284 A | 0.01310 V |
<!-- steps:end -->

## The figure

![the inductor current over one switching period, and efficiency against load](figures/buck.png)

## Tests

`tests/` checks the closed forms against the simulation at the design point and at three others,
checks the monotonicity the design formulas promise (more inductance, less ripple), checks the
boundary against the simulation's own discontinuous flag, and compares every table in this file
against what the code produces now, line by line. A README number that the code can no longer make
fails the suite.

## Limits

These are the assumptions the model stops at. Each is a place where the numbers above are wrong in a
known direction, and each is a candidate for the next improvement.

- The switch is resistive when on and instantaneous when changing state, apart from the linear
  overlap used for the switching loss. There is no ringing, no reverse recovery, and no dead time.
- The diode is a fixed forward drop. A synchronous rectifier would replace it with a resistance and
  remove most of the 0.4 V, which at 5 V out is 8% of the output.
- The inductor is linear and lossless apart from its series resistance. Saturation, core loss and the
  capacitance's ESR are all absent, so the efficiency table is optimistic above the design load.
- The feedback loop is not modelled. The duty is fixed open loop, so the output voltage sags with
  load exactly as the drops say it should, and there is no compensation to hide it.
- Efficiency is computed from the input current the switch actually draws, not from an input filter,
  so it excludes the input capacitor's ripple current and any loss ahead of it.
- The output ripple the simulation reports includes the tank's residual ring, which the sizing
  formula has no term for and which the step table shows is not fully converged. The design number is
  the formula; the simulation's ripple is what an undamped open loop does, and the two are quoted
  apart rather than reconciled.

## Licence

None. This repository carries no licence file, by the same choice as the rest of the series.
