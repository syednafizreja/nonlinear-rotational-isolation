# Nonlinear rotational-base isolation

**A record-specific study of base-moment relief in a 4,000 kg inverted-pendulum model.**

The design keeps the fixed-base peak top displacement while reducing peak base moment by **48%** under the corrected El Centro north-south motion. The project compares a rate-independent bilinear spring with a rate-dependent spring-and-dashpot model.

| Response | Fixed base | Rate-independent | Rate-dependent, retuned |
|---|---:|---:|---:|
| Peak top displacement | 0.19784 m | 0.19784 m | 0.19784 m |
| Peak base moment | 9.76692 kN m | 5.07880 kN m | 5.07880 kN m |
| Moment reduction | Reference | 48.00% | 48.00% |

The dashpot comparison with the spring parameters held fixed reduces moment by 47.06%, but also lowers peak top displacement by 2.55%. The retuned rate-dependent case meets both targets.

<table>
  <tr>
    <td><img src="results_elcentro/04_moment_vs_top_displacement.png" width="100%" alt="Base moment plotted against top displacement for the fixed-base and isolated structures"></td>
    <td><img src="results_elcentro/05_moment_vs_rotation.png" width="100%" alt="Base moment plotted against base rotation for the nonlinear rotational spring"></td>
  </tr>
  <tr>
    <td align="center"><sub>Structural response loop. The plotted moment is not the isolator's constitutive loop.</sub></td>
    <td align="center"><sub>Spring moment-rotation history under the same record.</sub></td>
  </tr>
</table>

## Model

The model has one translational mass at the top of a 5 m massless member. A nonlinear rotational coordinate connects the member to the base. The fixed-base period and damping ratio define the member's lateral stiffness and viscous damping:

```text
omega_n = 2 pi / T
k = m omega_n^2 = 9,869.6 N/m
c = 2 zeta m omega_n = 251.3 N s/m
u = delta + h theta
```

For the isolated structure, the equations are:

```text
m (u_ddot + a_g) + c delta_dot + k delta = 0
M_iso(theta, history, theta_dot) - h (c delta_dot + k delta) = 0
```

The base coordinate has no rotational inertia, so moment equilibrium is quasi-static. The rate-independent spring uses bilinear kinematic hardening with a 5% post-yield tangent. The rate-dependent comparison puts a linear rotational dashpot in parallel with that spring. It is not a Perzyna model.

The solver uses Newmark average acceleration and Newton iterations. Bounded least squares tunes spring stiffness and yield moment to match the fixed-base peak top displacement and target a 48% moment reduction. The code checks the final residuals directly and tries a deterministic alternate starting point when needed.

## Results

The main input contains 2,688 samples at 0.02 s intervals, spans 53.74 s, and has a peak absolute acceleration of 0.34874 g. The model uses it without amplitude scaling.

The tuned rate-independent parameters are `Ktheta = 351.07 kN m/rad`, `My = 4.995 kN m`, and `alpha = 0.05`. The retuned rate-dependent case uses `Ktheta = 350.71 kN m/rad`, `My = 4.871 kN m`, and `Ctheta = 8.931 kN m s/rad`.

The saved results report at most three Newton iterations. The largest equilibrium residuals are `5.55e-10 N` in translation and `4.55e-12 N m` in moment. Halving the time step changes the rate-independent peak displacement by 0.0564% and peak moment by 0.00671%. For the retuned rate-dependent case, the changes are 0.0432% and 0.0172%.

Open [`results_elcentro/results.json`](results_elcentro/results.json) for the full metrics and [`Candidate_Study_Guide.pdf`](Candidate_Study_Guide.pdf) for the derivation, model checks, and oral-defense questions. The [12-slide interview presentation](Interview_Presentation.pptx) presents the result and limitations.

## Reproduce the analysis

The raw accelerogram is not stored here because the source page does not state redistribution terms. Download the corrected north-south file from [Vibrationdata](https://www.vibrationdata.com/elcentro.htm) and verify its SHA-256 before running the model:

```powershell
New-Item -ItemType Directory -Force .\ground_motions | Out-Null
Invoke-WebRequest https://www.vibrationdata.com/elcentro_NS.dat -OutFile .\ground_motions\elcentro_NS.dat
$expected = "FD6E0EC6EC0D8EB8FF01152CE86B8F2A815F18FD95BDC32FC7A655CD70DD45B0"
$actual = (Get-FileHash .\ground_motions\elcentro_NS.dat -Algorithm SHA256).Hash
if ($actual -ne $expected) { throw "The downloaded motion does not match the documented record." }
```

Install [uv](https://docs.astral.sh/uv/) and run the tests and analysis from the repository root:

```powershell
uv run --python 3.12 --with-requirements requirements.txt python -m unittest discover -s tests -v
uv run --python 3.12 --with-requirements requirements.txt python rotational_isolation.py --record ground_motions\elcentro_NS.dat --out results_elcentro
```

Or run `RUN_WINDOWS.bat`. It checks for the downloaded record, then uses `uv` or Python 3.12.

The repository includes the numerical results and structural-response figures. It does not include the raw ground-motion CSV or the full response-history CSV files. The analysis recreates those files locally after you download the record.

## Limits

This is a one-record numerical demonstration, not a validated isolation-device design. It omits member mass, base rotational inertia, P-delta stiffness, device stroke and strength limits, and experimental calibration. The period-derived cantilever stiffness implies an ideal fixed-free Euler load of about 40.6 kN, close to the mass's 39.2 kN gravity load. This calls for a P-delta check, but does not prove instability. A beam-column model with a defined axial load path is needed.

The 2% damping ratio describes the fixed-base oscillator. The isolated system adds hysteretic or viscous energy loss, so its total effective damping is not 2%. The model does not close a full system energy balance, and the record ends before free vibration decays. Endpoint displacement and rotation are not permanent residual values.

## Sources

- Newmark, N. M. (1959). "A Method of Computation for Structural Dynamics." *Journal of the Engineering Mechanics Division*, 85(EM3), 67-94. [doi:10.1061/JMCEA3.0000098](https://doi.org/10.1061/JMCEA3.0000098).
- Vibrationdata, [El Centro Earthquake Page](https://www.vibrationdata.com/elcentro.htm). The recording instrument sat on a substation building floor, not at a free-field site. The source warns that soil-structure interaction may have under-represented high-frequency motion. See [`ground_motions/SOURCE.txt`](ground_motions/SOURCE.txt) for the record details and checksum.
