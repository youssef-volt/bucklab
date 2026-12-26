# bucklab

<p align="center">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-0b7285?style=flat-square">
  <img alt="deps" src="https://img.shields.io/badge/deps-matplotlib-0b7285?style=flat-square">
  <img alt="buck" src="https://img.shields.io/badge/buck-time%20domain-1f6f43?style=flat-square">
  <img alt="code licence" src="https://img.shields.io/badge/code%20licence-MIT-1f6f43?style=flat-square">
  <img alt="ci" src="https://github.com/youssef-volt/bucklab/actions/workflows/ci.yml/badge.svg">
</p>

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

The workflow in `.github/workflows/ci.yml` runs that on every push and then the checks. The badge
above is that run. On a runner the byte check is split, because the runner is not the machine the
committed files were written on: the README, the page and the figure have to come back byte for byte,
and `results/bench.json` is compared number by number with a relative tolerance of 1e-9 by
`tools/check_committed.py`, which prints the largest difference it found. The first run of this job
under 3.12 left exactly that one file modified with everything else identical, which is the
difference between a machine and a wrong number. numpy, matplotlib and the interpreter are pinned to
the versions the committed files came from.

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
| output voltage | 5.0000 V | 4.9960 V | -0.08% |
| inductor ripple | 0.6263 A | 0.6265 A | +0.04% |
| output ripple | 0.01044 V | 0.01044 V | +0.06% |
<!-- closed_vs_sim:end -->

The output voltage agrees to a tenth of a percent, the inductor ripple to four hundredths and the
output ripple to six hundredths of a percent. That last one used to read 2.4 times the formula, and
the 2.4 was this file's own settle rather than the circuit's. `run` started the tank at the mean
current and the mean voltage and integrated for a fixed 2000 periods; the ring here is 37.9 switching
periods long with a Q of 3.1 at this load, so 2000 periods did not forget the start, and what the last
period measured was whatever residual the window happened to catch. It now solves the periodic steady
state instead - Newton on the period map, a dozen period integrations - and the ripple a period
returns to is the formula's: 10.44 mV against 10.44, the 4.4% between them being the real duty's
ripple (0.6265 A) against the ideal one (0.6000 A) the formula uses. The sizing formula was right; the
simulation was not in steady state.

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
| 0.1 A | 8.376 V | discontinuous | 98.3% |
| 0.2 A | 6.390 V | discontinuous | 96.9% |
| 0.5 A | 4.995 V | continuous | 95.3% |
| 1.0 A | 4.995 V | continuous | 95.2% |
| 2.0 A | 4.996 V | continuous | 94.8% |
| 3.0 A | 4.997 V | continuous | 94.4% |
<!-- efficiency:end -->

## The step size, which used to decide the answer

<!-- steps:start -->
| steps per period | output voltage | inductor ripple | output ripple |
| ---: | ---: | ---: | ---: |
| 500 | 5.0084 V | 0.6269 A | 0.01045 V |
| 1000 | 4.9960 V | 0.6265 A | 0.01044 V |
| 2000 | 5.0022 V | 0.6267 A | 0.01045 V |
<!-- steps:end -->

The three step sizes report the same ripple, 10.44 mV, and the same current ripple to four figures.
They did not before: the state was settled at 400 steps per period and measured at 1000, the two grids
quantise the duty differently, and the run was measuring a step response rather than a period. With
the state solved on the measure grid the step size buys accuracy rather than a different answer. The
mean output voltage still moves a little - 5.0084, 4.9960 and 5.0022 V - because the duty is quantised
to 1/500 of a period at the coarsest setting, and that is a difference in the converter being
simulated rather than an artefact of how it was simulated.

## The diode's drop, run as a circuit rather than as arithmetic

The Limits say the diode is a fixed forward drop and that a synchronous rectifier would remove most of
it, "which at 5 V out is 8% of the output". That last number is arithmetic on the wrong quantity: the
diode carries current only for ``1 - D`` of the period, so its loss is ``Vf I (1 - D)``, not
``Vf I``. At 2 A that is 0.448 W against 10 W out, 4.5% rather than 8%. Running the two circuits
instead of the arithmetic gives the real figure: the saving is 4.3 points of efficiency, because a
synchronous rectifier brings its own conduction loss.

The model is the same integrator with one branch changed: the off-time drop becomes a 10 mOhm
resistance, and the low-side switch conducts in both directions, so the current may go negative and a
light load stays in continuous conduction. It does not go negative at any load in this table - the
minimum inductor current stays positive from 0.5 A to 3 A - so at these loads the two circuits differ
only in what the off-time conduction costs.

<!-- rectifier:start -->
| load | diode: output | diode: inductor min | synchronous: output | synchronous: inductor min | conduction loss, diode | conduction loss, synchronous | saving |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5 A | 4.995 V | +0.186 A | 5.001 V | +0.200 A | 0.119 W | 0.008 W | 0.111 W |
| 1.0 A | 4.995 V | +0.687 A | 4.999 V | +0.700 A | 0.250 W | 0.030 W | 0.219 W |
| 2.0 A | 4.996 V | +1.687 A | 5.006 V | +1.699 A | 0.544 W | 0.118 W | 0.427 W |
| 3.0 A | 4.997 V | +2.687 A | 5.000 V | +2.699 A | 0.886 W | 0.264 W | 0.622 W |
<!-- rectifier:end -->

The efficiency column is absent for a reason worth keeping. Settled from a mean current, the
synchronous circuit's efficiency at one amp came out at 100.15%, which is impossible, and this file
blamed the twenty-period window. It was not the window. The run was not in the periodic steady state,
and at this load the whole conduction loss is 0.03 W, so a residual in the tank is worth more than the
loss being measured. With the state solved the window stops mattering:

<!-- rectifier_res:start -->
| periods averaged | output voltage | input current | efficiency | closed form |
| ---: | ---: | ---: | ---: | ---: |
| 20 | 4.9988 V | 0.41937 A | 99.33% | 99.40% |
| 50 | 4.9988 V | 0.41937 A | 99.33% | 99.40% |
| 100 | 4.9988 V | 0.41937 A | 99.33% | 99.40% |
<!-- rectifier_res:end -->

All three windows agree to 0.01 of a point, and the closed form sits 0.07 above them: the model
charges the off-time conduction as a resistance times the mean square current, and the closed form as
a resistance times a mean. The lesson is the one the ripple sections repeat - a twenty-period average
is only as good as the state it starts from - and here the average was never what was wrong.



## A saturating core does not show in the output voltage

The Limits say the inductor is linear and that saturation is absent, which is the entry that makes the
efficiency table optimistic above the design load. The model here is `L0 / (1 + (i / i_sat)^2)`, so the
core has half its inductance at its saturation current, and the ripple is inversely proportional to L -
so a peak that saturates the core grows the ripple that saturates it further:

<!-- saturation:start -->
| load | saturation current | output voltage | current ripple | peak current |
| ---: | ---: | ---: | ---: | ---: |
| 2 A | linear | 4.993 V | 0.626 A | 2.313 A |
| 2 A | 5.0 A | 4.993 V | 0.728 A | 2.370 A |
| 2 A | 3.5 A | 4.993 V | 0.834 A | 2.431 A |
| 2 A | 3.0 A | 4.993 V | 0.910 A | 2.476 A |
| 3 A | linear | 5.000 V | 0.626 A | 3.313 A |
| 3 A | 5.0 A | 5.000 V | 0.853 A | 3.437 A |
| 3 A | 3.5 A | 5.000 V | 1.092 A | 3.574 A |
| 3 A | 3.0 A | 5.000 V | 1.262 A | 3.675 A |
| 4 A | linear | 5.007 V | 0.626 A | 4.313 A |
| 4 A | 5.0 A | 5.007 V | 1.029 A | 4.532 A |
| 4 A | 3.5 A | 5.007 V | 1.453 A | 4.776 A |
| 4 A | 3.0 A | 5.007 V | 1.758 A | 4.960 A |
<!-- saturation:end -->

The output voltage is the column that does not move: 5.007 V at 4 A with a linear inductor, 5.009 V
with a core that saturates at 3 A, because the volt-second balance is a mean and saturation is not a
drop. The ripple and the peak are what move. At 4 A the ripple goes from 0.628 A to 1.744 A, a factor
of 2.8, and the peak from 4.312 A to 4.932 A - and that peak is the number the switch is chosen on, so
a design sized on the linear model's 4.31 A picks a device that sees 4.93 A in the machine. The
feedback loop would hide the output voltage but not the peak, and this bench has no loop, which is why
the output column is clean here rather than in a real converter.

The saturation current that matters is the design's own peak: at 3 A load the linear peak is 3.312 A,
and a core that saturates at 3.5 A already costs 73% more ripple. A core rated above the peak the
design produces is the whole rule, and the table is what happens below it.

## The figure

![the inductor current over one switching period, and efficiency against load](figures/buck.png)

## Tests

`tests/` checks the closed forms against the simulation at the design point and at three others,
checks the monotonicity the design formulas promise (more inductance, less ripple), checks the
boundary against the simulation's own discontinuous flag, and compares every table in this file
against what the code produces now, line by line. A README number that the code can no longer make
fails the suite.

## What the capacitor's own resistance is worth

The Limits used to say the capacitor's ESR was absent and that its absence made the efficiency table
optimistic. It is in the simulation now, and the two halves come apart: a resistance in series with
the output capacitor carries no mean current, so the mean output does not move, but the terminal the
load sees is `vc + ESR (iL - iout)` and the current through it dissipates `ESR i^2`.

<!-- esr:start -->
| load | capacitor ESR | output ripple | capacitor's own ripple | ESR term | ESR loss | efficiency | share of the loss |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5 A | 0 mOhm | 10.45 mV | 10.45 mV | 0.00 mV | 0.00 mW | 95.31% | 0.00% |
| 0.5 A | 5 mOhm | 10.69 mV | 10.45 mV | 3.14 mV | 0.16 mW | 95.31% | 0.13% |
| 0.5 A | 10 mOhm | 11.41 mV | 10.45 mV | 6.27 mV | 0.33 mW | 95.31% | 0.27% |
| 0.5 A | 20 mOhm | 14.28 mV | 10.45 mV | 12.54 mV | 0.66 mW | 95.31% | 0.53% |
| 0.5 A | 50 mOhm | 31.37 mV | 10.45 mV | 31.36 mV | 1.64 mW | 95.31% | 1.33% |
| 2.0 A | 0 mOhm | 10.44 mV | 10.44 mV | 0.00 mV | 0.00 mW | 94.92% | 0.00% |
| 2.0 A | 5 mOhm | 10.68 mV | 10.44 mV | 3.13 mV | 0.16 mW | 94.92% | 0.03% |
| 2.0 A | 10 mOhm | 11.40 mV | 10.44 mV | 6.26 mV | 0.33 mW | 94.92% | 0.06% |
| 2.0 A | 20 mOhm | 14.26 mV | 10.44 mV | 12.53 mV | 0.65 mW | 94.92% | 0.12% |
| 2.0 A | 50 mOhm | 31.33 mV | 10.44 mV | 31.32 mV | 1.64 mW | 94.92% | 0.31% |

At 2.0 A the capacitor's own charge ripple is 10.44 mV and does not move with its
resistance; the terminal ripple goes from 10.44 to 31.33 mV across the sweep, so at 50 mOhm
the ESR term is 31.32 mV - three times the design's own 10 mV budget, from a part that is
supposed to be the filter. The two do not add, and not in quadrature either: both are driven
by the same triangular capacitor current, in phase, and the ESR term is zero exactly where
the capacitor's voltage is at an extreme, so the peaks never coincide. At 20 mOhm the charge
ripple is 10.44 mV, the ESR term 12.53 mV, their sum 22.97 and their quadrature 16.31, and
the terminal ripple is 14.26 - the sum overstates it by 61% and the quadrature by 14%. The
loss is the other half and it is not the one to worry about: 1.64 mW at 50 mOhm is 0.31% of
everything the converter loses, and the efficiency column does not move at all across the
sweep. So the Limits' claim that a missing ESR makes the efficiency table optimistic is
wrong at this scale, and the same missing term is the one that decides whether the part
meets its ripple spec.
<!-- esr:end -->

## The gap between the switches, and what it costs

The Limits say the synchronous model has no dead time and no body-diode drop. A dead time is the gap
in which neither switch is on, so the inductor current finds a body diode and the switch node is
neither at the input nor at ground: a positive current pulls it a diode drop below ground, and a
negative one pushes it a diode drop above the input. Two things follow, and both are closed form.

The **volt-seconds**: while the gap is on the low-side diode the output is being fed from a node one
drop below zero instead of from the input, so the converter loses the whole on-voltage for that
fraction of the period. The **loss**: the diode dissipates its drop times the current for the
duration of the gap, twice a period.

<!-- dead_time:start -->
| load | dead time | output | sag | sag, closed form | body-diode loss | loss, closed form | efficiency |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2.00 A |   0 ns | 5.2212 V | 0.0000 V | 0.0000 V | 0.00 mW | 0.00 mW | 98.81% |
| 2.00 A | 100 ns | 4.6876 V | 0.5336 V | 0.5080 V | 112.06 mW | 112.00 mW | 97.58% |
| 2.00 A | 200 ns | 4.1540 V | 1.0672 V | 1.0160 V | 224.11 mW | 224.00 mW | 96.07% |
| 0.05 A | 100 ns | 5.2305 V | 0.0000 V | 0.5080 V | 15.70 mW | 2.80 mW | 66.57% |

At 2.0 A a 200 ns gap costs 1.067 V of output - 20.4% of the rail, in an open loop that has
nothing to correct it - and 224 mW in the body diode, which is 2.7 points of efficiency.
Both are closed form and both are reproduced here: the sag is the on-voltage times the
fraction of the period the high side is not on, and the loss is the diode's drop times the
current times the fraction it carries it. The two closed forms are in the columns beside the
simulation for that reason.

The light-load row is the one that does not follow. At 0.05 A the same gap barely moves the
output at all - 0.0000 V against 0.0000 - because the inductor current reverses inside the
gap, so it is the high-side body diode that carries it and the missing on-time is handed
back. The efficiency, though, goes from 66.57% to 66.57%: the loss is a fixed 15.7 mW and
the output is 0.3 W, so the same gap that costs a heavy load a point of efficiency costs a
light one a third of its converter.
<!-- dead_time:end -->

Both closed forms are in the table beside the simulation, which is the point of the table: the sag is
`fsw * t_dead * (Vin + Vf)` and the loss is `Vf * I * 2 t_dead fsw`, and the simulation lands on both
without being told them. What is not closed form is the light-load row, where the current reverses
inside the gap, the *high-side* diode carries it, and the missing on-time is handed back to the
output - so the sag nearly vanishes while the efficiency collapses, because the loss is fixed and the
output is not.

## The recovery charge, which the dead time makes room for

The Limits say the body diode is a fixed drop rather than a junction with a reverse recovery of its
own. The dead time is what gives it something to recover from: while the low side's body diode
conducts through the gap it stores a charge `Q_rr`, and when the high side turns on that charge is
swept out at the input voltage. So the cost is `Q_rr * Vin * fsw` per second, a fixed cost per cycle
rather than a fraction of the load.

```bash
python3 -c "import bench; print(bench.rr_markdown(bench.rr_sweep()))"
```
```
<!-- rr:start -->
| reverse recovery charge | recovery loss at 2 A | efficiency at 2 A | body-diode loss |
| ---: | ---: | ---: | ---: |
| 0 nC | 0.0 mW | 97.39% | 112.0 mW |
| 5 nC | 24.0 mW | 97.15% | 112.0 mW |
| 10 nC | 48.0 mW | 96.90% | 112.0 mW |
| 20 nC | 96.0 mW | 96.42% | 112.0 mW |
| 50 nC | 240.0 mW | 95.01% | 112.0 mW |

At 400 kHz and 12 V in, the recovery loss is 240.0 mW at 50 nC and 24.0 mW at 5 nC, which
takes the efficiency at 2 A from 97.39% to 95.01%. It is a fixed cost per cycle rather than
a fraction of the load, so the same charge costs the same watts at 100 mA as at 2 A, and it
is the light-load end where that matters.
<!-- rr:end -->
```

At 400 kHz and 12 V in, 20 nC - an ordinary MOSFET of this size - is 96 mW, which takes the
efficiency at 2 A from 97.80% to 96.82%, and 50 nC is 240 mW and 2.4 points. The zero-charge row is
the synchronous circuit with a 100 ns gap, which is why it reads 97.80% rather than the diode table's
94.1%: the rectifier sections above are the diode, and this is the switch that replaces it.

What this is and is not: the loss is priced, not traced. The recovery current is not in the waveform,
so the output ripple and the peak inductor current here are the ones without it - and the charge is
one number for the junction rather than a curve against current and temperature, which is what a
datasheet would give you.

## The switch node rings, and it is the device's voltage margin it costs

The Limits say there is no ringing: the switch is resistive when on and instantaneous when changing
state. A real loop has a few nanohenries in it - a package, a via, a centimetre of copper - and the
device has an output capacitance, so the turn-on edge is a step into an LC and the node overshoots the
rail. The first peak of a second-order step is `1 + exp(-pi z / sqrt(1 - z^2))`, with the damping from
the loop's own resistance against that LC.

```bash
python3 -c "from bucklab import converter as c; print(c.ringing_markdown(c.ringing_rows()))"
```
```
<!-- ringing:start -->
| loop inductance | ring frequency | damping ratio | peak at the switch | against a 30 V part |
| ---: | ---: | ---: | ---: | ---: |
| 1.0 nH | 225.1 MHz | 0.35 | 15.7 V | 1.92x |
| 2.0 nH | 159.2 MHz | 0.25 | 17.3 V | 1.73x |
| 5.0 nH | 100.7 MHz | 0.16 | 19.3 V | 1.56x |
| 10.0 nH | 71.2 MHz | 0.11 | 20.4 V | 1.47x |
<!-- ringing:end -->
```

None of this moves the efficiency column, and that is the first thing to say: a ring is reactive, the
energy comes back, and the loss it adds is what the loop resistance takes, which is milliwatts. What
it moves is the voltage the switch has to survive. On a 12 V rail the peak at the node is 15.7 V with
1 nH of loop inductance and 20.4 V with 10 nH, so a 30 V part keeps 1.5 to 1.9 times the peak rather
than the 2.5 times the rail alone suggests - and a designer reading only the rail would size the part
on the wrong number.

The frequency is the other half of it. 71 to 225 MHz over that range of loop inductance is where the
ring lives, which is above the converter's own 400 kHz by two and a half decades: it is not something
the control loop sees, it is something the layout and the EMI filter see. A snubber or a slower gate
drive trades efficiency for it, and this model has neither, which is what the Limits now say.

### A snubber, and what the ring costs to buy back

The section above ends by saying a snubber or a slower gate drive trades efficiency for the ring and
this model has neither. The snubber is the cheap one to price: a capacitance across the switch node in
series with a resistance, so it adds to the device's own capacitance and the resistance damps what is
left. The resistance is chosen by the rule a designer actually uses, `R = sqrt(L / C_oss)`, the
impedance of the bare ring, and the capacitance is then swept against it.

<!-- snubber:start -->
| snubber capacitance | snubber resistance | damping ratio | peak at the switch | against a 30 V part | snubber loss | efficiency, at 2 A |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 pF | 4.5 ohm | 0.11 | 20.4 V | 1.47x | 0 mW | -0.00 points |
| 100 pF | 4.5 ohm | 0.67 | 12.7 V | 2.36x | 6 mW | -0.06 points |
| 220 pF | 4.5 ohm | 0.73 | 12.4 V | 2.42x | 13 mW | -0.13 points |
| 470 pF | 4.5 ohm | 0.85 | 12.1 V | 2.49x | 27 mW | -0.27 points |
| 1000 pF | 4.5 ohm | 1.06 | 12.0 V | 2.50x | 58 mW | -0.58 points |
<!-- snubber:end -->

The trade is steep at the bottom and flat at the top. A hundred picofarads - a fifth of the device's
own output capacitance - takes the peak from 20.4 V to 12.7 V, which is 6% over the rail instead of
70%, and it costs 6 mW: 0.06 points of efficiency at 2 A. A thousand picofarads reaches the rail
exactly and costs 58 mW, 0.58 points, ten times the loss for the last 0.7 V. So the first hundred
picofarads buy most of the margin, and the reason is that the damping ratio is already 0.67 there -
past about that point the peak factor has nothing left to give.

The loss is the part a conduction-loss budget does not contain: `C_s Vin^2 fsw` is independent of the
load, so at 50 mA the same snubber is 0.58 points of a converter that is already losing a third of
itself to the dead time. That is the trade the Limits said was missing, and it is a trade with a
number on each side now.

### The gate slew, which is the other way to buy the ring back

The Limits say there is no gate-drive slew to trade against the ring. There is a second way to buy the
ring back, and it is not the snubber's: the snubber adds capacitance, so its loss is `C V^2 f` and does
not depend on the load, while a slower edge stops exciting the ring in the first place and its loss is
the overlap, `V I t f`, which does. `ramp_peak_factor` is the same LC driven by a linear ramp instead of
a step, exact for an undamped loop, with the damping applied to the excursion - which is the
approximation in it, and it is exact at zero ramp, where it returns the step's own factor.

<!-- slew:start -->
| gate slew | ring frequency | peak at the switch | against a 30 V part | switching loss | more than the 20 ns edge |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 (a step) | 71.2 MHz | 20.4 V | 1.47x | 0.000 W | -0.192 W |
| 5 ns | 71.2 MHz | 18.8 V | 1.60x | 0.048 W | -0.144 W |
| 10 ns | 71.2 MHz | 15.0 V | 2.00x | 0.096 W | -0.096 W |
| 20 ns | 71.2 MHz | 13.8 V | 2.17x | 0.192 W | +0.000 W |
| 40 ns | 71.2 MHz | 12.4 V | 2.41x | 0.384 W | +0.192 W |
<!-- slew:end -->

The first row is the control: a zero slew is the step the section above prices, 20.4 V at 10 nH, and the
two tables agree to the last digit. From there the trade is the one a designer expects until it stops
being: 5 ns of edge takes the peak to 18.8 V for 0.048 W of overlap, 10 ns to 15.0 V for 0.096 W, and
the 20 ns edge the switching-loss table already assumes is 13.8 V for 0.192 W. The scale is the ring's
own period, 14 ns at 71.2 MHz: an edge as long as a whole period cancels the overshoot, so past about
14 ns the margin stops improving per nanosecond while the loss keeps rising linearly.

Against the snubber the slew loses on this converter, and that is the number worth keeping. A 100 pF
snubber took the same 10 nH ring from 20.4 V to 12.7 V for 6 mW, at any load; a 40 ns edge gets to
12.4 V for 384 mW at 2 A. The snubber's capacitor is 100 pF against the device's 500, so it is a fifth
of the node's capacitance for a hundredth of the loss - the slew is the right tool when the load is
light and the loss budget is dominated by something else, and the wrong one here.

## The loop, which the duty never had, and what it cannot fix

Every table above runs the duty open loop, and the Limits say so and stop there: the output sags with
load by exactly the drops, and there is no compensation to hide it. A loop is a compensator on the
output voltage, and what the compensator can be is set by the tank rather than by a designer. The tank
is L against C with a double pole at `1 / (2 pi sqrt(L C))` = 10.5 kHz, where the phase is already 180
degrees down, and a single-zero (proportional plus integral) compensator has no roll-off there - so
the crossover is bounded below by how fast the loop has to be and above by the gain it leaves at the
resonance. The rows are a target crossover each, run on an averaged model of the same converter, with
a 1.8 A load step and the open-loop row as the control.

```bash
python3 -c "from bucklab import converter as cv; print(cv.loop_markdown(cv.loop_rows()))"
```
```
<!-- loop:start -->
| the loop | the gain it needs | where it crosses | its phase margin | the loop gain at the tank's resonance | the step's excursion | back inside 1% at | the error it is left with |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| open loop | - | - | - | - | 1214 mV | never | -52.3 mV |
| 20 Hz | 0.0006 | 20 Hz | 90 deg | 0.24 | 1210 mV | 0.60 ms | -4.18 mV |
| 50 Hz | 0.0016 | 50 Hz | 91 deg | 0.61 | 1204 mV | 0.50 ms | -0.10 mV |
| 100 Hz | 0.0032 | 100 Hz | 92 deg | 1.21 | 1195 mV | 0.41 ms | -0.00 mV |
| 200 Hz | 0.0063 | 200 Hz | 94 deg | 2.42 | 1178 mV | 0.40 ms | -0.00 mV |
| 500 Hz | 0.0155 | 500 Hz | 101 deg | 5.95 | 1132 mV | 0.38 ms | 0.00 mV |

The open-loop row is the control, and it is the arithmetic the rest of this file quotes: the
error it is left with, -52.3 mV, is the steady-state drop to the half millivolt the step's
own ring leaves, and it never comes back. The first thing the loop does not change is the
excursion. A 1.8 A step lands on a tank whose characteristic impedance is sqrt(L/C) = 0.80
ohm, so it is a volt before any compensator moves, and the column is between 1132 and 1210
mV at every crossover here - twenty times the steady-state drop the tables quote, which is
the difference between the number a design is sized on and the number the load presents.
What the loop buys is everything after the peak: the recovery from 0.60 ms at 20 Hz to 0.38
ms at 500 Hz, and the steady-state error from -4.2 mV to 0.00, which is the integrator
arriving. The price is the column beside the phase margin: a PI has no roll-off at the
tank's 10.5 kHz, so its gain there rises with the crossover, and at 500 Hz it is 6.0 - a
number this averaged model does not resolve and a switching model would have to.

What is still outside it: this is an averaged model, so there is no switching ripple, no
sampling, no duty limit below 95 per cent and no compensation of the tank's own ring - the
loop is designed to stay out of its way rather than to damp it, which is what a voltage-mode
loop with one zero can do.
<!-- loop:end -->
```

The control is what makes the rest readable, and it took a corrected model to get: the open-loop row
has to leave the arithmetic drop the tables quote, 52.9 mV, and an earlier version of this section
read 109 because the series resistance was charged twice - once in the inductor's loop and once again
in the terminal relation. With the resistance in the loop only, the row reads 52.3 mV, the half
millivolt being the step's own ring, and the section's other numbers are the ones it should have had.

What the loop does not fix is the excursion. A 1.8 A step lands on a tank whose characteristic
impedance is `sqrt(L/C)` = 0.80 ohm, so it is a volt before any compensator moves, and the peak is
between 1.13 and 1.21 V at every crossover here - twenty times the steady-state drop. That is the
difference between the number a design is sized on and the number the load presents. What the loop
buys is everything after the peak: the recovery from 0.60 ms at 20 Hz to 0.38 ms at 500 Hz, and the
steady-state error from -4.2 mV to nothing, which is the integrator arriving. The price is the gain at
the tank's resonance, which rises with the crossover because a PI has nothing to roll it off: 0.24 at
20 Hz and 5.95 at 500. This averaged model does not resolve whether that is stable with the switching
in it, and it says so rather than claiming the loop is.

## Limits

These are the assumptions the model stops at. Each is a place where the numbers above are wrong in a
known direction, and each is a candidate for the next improvement.

- The switch is resistive when on and instantaneous when changing state, apart from the linear
  overlap used for the switching loss. Ringing is priced in the section above rather than modelled: a
  step into the loop's inductance against the device's own output capacitance peaks at 15.7 V on a
  12 V rail with 1 nH and 20.4 V with 10 nH, ringing at 71 to 225 MHz, so a 30 V part keeps 1.5 to 1.9
  times the peak rather than 2.5 - and none of it moves the efficiency, because a ring is reactive.
  A snubber is priced in the section above (`snubber_rows`) rather than absent: 100 pF against the
  device's 500 pF takes the 10 nH ring from 20.4 V to 12.7 V for 6 mW, 0.06 points of efficiency at
  2 A, and 1000 pF reaches the rail for 0.58 points - and the loss is `C_s Vin^2 fsw`, independent of
  the load. A gate-drive slew is priced now as well (`slew_rows`,
  the section above): 10 ns of edge takes the same 10 nH ring from 20.4 V to 15.0 V for 0.096 W of
  overlap, and the scale is the ring's own 14 ns period, so past it the margin stops improving while
  the loss keeps rising. The snubber wins on this converter - 100 pF buys 12.7 V for 6 mW at any load,
  a 40 ns edge buys 12.4 V for 384 mW at 2 A - so the slew is a light-load tool and not a general one. The reverse recovery is priced in the
  section above rather than traced: `q_rr_c` charges `Q_rr * Vin * fsw` to the input power, 96 mW at
  20 nC on this converter, and the recovery current is not in the waveform. The dead time
  is priced in the section above rather than absent: a gap of 100 ns at 400 kHz costs 0.53 V of
  output and 1.1 points of efficiency at 2 A, and a third of the converter at 50 mA, because the
  body-diode loss is fixed while the output is not. What that model does not have is a dead time that
  varies with temperature or with the driver's own rise and fall, and it assumes the body diode is a
  fixed drop rather than a junction with a reverse recovery of its own.
- The diode is a fixed forward drop. A synchronous rectifier replaces it with a resistance, and the
  saving is measured in the section above: 4.3 points of efficiency at 2 A, not the 8% of the output
  the fixed drop suggests, because the diode conducts for only ``1 - D`` of the period and the
  replacement brings its own conduction loss.
- The synchronous model has the dead time and the body-diode drop of the section above now, and it
  still counts the input current only while the high-side switch is on, so charge pushed back through
  the switch at the start of a period is not credited. The reverse current is small at these loads; at
  no load it is what holds the output up, and the model reproduces that. With a dead time in the
  circuit that omission matters more than it did, which is why the dead-time table quotes the
  efficiency at a heavy load and the light-load row says what the loss is worth rather than only what
  the ratio is.
- The output capacitor's ESR is priced in the section above rather than absent: it adds
  `ESR (iL - iout)` to the terminal, in quadrature with the charge ripple, and dissipates `ESR i^2`.
  At 50 mOhm that is 31 mV of ripple - three times the design budget - and 1.63 mW of loss, which is
  a third of a percent of the converter's losses and does not move the efficiency column at all. The
  earlier claim that a missing ESR makes the efficiency table optimistic was wrong at this scale.
- The inductor is linear and lossless apart from its series resistance. Saturation is priced in the
  section above (`l_sat_a`, the smooth `L0 / (1 + (i / i_sat)^2)` knee): the output voltage does not
  move, because the volt-second balance is a mean, while at 4 A a core that saturates at 3 A takes the
  ripple from 0.628 A to 1.744 A and the peak from 4.31 A to 4.93 A. Core loss is priced in the
  section below, and the answer is that it is not a correction: with a ferrite Steinmetz fit on a
  small core it is 0.35 W against 0.115 W of copper at 2 A, so the efficiency table is optimistic by a
  factor rather than by a point - and the three coefficients are assumed, so what the number says is
  what the missing term is capable of. The capacitance's own loss is priced in the section above (`input_cap_rows`): the input capacitor
  carries the difference between the pulsed switch current and the supply's mean, so its RMS is
  `Iout sqrt(D (1 - D))` - 0.99 A at 2 A and this duty - and its ESR turns that into 9.7 mW at a
  ceramic's 10 mOhm and 48.7 mW at an electrolytic's 50, which is 0.10 and 0.49 points of the
  efficiency the tables quote. Small, but it is a loss the supply does not see and the efficiency
  column does not charge.
- The feedback loop is priced in the section below rather than absent (`loop_rows`), on an averaged
  model of the same converter: a single-zero compensator crosses at 20 to 500 Hz against the tank's
  10.5 kHz double pole, and it buys the recovery (0.60 to 0.38 ms after a 1.8 A step) and the
  steady-state error (-4.2 mV to nothing) while leaving the excursion exactly where the tank puts it,
  1.13 to 1.21 V - twenty times the 52.9 mV steady-state drop the tables above quote. Its gain at the
  resonance rises with the crossover, to 5.95 at 500 Hz, and whether that is stable with the
  switching in it is not resolved here. Every other table in this file is still the open-loop duty,
  so their sag with load is exactly what the drops say and there is no compensation hiding it.
- Efficiency is computed from the input current the switch actually draws, not from an input filter,
  so it excludes the input capacitor's ripple current and any loss ahead of it.
- The twenty-period window every other table averages over printed an impossible 100.15% for the
  synchronous circuit, which this file used to blame on the window. It was the state: settled from a
  mean current the run was not in the periodic steady state, and at that load a residual in the tank is
  worth more than the 0.03 W being measured. With the state solved the twenty-period average is the
  closed form to 0.07 of a point, so the synchronous efficiency is quoted with every other table.
- The output ripple the simulation reports was quoted apart from the sizing formula. It is not apart:
  `run` solves the periodic steady state on the measure grid (Newton on the period map) instead of
  settling from a mean current for a fixed 2000 periods, and the ripple a period returns to is
  10.44 mV against the formula's 10.44 - the 4.4% between them being the real duty's ripple against
  the ideal one. Settled the old way the same converter ran from 9.83 to 25.18 mV across the
  measurement windows, and that spread was the settle and not the circuit. The converter's own ring is
  real and is priced (`ring_rows`, the section above): 10.5 kHz, 37.9 switching periods per cycle,
  with Q set by the load - 6.21 at 1 A, 3.11 at 2 A, 1.55 at 4 A. It is a transient the switching
  edges excite rather than something a steady-state peak-to-peak contains, and its amplitude in the
  waveform is still absent here, which is what a trace would have to resolve to measure it.

## The input capacitor's loss, which the efficiency column does not charge

The Limits say the efficiency is computed from the input current the switch actually draws, so it
"excludes the input capacitor's ripple current and any loss ahead of it", and that the capacitance's
own loss is absent. Both are one omission with a closed form. The input capacitor supplies the
difference between the switch's pulsed current and the supply's mean, so the RMS it carries is
`Iout sqrt(D (1 - D))`: largest at half duty, zero at the ends of the range, and linear in the load.
Its ESR turns that into heat, and the efficiency column does not see a watt of it.

```bash
python3 -c "import bench; print(bench.input_cap_markdown(bench.input_cap_rows()))"
```
```
<!-- input_cap:start -->
| load | duty | input capacitor RMS | its ESR | loss in that ESR | points of efficiency |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5 A | 0.418 | 0.247 A | 10 mOhm | 0.6 mW | 0.02 |
| 0.5 A | 0.418 | 0.247 A | 50 mOhm | 3.0 mW | 0.12 |
| 1.0 A | 0.419 | 0.493 A | 10 mOhm | 2.4 mW | 0.05 |
| 1.0 A | 0.419 | 0.493 A | 50 mOhm | 12.2 mW | 0.24 |
| 2.0 A | 0.421 | 0.987 A | 10 mOhm | 9.7 mW | 0.10 |
| 2.0 A | 0.421 | 0.987 A | 50 mOhm | 48.7 mW | 0.49 |
| 3.0 A | 0.423 | 1.482 A | 10 mOhm | 22.0 mW | 0.15 |
| 3.0 A | 0.423 | 1.482 A | 50 mOhm | 109.8 mW | 0.73 |
<!-- input_cap:end -->
```

The answer is that the omission is real and small, and the two halves of it have different sizes. A
ceramic's 10 mOhm costs a tenth of a point of efficiency at 2 A and a seventh at 3 A; an
electrolytic's 50 mOhm costs half a point and three quarters. Against the converter's own losses - the
0.115 W of copper the tables compute and the 0.35 W the core section prices - the ceramic is 2.0% of
the total and the electrolytic 9.5%, which is the same ordering the ESR section found on the output
side and for the same reason: the resistance, not the capacitance.

The duty factor is worth carrying away as well. This converter runs at a 0.42 duty, close to the
`sqrt(D (1 - D))` maximum of 0.5, so the number here is about as large as this shape gets: a 12 V to
1.2 V rail at the same load has a duty of 0.103, so its input capacitor carries 0.304 of the load
against 0.494 here - four tenths less - and the loss follows as the square of that. That is a property of the conversion ratio and not of the part.

What is still outside it: the capacitor's own dielectric loss, which at 400 kHz on a ceramic is a loss
tangent of a couple of per cent against a ripple of tens of millivolts - microwatts, not milliwatts -
and the capacitor's self-heating, which needs a thermal resistance nobody here measures.

## The ripple the simulation reports, which was the settle and not a window

This section was written to reconcile a pair of numbers the Limits had given up on: the simulation's
output ripple carried the tank's residual ring, "which the sizing formula has no term for", and the two
were "quoted apart rather than reconciled". Both of those sentences are gone from the Limits now,
because the reconciliation came out differently from how it looked: there was nothing wrong with the
formula, and the simulation was measuring the settle rather than the circuit.

Reconciling them came out against the simulation at first: the current ripple is driven by the switch
and settles inside one period, so it is the same number whatever window is taken, while the voltage
ripple is a peak-to-peak over a window and moved with the window - and the table below is what made
this file say the spread was the converter's ring. It was not. With the state solved the voltage ripple
is the same number in every row too.

```bash
python3 -c "import bench; print(bench.ripple_window_markdown(bench.ripple_window_rows()))"
```
```
<!-- ripple_window:start -->
| window, periods | output ripple, simulated | the formula | simulated over formula | current ripple, simulated | the formula |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 10.44 mV | 10.00 mV | 1.04 | 0.6265 A | 0.6000 A |
| 10 | 10.44 mV | 10.00 mV | 1.04 | 0.6265 A | 0.6000 A |
| 20 | 10.44 mV | 10.00 mV | 1.04 | 0.6265 A | 0.6000 A |
| 40 | 10.44 mV | 10.00 mV | 1.04 | 0.6265 A | 0.6000 A |
| 80 | 10.44 mV | 10.00 mV | 1.04 | 0.6265 A | 0.6000 A |
| 160 | 10.44 mV | 10.00 mV | 1.04 | 0.6265 A | 0.6000 A |
| 320 | 10.44 mV | 10.00 mV | 1.04 | 0.6265 A | 0.6000 A |

The current ripple is the same number in every row - 0.6265 A against the formula's 0.6000,
whatever window is taken - because it is driven by the switch and settles inside one period.
So is the voltage ripple, now that the run starts in the periodic steady state: 10.44 mV at
every window from 5 periods to 320, against the formula's 10.00 mV. The 4.44% between them
is the real duty's ripple, 0.6265 A, against the ideal 0.6000 A the formula uses, and not a
term the formula is missing. Settled from a mean current the same converter ran from 9.83 mV
to 25.18 mV across these windows, which is what this file used to report and what the next
section is about.
<!-- ripple_window:end -->
```

That was the wrong pair of things to compare. The spread was neither the converter's ring nor the
window: it was the run not being in steady state. The state was settled at 400 steps per period and
measured at 1000, the two grids quantise the duty differently - 0.4400 against 0.4390, a step of
0.0010 of duty, 12 mV at 12 V in, straight into the tank - and the settle was only 2000 periods
against a ring 37.9 periods long. The table below runs the same converter twice: once with the state
solved on the period map, once settled the old way.

```bash
python3 -c "import bench; print(bench.ripple_step_markdown(bench.ripple_step_rows()))"
```
```
<!-- ripple_step:start -->
| window, periods | ripple, state solved on the period map | ripple, settled from a mean current at 400 steps | current ripple, solved | current ripple, settled | the formula |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 10.444 mV | 10.327 mV | 0.6265 A | 0.6277 A | 10.000 mV |
| 5 | 10.444 mV | 9.834 mV | 0.6265 A | 0.6274 A | 10.000 mV |
| 20 | 10.444 mV | 25.184 mV | 0.6265 A | 0.6290 A | 10.000 mV |
| 80 | 10.444 mV | 10.012 mV | 0.6265 A | 0.6273 A | 10.000 mV |
| 320 | 10.444 mV | 19.380 mV | 0.6265 A | 0.6260 A | 10.000 mV |

The window is not what moves the number, and neither is the grid. The state is solved on the
period map, and the ripple then reads between 10.444 and 10.444 mV at every window from 1
period to 320 - a spread of 0.00% - while the same converter settled the old way swings from
9.834 to 25.184 mV across the same windows. The old way is what this file used to do: start
the tank at the mean current and the mean voltage, integrate 2000 periods at 400 steps per
period, then measure at 1000. The ring here is 37.9 switching periods long with a Q of 3.1
at this load, so 2000 periods is not long enough to forget the start, and the settle grid
quantises the duty differently from the measure grid - a step of -0.0010 of duty, 12.0 mV at
12 V in - which excites it again. The current ripple is the control: 0.6265 A solved against
0.6277 A settled, against the formula's 0.6000, because the switching was right in both runs
and only the tank's state was wrong. The mean is taken over the same window and catches the
same residual, so this was never the ripple column's problem alone: at a 20-period window
the two runs report 4.9960 V and 94.9% against 4.9954 V and 95.2%, a 0.7 mV and -0.37 point
difference that was the settle's and not the converter's.
<!-- ripple_step:end -->
```

So the design number is the formula, and the simulated ripple is that number too. What the window was
catching was not the circuit's ring but the settle: a fixed 2000 periods started from a mean current,
against a ring 37.9 periods long, with the duty quantised differently in the settle and in the
measurement. The converter's own ring is real - the section below prices it, and nothing here measures
its amplitude - but it is a transient the switching edges excite, not something a steady-state
peak-to-peak contains. The fix was not one grid for both phases, which would have multiplied the settle
time of every table by 2.5: it was solving the periodic steady state, which made every table in this
file faster, because a dozen period integrations replace two thousand.

## The converter's own ring, which is 38 switching periods long and outlives every window here

The Limits end the ripple entry by saying the tank's ring "is real and nothing here measures it". It
can be priced without a trace, because the trace cannot resolve it: the tank is L against C with the
load across it, so the ring sits at `1 / (2 pi sqrt(L C))` = 10.5 kHz, which is 37.9 switching periods
per cycle, and its damping is the load resistance against the tank's impedance, `Q = R sqrt(C / L)`.

```bash
python3 -c "import bench; print(bench.ring_markdown(bench.ring_rows()))"
```
```
| load | Q of the tank | ring period, in switching periods | window, switching periods | ring periods in that window | of the ring's amplitude left at its end |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1.0 A | 6.21 | 37.9 | 1 | 0.03 | 0.99 |
| 1.0 A | 6.21 | 37.9 | 5 | 0.13 | 0.94 |
| 1.0 A | 6.21 | 37.9 | 20 | 0.53 | 0.77 |
| 1.0 A | 6.21 | 37.9 | 80 | 2.11 | 0.34 |
| 1.0 A | 6.21 | 37.9 | 320 | 8.43 | 0.01 |
| 2.0 A | 3.11 | 37.9 | 1 | 0.03 | 0.97 |
| 2.0 A | 3.11 | 37.9 | 5 | 0.13 | 0.88 |
| 2.0 A | 3.11 | 37.9 | 20 | 0.53 | 0.59 |
| 2.0 A | 3.11 | 37.9 | 80 | 2.11 | 0.12 |
| 2.0 A | 3.11 | 37.9 | 320 | 8.43 | 0.00 |
| 4.0 A | 1.55 | 37.9 | 1 | 0.03 | 0.95 |
| 4.0 A | 1.55 | 37.9 | 5 | 0.13 | 0.77 |
| 4.0 A | 1.55 | 37.9 | 20 | 0.53 | 0.34 |
| 4.0 A | 1.55 | 37.9 | 80 | 2.11 | 0.01 |
| 4.0 A | 1.55 | 37.9 | 320 | 8.43 | 0.00 |

the ring is 10543 Hz, which is 37.9 switching periods per cycle
```

Three things follow. The ring's period is longer than every window this file quotes but the longest:
the 20-period window every other table averages over contains half a cycle, so a peak-to-peak over it
is a fraction of a ring and not a ripple. The damping is the load's rather than the converter's - Q
falls from 6.21 at 1 A to 1.55 at 4 A - so a light load's ring survives eight ring periods while a
heavy one's is gone in one. And it is why the matched-grid number is the one to quote: at these
windows the simulated peak-to-peak is a fraction of a cycle of something the sizing formula has no
term for, and no window in this file is long enough to contain it at the design load.

What this does not do is put the ring in the waveform or predict its amplitude. It says how fast the
ring is and how long it lasts, which is what decides whether a window can see it at all.

## The core loss the efficiency table does not have

The Limits say core loss is absent and that the efficiency table is therefore optimistic above the
design load. The flux swing is set by the ripple, `dB = L dI / (N Ae)`, and Steinmetz gives the loss
from it, so the missing term can be written down and priced rather than only named.

```bash
python3 -c "from bucklab import converter; print(converter.core_loss_markdown(converter.core_loss_rows()))"
```
```
<!-- coreloss:start -->
| load | ripple | copper loss | core loss | core over copper |
| ---: | ---: | ---: | ---: | ---: |
| 0.5 A | 0.729 A | 0.0083 W | 0.3526 W | 42.28 |
| 1.0 A | 0.729 A | 0.0296 W | 0.3526 W | 11.92 |
| 2.0 A | 0.729 A | 0.1146 W | 0.3526 W | 3.08 |
| 4.0 A | 0.729 A | 0.4546 W | 0.3526 W | 0.78 |
<!-- coreloss:end -->
```

The answer is not a correction, it is the dominant term, and that is the finding. With a ferrite
Steinmetz fit of `150 f^1.24 B^2` in per-cubic-metre units on a 10-turn, 100 mm2, 50 mm core, the core
loses 0.35 W at every load - the ripple does not move with the load here, so neither does the core -
against 0.115 W of copper at 2 A. It overtakes copper somewhere between 4 and 5 A. So the efficiency
table is optimistic by a factor rather than by a point, and the three Steinmetz coefficients are
assumed values of the same standing as the on-resistance: the number says what the missing term is
capable of, not what this inductor does. Measuring it is a core-loss bench, which this repository does
not have.

## The loop with the switching in it, which the averaged model cannot answer

The Limits end the loop entry with the one question the averaged circuit cannot answer: the gain the
compensator leaves at the tank's resonance rises with the crossover, to 5.95 at 500 Hz, and whether
that is stable once the switching is in the loop is not resolved here. It is now. The same converter
is integrated with its duty updated once per period from the output sampled at the period boundary -
what a PWM modulator does - by the same single-zero compensator the averaged section computes, and
the load is stepped part way through.

The compensator and the resonance gain in the table are the averaged section's own, read from its
table rather than recomputed, so the two sections cannot disagree about the loop they both describe.

```bash
python3 -c "from bucklab import simulate as s; print(s.loop_switching_markdown(s.loop_switching_rows()))"
```
```
<!-- loop_switch:start -->
| target crossover | the averaged loop's gain at the resonance | the drop after the step | the ring's peak to peak after it | where it settles | settled in the window |
| ---: | ---: | ---: | ---: | ---: | --- |
| open loop | 0.00 | 0.872 V | 0.010 V | 4.9788 V | yes |
| 20 Hz | 0.24 | 0.301 V | 0.386 V | 4.5595 V | still converging |
| 50 Hz | 0.61 | 0.552 V | 0.327 V | 4.9788 V | yes |
| 100 Hz | 1.21 | 0.780 V | 0.131 V | 4.9999 V | yes |
| 200 Hz | 2.42 | 0.848 V | 0.035 V | 5.0000 V | yes |
| 500 Hz | 5.95 | 0.813 V | 0.059 V | 4.9999 V | yes |
| 1000 Hz | 11.25 | 0.774 V | 0.060 V | 4.9999 V | yes |
| 2000 Hz | 18.65 | 0.732 V | 0.046 V | 5.0001 V | yes |
<!-- loop_switch:end -->
```

The answer is that the switching does not destabilise it, and the margin is wider than the averaged
number suggests. At the top of the averaged section's own range - 500 Hz, where it leaves a gain of
5.95 at the 10.5 kHz double pole - the switching loop settles back to the reference and the ring after
the step is 59 mV peak to peak, and it is still settling there at 2 kHz, where the averaged gain at
the resonance is 18.65. The ring's amplitude falls as the crossover rises rather than growing: 386 mV
at 20 Hz against 46 at 2 kHz, which is the loop killing the tank's own ring faster than it can build.
So the bound the averaged section puts on the crossover is conservative in the direction that matters
- it rules out crossovers that the switching converter would have run perfectly well.

What this does not say is that the loop is well behaved everywhere. The 20 Hz row has not converged in
the window this runs and is reported as the error it had reached rather than as a settled value, and
the compensator here is the one the averaged section computes, with the duty clamped at nought and
one; a real modulator adds a minimum on-time, a current limit and a slope compensation this does not
have. What it settles is the question the Limits asked, which was about the switching and not about
the modulator.

## Licence

MIT, see [LICENSE](LICENSE).
