![Same peak top displacement, 48 percent lower peak base moment. A one-mass structure with a rotational spring at its base.](assets/readme_board.svg)

<p align="center">
  <a href="Interview_Presentation.pptx">Presentation</a>
  &nbsp;·&nbsp;
  <a href="Candidate_Study_Guide.pdf">Study guide</a>
  &nbsp;·&nbsp;
  <a href="results_elcentro/results.json">Saved results</a>
  &nbsp;·&nbsp;
  <a href="results_opensees_elcentro/results.json">OpenSeesPy results</a>
  &nbsp;·&nbsp;
  <a href="AI_DISCLOSURE.md">AI assistance disclosure</a>
</p>

# Nonlinear rotational isolation

A record-specific model of an inverted-pendulum structure under the corrected El Centro north-south motion.

## The question

Can a nonlinear rotational spring reduce peak base moment by 35-60% while keeping the fixed-base peak top displacement?

## Result

The OpenSeesPy rate-independent design reduces peak base moment by **48.00%** and matches the fixed-base peak top displacement. The 48% target leaves 13 percentage points above the lower limit and 12 below the upper limit.

| Case | Peak top displacement | Peak base moment | Reduction |
|---|---:|---:|---:|
| Fixed base | 0.197831 m | 9.766287 kN m | Reference |
| Rate-independent spring | 0.197831 m | 5.078469 kN m | 48.00% |
| Rate-dependent, same spring | 0.192787 m | 5.169976 kN m | 47.06% |
| Rate-dependent, retuned | 0.197831 m | 5.078469 kN m | 48.00% |

The same-spring dashpot case isolates the effect of rate dependence. Its peak displacement is 2.55% below the fixed-base value. Retuning the spring and dashpot restores the displacement target.

## Model

The model has one 4,000 kg translational mass at the top of a 5 m massless member. The member's lateral stiffness and damping come from the specified 4 s period and 2% fixed-base damping ratio. The top displacement combines member flexure and base rotation:

```text
u = delta + h theta
k = m (2 pi / T)^2 = 9,869.6 N/m
c = 2 zeta m (2 pi / T) = 251.3 N s/m
```

This is an in-plane (2D) SDOF model of the inverted-pendulum-like
structure: every property is evaluated in one lateral direction, one vertical
plane, and one translational degree of freedom. The vertical load path,
torsion, axial deformation, P-delta effects, soil-foundation interaction, and
three-dimensional modes are outside the requested demonstrator. The 4,000 kg
is lumped at the top, while the 5 m member is massless.

For the isolated structure, translation and base-moment equilibrium are:

```text
m (u_ddot + a_g) + c_s delta_dot + k_s delta = 0
M_iso(theta, history, theta_dot) + c_theta theta_dot
    - h (c_s delta_dot + k_s delta) = 0

u = delta + h theta
delta_dot = u_dot - h theta_dot
M_iso = bilinear_kinematic(theta, history)
```

The base coordinate has no rotational inertia, so its moment equilibrium is quasi-static. The rate-independent spring uses bilinear kinematic hardening with a 5% post-yield tangent. The rate-dependent version adds a linear rotational dashpot in parallel. It is not a Perzyna model.

The response histories distinguish the hysteretic spring moment, `M_h`, from the total device moment, `M_device = M_h + c_theta*theta_dot`. Transmitted-moment and performance metrics use `M_device`; the spring moment-rotation plot and its yield limits use `M_h`. CSV histories include both components.

The solver uses Newmark average acceleration and Newton iterations. Bounded least squares tunes spring stiffness and yield moment to match the fixed-base peak displacement and target 48% moment reduction. The code checks the final residuals directly and uses a deterministic alternate starting point if needed.

### Fixed-base change from the isolated model

The fixed-base reference has `theta = theta_dot = theta_ddot = 0`, so
`u = delta` and the moment equation is not required. Its equation of motion
reduces to:

```text
m (u_ddot + a_g) + c_s u_dot + k_s u = 0
M_fixed = h (c_s u_dot + k_s u)
```

For the isolated model, the base rotation releases the fictitious rotational
constraint. The same top translation now contains member flexure and rigid
geometric rotation, and the transmitted moment is supplied by the nonlinear
spring and optional dashpot instead of an infinitely stiff base:

```text
Fixed:       m(u_ddot+a_g) + c_s u_dot + k_s u = 0
Isolated:    m(u_ddot+a_g) + c_s delta_dot + k_s delta = 0
             M_spring(theta,history) + c_theta theta_dot
                 - h(c_s delta_dot+k_s delta) = 0
```

The Newmark average-acceleration scheme uses `beta = 0.25`,
`gamma = 0.5`. At each time step, a Newton iteration solves the translation
and quasi-static rotation equations together. The implementation checks both
force and moment residuals and uses a 40-iteration safety limit.

### Parameter tuning

The rate-independent parameters are chosen in normalized logarithmic space:

```text
Ktheta = k_factor * h^2 * k_s
My = my_ratio * peak_fixed_base_moment
```

A bounded `scipy.optimize.least_squares` loop minimizes
`(u_peak/u_fixed_peak - 1, moment_reduction - 48%)` from two deterministic
starting points. The 48% target is a mid-range design choice inside the
required 35-60% interval. The rate-dependent extension first keeps the
rate-independent parameters and adds a chosen loss factor, then performs a
second bounded retuning of `Ktheta` and `My` with the same two targets.

## Figures

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="results_elcentro/04_moment_vs_top_displacement.png" width="100%" alt="Base moment against top displacement for the fixed-base and isolated structures">
      <sub>Structural response loop. This is not the spring's moment-rotation loop.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="results_elcentro/05_moment_vs_rotation.png" width="100%" alt="Spring moment against base rotation under the El Centro record">
      <sub>Hysteretic spring moment-rotation history; the dashpot moment is excluded.</sub>
    </td>
  </tr>
</table>

The eight saved response figures and full metrics are in [`results_elcentro`](results_elcentro/). The README hero graphic is generated from `results_elcentro/results.json` by `scripts/make_readme_board.py`.

## Verification

| Check | Result |
|---|---:|
| Maximum Newton iterations | 3 |
| Maximum force residual | 5.55e-10 N |
| Maximum moment residual | 4.55e-12 N m |
| Rate-independent peak displacement change when halving the time step | 0.0564% |
| Rate-independent peak moment change when halving the time step | 0.00671% |
| Retuned rate-dependent peak displacement change when halving the time step | 0.0432% |
| Retuned rate-dependent peak moment change when halving the time step | 0.0172% |

The tests cover spring yield and unloading, both tuned design targets, equilibrium residuals for all three isolated response branches, and consistency between reported peak metrics and response arrays. Record-dependent tests are clearly skipped when the optional El Centro file is absent; the remaining tests still run.

### OpenSeesPy implementation

`opensees_rotational_isolation.py` independently builds and solves the model in
OpenSeesPy. A massless rigid arm connects the base rotation to the member
deformation; parallel zero-length elastic and viscous elements represent the
member, and a `Steel01` zero-length rotational spring represents the
rate-independent hysteresis. The rate-dependent cases add a parallel
rotational `Viscous` element. The 4,000 kg mass is assigned to the top node and
the record is applied with `UniformExcitation`. OpenSees performs the time
integration; bounded least squares calls OpenSees for each calibration
evaluation. Lagrange multipliers enforce the beam rigid-link constraints.

The script runs the fixed-base reference, calibrates the rate-independent
spring, runs the same-parameter rate-dependent comparison, and retunes the
rate-dependent case. It writes `results.json`, response histories, and a
comparison figure ([view it](results_opensees_elcentro/opensees_comparison.png)).
OpenSees material stresses are stored separately as
hysteretic spring moment and total device moment. The script also compares its
time histories against the existing Newmark solver using the same parameters.

Each recorded-motion run also performs a one-factor-at-a-time sensitivity
study around the calibrated rate-independent design. It varies rotational
stiffness, yield moment, and post-yield ratio independently by +/-20%, without
retuning the other parameters. The JSON summary and
[`parameter_sensitivity.csv`](results_opensees_elcentro/parameter_sensitivity.csv)
report displacement difference, moment reduction, equilibrium residuals, and
whether each case remains in the required 35-60% moment-reduction interval.
These cases use the same El Centro record and do not establish robustness
across earthquakes.
On this record, every perturbed case remains within the moment-reduction
interval, but a +/-20% stiffness change produces a 21.60-23.27% top-displacement
mismatch. The design therefore needs tight stiffness calibration to meet both
targets; the moment-reduction target alone is less sensitive in this range.
The presentation and study guide include this sensitivity finding.

```powershell
uv run --python 3.12 --with-requirements requirements.txt python opensees_rotational_isolation.py --record ground_motions\elcentro_NS.dat --out results_opensees_elcentro
```

OpenSeesPy is listed in `requirements.txt`; no separate OpenSees executable is
required. The parity test uses a deterministic synthetic input and checks
fixed-base, rate-independent, and rate-dependent histories, along with force
and moment equilibrium.

The checked-in OpenSeesPy 3.8.0 run above uses the checksum-verified El
Centro record. Its rate-independent parameters are Ktheta = 350.873 kN m/rad,
My = 4.995 kN m, and a 5% post-yield tangent ratio. Both OpenSees calibration
loops meet the displacement and moment targets. Across all three isolated
branches, the maximum
reported force-equilibrium residual is `9.57e-8 N`, the maximum
moment-equilibrium residual is `2.73e-12 N m`, and the maximum Newton count is
3. Against the independent Python/Newmark solver, peak displacement differs by
less than 0.052% and peak total-device and hysteretic-spring moments by less
than 0.007% across all three isolated branches.

For the interview submission, [AI assistance and declared scope](AI_DISCLOSURE.md)
documents which parts were supported by AI and which conclusions require your
own review.

## Run it again

The source page does not state redistribution terms, so the raw accelerogram is not included. Download the corrected north-south file and verify its checksum:

```powershell
New-Item -ItemType Directory -Force .\ground_motions | Out-Null
Invoke-WebRequest https://www.vibrationdata.com/elcentro_NS.dat -OutFile .\ground_motions\elcentro_NS.dat
$expected = "FD6E0EC6EC0D8EB8FF01152CE86B8F2A815F18FD95BDC32FC7A655CD70DD45B0"
$actual = (Get-FileHash .\ground_motions\elcentro_NS.dat -Algorithm SHA256).Hash
if ($actual -ne $expected) { throw "The downloaded motion does not match the documented record." }
```

From the repository root, install [uv](https://docs.astral.sh/uv/), then run the tests and recorded-motion analysis:

```powershell
uv run --python 3.12 --with-requirements requirements.txt python -m unittest discover -s tests -v
uv run --python 3.12 --with-requirements requirements.txt python rotational_isolation.py --record ground_motions\elcentro_NS.dat --out results_elcentro
uv run --python 3.12 --with-requirements requirements.txt python opensees_rotational_isolation.py --record ground_motions\elcentro_NS.dat --out results_opensees_elcentro
uv run --python 3.12 python scripts/make_readme_board.py
uv run --python 3.12 --with-requirements requirements.txt python scripts/build_interview_materials.py
```

On Windows, run `RUN_WINDOWS.bat` from the repository root. It checks the record's SHA-256, runs the tests and both analyses, then rebuilds the README graphic, presentation, and study guide. It uses `uv` or Python 3.12.

## Limits

This is a one-record numerical demonstration, not a validated isolation-device design. It omits member mass, base rotational inertia, P-delta stiffness, device stroke and strength limits, and experimental calibration. The period-derived cantilever stiffness implies an ideal fixed-free Euler load of about 40.6 kN, close to the mass's 39.2 kN gravity load. A beam-column model with a defined axial load path is needed to assess P-delta effects.

The 2% damping ratio describes the fixed-base oscillator. The isolated system adds hysteretic or viscous energy loss, so its total effective damping is not 2%. The model does not close a full system energy balance. The record ends before free vibration decays, so endpoint displacement and rotation are not permanent residual values.

## Sources

- Newmark, N. M. (1959). "A Method of Computation for Structural Dynamics." *Journal of the Engineering Mechanics Division*, 85(EM3), 67-94. [doi:10.1061/JMCEA3.0000098](https://doi.org/10.1061/JMCEA3.0000098).
- Vibrationdata, [El Centro Earthquake Page](https://www.vibrationdata.com/elcentro.htm). The recording instrument sat on a substation building floor, not at a free-field site. The source warns that soil-structure interaction may have under-represented high-frequency motion. See [`ground_motions/SOURCE.txt`](ground_motions/SOURCE.txt) for record details and the expected checksum.
- See [`docs/ground-motion-data-policy.md`](docs/ground-motion-data-policy.md) for the record-access and redistribution constraints behind the one-record scope.
