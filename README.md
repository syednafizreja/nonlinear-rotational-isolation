![Same peak top displacement, 48 percent lower peak base moment. A one-mass structure with a rotational spring at its base.](assets/readme_board.svg)

<p align="center">
  <a href="Interview_Presentation.pptx">Presentation</a>
  &nbsp;·&nbsp;
  <a href="Candidate_Study_Guide.pdf">Study guide</a>
  &nbsp;·&nbsp;
  <a href="results_elcentro/results.json">Saved results</a>
</p>

# Nonlinear rotational isolation

A record-specific model of an inverted-pendulum structure under the corrected El Centro north-south motion.

## The question

Can a nonlinear rotational spring reduce peak base moment by 35-60% while keeping the fixed-base peak top displacement?

## Result

The rate-independent design reduces peak base moment by **48.00%** and matches the fixed-base peak top displacement. The 48% target leaves 13 percentage points above the lower limit and 12 below the upper limit.

| Case | Peak top displacement | Peak base moment | Reduction |
|---|---:|---:|---:|
| Fixed base | 0.19784 m | 9.76692 kN m | Reference |
| Rate-independent spring | 0.19784 m | 5.07880 kN m | 48.00% |
| Rate-dependent, same spring | 0.19280 m | 5.17041 kN m | 47.06% |
| Rate-dependent, retuned | 0.19784 m | 5.07880 kN m | 48.00% |

The same-spring dashpot case isolates the effect of rate dependence. Its peak displacement is 2.55% below the fixed-base value. Retuning the spring and dashpot restores the displacement target.

## Model

The model has one 4,000 kg translational mass at the top of a 5 m massless member. The member's lateral stiffness and damping come from the specified 4 s period and 2% fixed-base damping ratio. The top displacement combines member flexure and base rotation:

```text
u = delta + h theta
k = m (2 pi / T)^2 = 9,869.6 N/m
c = 2 zeta m (2 pi / T) = 251.3 N s/m
```

For the isolated structure, translation and base-moment equilibrium are:

```text
m (u_ddot + a_g) + c delta_dot + k delta = 0
M_iso(theta, history, theta_dot) - h (c delta_dot + k delta) = 0
```

The base coordinate has no rotational inertia, so its moment equilibrium is quasi-static. The rate-independent spring uses bilinear kinematic hardening with a 5% post-yield tangent. The rate-dependent version adds a linear rotational dashpot in parallel. It is not a Perzyna model.

The solver uses Newmark average acceleration and Newton iterations. Bounded least squares tunes spring stiffness and yield moment to match the fixed-base peak displacement and target 48% moment reduction. The code checks the final residuals directly and uses a deterministic alternate starting point if needed.

## Figures

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="results_elcentro/04_moment_vs_top_displacement.png" width="100%" alt="Base moment against top displacement for the fixed-base and isolated structures">
      <sub>Structural response loop. This is not the spring's moment-rotation loop.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="results_elcentro/05_moment_vs_rotation.png" width="100%" alt="Spring moment against base rotation under the El Centro record">
      <sub>Rate-independent spring moment-rotation history.</sub>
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

The tests cover spring yield and unloading, both tuned design targets, and equilibrium residuals.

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
uv run --python 3.12 python scripts/make_readme_board.py
```

`RUN_WINDOWS.bat` checks for the downloaded record and then runs the analysis. It uses `uv` or Python 3.12.

## Limits

This is a one-record numerical demonstration, not a validated isolation-device design. It omits member mass, base rotational inertia, P-delta stiffness, device stroke and strength limits, and experimental calibration. The period-derived cantilever stiffness implies an ideal fixed-free Euler load of about 40.6 kN, close to the mass's 39.2 kN gravity load. A beam-column model with a defined axial load path is needed to assess P-delta effects.

The 2% damping ratio describes the fixed-base oscillator. The isolated system adds hysteretic or viscous energy loss, so its total effective damping is not 2%. The model does not close a full system energy balance. The record ends before free vibration decays, so endpoint displacement and rotation are not permanent residual values.

## Sources

- Newmark, N. M. (1959). "A Method of Computation for Structural Dynamics." *Journal of the Engineering Mechanics Division*, 85(EM3), 67-94. [doi:10.1061/JMCEA3.0000098](https://doi.org/10.1061/JMCEA3.0000098).
- Vibrationdata, [El Centro Earthquake Page](https://www.vibrationdata.com/elcentro.htm). The recording instrument sat on a substation building floor, not at a free-field site. The source warns that soil-structure interaction may have under-represented high-frequency motion. See [`ground_motions/SOURCE.txt`](ground_motions/SOURCE.txt) for record details and the expected checksum.
