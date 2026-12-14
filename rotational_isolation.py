#!/usr/bin/env python3
"""Nonlinear rotational-base isolation of a 4 s inverted-pendulum oscillator.

Reproducible educational model:
- 4,000 kg lumped mass at the top of a 5 m massless cantilever.
- Fixed-base period = 4.0 s; structural damping = 2% of critical.
- Massless base-rotation coordinate in static moment equilibrium.
- Bilinear kinematic-hardening rotational spring (rate-independent).
- Optional parallel rotational dashpot (rate-dependent extension).
- Newmark average-acceleration integration + Newton iterations.
- Least-squares tuning of Ktheta and My to match peak top displacement and
  achieve a prescribed base-moment reduction.

The default excitation is an explicitly SYNTHETIC, seeded, band-limited
earthquake-like accelerogram. It is not a recorded earthquake. To substitute
a real two-column record [time_s, acceleration_g], use --record path/to/file.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from scipy.signal import butter, sosfiltfilt
from scipy.optimize import least_squares

G = 9.80665
MASS = 4000.0
HEIGHT = 5.0
T_FIXED = 4.0
ZETA_FIXED = 0.02
OMEGA_FIXED = 2.0 * np.pi / T_FIXED
K_STRUCT = MASS * OMEGA_FIXED**2
C_STRUCT = 2.0 * ZETA_FIXED * MASS * OMEGA_FIXED
EI_EQ = K_STRUCT * HEIGHT**3 / 3.0
BETA = 0.25
GAMMA = 0.50
POST_YIELD_RATIO = 0.05
TARGET_REDUCTION = 0.48
TARGET_DISP_TOL = 0.005  # numerical design tolerance, 0.5%
TUNING_RESIDUAL_TOL = 1e-4
TUNING_STARTS = ((1.0, 0.25), (2.0, 0.5))
RATE_LOSS_FACTOR = 0.04  # eta = omega_fixed*c_theta/K_theta


def synthetic_ground_motion(dt: float = 0.01, duration: float = 20.0,
                            seed: int = 14, pga_g: float = 0.30):
    """Create a deterministic artificial motion; return t, ag (m/s^2)."""
    t = np.arange(0.0, duration + 0.5 * dt, dt)
    rng = np.random.default_rng(seed)
    white = rng.normal(size=t.size)
    # Broad band deliberately straddles the oscillator's higher-frequency
    # seismic input content; this is a numerical test motion, not a record.
    sos = butter(4, [0.40, 2.00], btype="bandpass", fs=1.0 / dt, output="sos")
    band = sosfiltfilt(sos, white)
    envelope = (1.0 - np.exp(-t / 0.30)) * np.exp(-t / 4.50)
    ag = band * envelope
    ag *= (pga_g * G) / np.max(np.abs(ag))
    return t, ag


def read_two_column_record(path: Path):
    """Read whitespace/comma separated time[s], acceleration[g] data."""
    arr = np.genfromtxt(path, delimiter=None, comments="#")
    if arr.ndim != 2 or arr.shape[1] < 2:
        # Also try comma-separated files.
        arr = np.genfromtxt(path, delimiter=",", comments="#")
    arr = arr[np.all(np.isfinite(arr[:, :2]), axis=1)]
    if len(arr) < 3:
        raise ValueError("Record must contain at least three rows of time and acceleration.")
    t = arr[:, 0].astype(float)
    ag = arr[:, 1].astype(float) * G
    dtv = np.diff(t)
    if np.any(dtv <= 0):
        raise ValueError("Time column must be strictly increasing.")
    dt = float(np.median(dtv))
    if np.max(np.abs(dtv - dt)) > 1e-4 * dt:
        raise ValueError("This implementation expects a uniformly sampled record.")
    return t, ag


def fixed_base_newmark(ag: np.ndarray, dt: float):
    """Linear SDOF fixed-base reference, average-acceleration Newmark."""
    n = len(ag)
    u = np.zeros(n); v = np.zeros(n); a = np.zeros(n)
    a[0] = -ag[0]
    a_fac = 1.0 / (BETA * dt**2)
    v_fac = GAMMA / (BETA * dt)
    k_eff = MASS * a_fac + C_STRUCT * v_fac + K_STRUCT
    for i in range(1, n):
        u_pred = u[i-1] + dt*v[i-1] + dt**2*(0.5-BETA)*a[i-1]
        v_pred = v[i-1] + dt*(1.0-GAMMA)*a[i-1]
        # Exact solution of the linear equilibrium equation at this step.
        u[i] = -(MASS*(-a_fac*u_pred + ag[i]) +
                 C_STRUCT*(v_pred - v_fac*u_pred)) / k_eff
        a[i] = (u[i] - u_pred) * a_fac
        v[i] = v_pred + GAMMA*dt*a[i]
    fs = K_STRUCT*u + C_STRUCT*v
    return {"u": u, "v": v, "a": a, "delta": u.copy(),
            "delta_dot": v.copy(), "Fs": fs, "M": HEIGHT*fs}


def bilinear_kinematic(theta: float, p_old: float, k0: float,
                       my: float, alpha: float):
    """Return moment, trial plastic rotation, consistent tangent.

    M = K0*(theta-p); backstress = H*p; yield |M-H*p| <= My.
    H is selected so the post-yield tangent is alpha*K0.
    """
    if not 0.0 <= alpha < 1.0:
        raise ValueError("post-yield ratio alpha must lie in [0, 1).")
    hardening = (alpha / (1.0-alpha))*k0 if alpha > 0.0 else 0.0
    xi_trial = k0*(theta-p_old) - hardening*p_old
    f_trial = abs(xi_trial) - my
    if f_trial <= 1e-10:
        p = p_old
        moment = k0*(theta-p)
        tangent = k0
    else:
        dp = f_trial/(k0+hardening) * np.sign(xi_trial)
        p = p_old + dp
        moment = k0*(theta-p)
        tangent = (k0*hardening/(k0+hardening)) if hardening > 0 else 0.0
    return moment, p, tangent


def isolated_newmark(ag: np.ndarray, dt: float, ktheta: float, my: float,
                     alpha: float = POST_YIELD_RATIO, ctheta: float = 0.0):
    """Coupled top translation + massless base rotation time-history solver.

    EOM: m*(u_ddot + ag) + c_s*delta_dot + k_s*delta = 0
    Base moment equilibrium: M_h(theta,p) + c_theta*theta_dot
                             - h*(c_s*delta_dot + k_s*delta) = 0
    with delta = u - h*theta.
    """
    n = len(ag)
    u = np.zeros(n); v = np.zeros(n); a = np.zeros(n)
    th = np.zeros(n); vth = np.zeros(n); ath = np.zeros(n)
    p = np.zeros(n); fs = np.zeros(n)
    mh = np.zeros(n); m_device = np.zeros(n)
    delta = np.zeros(n); delta_dot = np.zeros(n)
    force_residual_max = 0.0; moment_residual_max = 0.0
    iteration_counts = []
    a[0] = -ag[0]
    a_fac = 1.0/(BETA*dt**2)
    v_fac = GAMMA/(BETA*dt)

    for i in range(1, n):
        # Newmark predictors for both kinematic coordinates. theta has no
        # inertia in this idealised model, but its velocity is still needed
        # for the parallel rotational dashpot.
        u_pred = u[i-1] + dt*v[i-1] + dt**2*(0.5-BETA)*a[i-1]
        v_pred = v[i-1] + dt*(1.0-GAMMA)*a[i-1]
        th_pred = th[i-1] + dt*vth[i-1] + dt**2*(0.5-BETA)*ath[i-1]
        vth_pred = vth[i-1] + dt*(1.0-GAMMA)*ath[i-1]

        ui = u[i-1] + dt*v[i-1]
        thi = th[i-1] + dt*vth[i-1]
        p_trial = p[i-1]
        converged = False

        for iteration in range(40):
            ai = (ui-u_pred)*a_fac
            vi = v_pred + GAMMA*dt*ai
            athi = (thi-th_pred)*a_fac
            vthi = vth_pred + GAMMA*dt*athi
            d = ui - HEIGHT*thi
            dd = vi - HEIGHT*vthi
            f_struct = K_STRUCT*d + C_STRUCT*dd
            m_h, p_try, kt = bilinear_kinematic(
                thi, p[i-1], ktheta, my, alpha)
            m_device_trial = m_h + ctheta*vthi
            r1 = MASS*(ai + ag[i]) + f_struct
            r2 = m_device_trial - HEIGHT*f_struct

            d_struct = K_STRUCT + C_STRUCT*v_fac
            jac = np.array([
                [MASS*a_fac + d_struct, -HEIGHT*d_struct],
                [-HEIGHT*d_struct,
                 kt + ctheta*v_fac + HEIGHT**2*d_struct]
            ])
            resid = np.array([r1, r2])
            try:
                correction = np.linalg.solve(jac, -resid)
            except np.linalg.LinAlgError as exc:
                raise RuntimeError(f"Singular Newton matrix at step {i}.") from exc
            ui += correction[0]
            thi += correction[1]
            if np.linalg.norm(resid, ord=np.inf) < 1e-7 and \
                    np.linalg.norm(correction, ord=np.inf) < 1e-10:
                p_trial = p_try
                force_residual_max = max(force_residual_max, abs(r1))
                moment_residual_max = max(moment_residual_max, abs(r2))
                converged = True
                break
        if not converged:
            raise RuntimeError(f"Newton iteration failed at t={i*dt:.4f} s.")

        u[i] = ui; th[i] = thi; p[i] = p_trial
        a[i] = (ui-u_pred)*a_fac
        v[i] = v_pred + GAMMA*dt*a[i]
        ath[i] = (thi-th_pred)*a_fac
        vth[i] = vth_pred + GAMMA*dt*ath[i]
        delta[i] = u[i] - HEIGHT*th[i]
        delta_dot[i] = v[i] - HEIGHT*vth[i]
        fs[i] = K_STRUCT*delta[i] + C_STRUCT*delta_dot[i]
        mh[i], _, _ = bilinear_kinematic(
            th[i], p[i-1], ktheta, my, alpha
        )
        m_device[i] = mh[i] + ctheta*vth[i]
        iteration_counts.append(iteration+1)

    return {"u":u, "v":v, "a":a, "theta":th, "theta_dot":vth,
            "theta_acc":ath, "p":p, "delta":delta,
            "delta_dot":delta_dot, "Fs":fs, "M_h":mh,
            "M_device":m_device,
            "iterations":np.asarray(iteration_counts),
            "max_force_residual_N":float(force_residual_max),
            "max_moment_residual_Nm":float(moment_residual_max)}


def response_metrics(t: np.ndarray, response: dict, reference: dict,
                     dt: float, ctheta: float, my: float):
    u_ref = float(np.max(np.abs(reference["u"])))
    m_ref = float(np.max(np.abs(reference["M"])))
    u_peak = float(np.max(np.abs(response["u"])))
    m_peak = float(np.max(np.abs(response["M_device"])))
    m_h_peak = float(np.max(np.abs(response["M_h"])))
    theta = response["theta"]
    dp = np.diff(response["p"])
    plastic_diss = float(my*np.sum(np.abs(dp)))
    viscous_rot_diss = float(ctheta*np.sum(response["theta_dot"]**2)*dt)
    structural_diss = float(C_STRUCT*np.sum(response["delta_dot"]**2)*dt)
    ipeak = int(np.argmax(np.abs(response["u"])))
    return {
        "peak_top_displacement_m":u_peak,
        "peak_top_displacement_time_s":float(t[ipeak]),
        "peak_base_moment_kNm":m_peak/1000.0,
        "peak_hysteretic_spring_moment_kNm":m_h_peak/1000.0,
        "base_moment_reduction_percent":100.0*(1.0-m_peak/m_ref),
        "top_displacement_difference_percent":100.0*(u_peak/u_ref-1.0),
        "peak_base_rotation_rad":float(np.max(np.abs(theta))),
        "peak_base_rotation_deg":float(np.rad2deg(np.max(np.abs(theta)))),
        "peak_member_flexural_deformation_m":float(np.max(np.abs(response["delta"]))),
        "top_displacement_at_record_end_m":float(response["u"][-1]),
        "base_rotation_at_record_end_rad":float(theta[-1]),
        "plastic_dissipation_J":plastic_diss,
        "rotational_dashpot_dissipation_J":viscous_rot_diss,
        "structural_viscous_dissipation_J":structural_diss,
        "max_newton_iterations":int(np.max(response["iterations"])) if len(response["iterations"]) else 0,
    }


def tune_rate_independent(ag, dt, reference):
    u_ref = np.max(np.abs(reference["u"]))
    m_ref = np.max(np.abs(reference["M"]))
    def objective(log_params):
        kfac, myratio = np.exp(log_params)
        try:
            out = isolated_newmark(ag, dt, kfac*HEIGHT**2*K_STRUCT,
                                   myratio*m_ref, POST_YIELD_RATIO, 0.0)
        except RuntimeError:
            return np.array([10.0, 10.0])
        u_ratio = np.max(np.abs(out["u"]))/u_ref
        reduction = 1.0 - np.max(np.abs(out["M_device"]))/m_ref
        return np.array([u_ratio-1.0, reduction-TARGET_REDUCTION])
    solution = None
    for start in TUNING_STARTS:
        candidate = least_squares(objective, np.log(start),
            bounds=(np.log([0.1, 0.01]), np.log([30.0, 5.0])),
            xtol=1e-10, ftol=1e-10, gtol=1e-10, max_nfev=150)
        if solution is None or np.max(np.abs(candidate.fun)) < np.max(np.abs(solution.fun)):
            solution = candidate
        if np.max(np.abs(candidate.fun)) <= TUNING_RESIDUAL_TOL:
            solution = candidate
            break
    if np.max(np.abs(solution.fun)) > TUNING_RESIDUAL_TOL:
        raise RuntimeError(
            "Rate-independent tuning did not meet both targets; "
            f"best residuals={solution.fun.tolist()}, termination={solution.message}"
        )
    kfac, myratio = np.exp(solution.x)
    return kfac*HEIGHT**2*K_STRUCT, myratio*m_ref, solution


def tune_rate_dependent(ag, dt, reference, loss_factor=RATE_LOSS_FACTOR):
    u_ref = np.max(np.abs(reference["u"]))
    m_ref = np.max(np.abs(reference["M"]))
    def objective(log_params):
        kfac, myratio = np.exp(log_params)
        k0 = kfac*HEIGHT**2*K_STRUCT
        ctheta = loss_factor*k0/OMEGA_FIXED
        try:
            out = isolated_newmark(ag, dt, k0, myratio*m_ref,
                                   POST_YIELD_RATIO, ctheta)
        except RuntimeError:
            return np.array([10.0,10.0])
        u_ratio = np.max(np.abs(out["u"]))/u_ref
        reduction = 1.0 - np.max(np.abs(out["M_device"]))/m_ref
        return np.array([u_ratio-1.0, reduction-TARGET_REDUCTION])
    solution = None
    for start in TUNING_STARTS:
        candidate = least_squares(objective, np.log(start),
            bounds=(np.log([0.1,0.01]),np.log([30.0,5.0])),
            xtol=1e-10,ftol=1e-10,gtol=1e-10,max_nfev=150)
        if solution is None or np.max(np.abs(candidate.fun)) < np.max(np.abs(solution.fun)):
            solution = candidate
        if np.max(np.abs(candidate.fun)) <= TUNING_RESIDUAL_TOL:
            solution = candidate
            break
    if np.max(np.abs(solution.fun)) > TUNING_RESIDUAL_TOL:
        raise RuntimeError(
            "Rate-dependent tuning did not meet both targets; "
            f"best residuals={solution.fun.tolist()}, termination={solution.message}"
        )
    kfac, myratio = np.exp(solution.x)
    k0 = kfac*HEIGHT**2*K_STRUCT
    return k0, myratio*m_ref, loss_factor*k0/OMEGA_FIXED, solution


def save_figures(out_dir: Path, t, ag, reference, ri, rd, k0, my, ctheta):
    out_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size":10, "axes.grid":True, "grid.alpha":0.25,
                         "figure.dpi":150, "savefig.dpi":220})
    # Input motion
    fig, ax = plt.subplots(figsize=(9,3.2))
    ax.plot(t, ag/G, lw=0.8)
    ax.set(xlabel="Time (s)", ylabel="Ground acceleration (g)",
           title="Input ground acceleration")
    fig.tight_layout(); fig.savefig(out_dir/"01_ground_motion.png"); plt.close(fig)
    # Top displacement
    fig, ax = plt.subplots(figsize=(9,3.6))
    ax.plot(t, reference["u"], label="Fixed base", lw=1.15)
    ax.plot(t, ri["u"], label="Rate-independent", lw=1.0)
    ax.plot(t, rd["u"], label="Rate-dependent (same spring parameters)", lw=1.0)
    ax.set(xlabel="Time (s)", ylabel="Top displacement relative to ground (m)",
           title="Top displacement time histories")
    ax.legend(ncol=3,fontsize=8); fig.tight_layout(); fig.savefig(out_dir/"02_top_displacement.png"); plt.close(fig)
    # Base moment time history
    fig, ax = plt.subplots(figsize=(9,3.6))
    ax.plot(t, reference["M"]/1000, label="Fixed base", lw=1.1)
    ax.plot(t, ri["M_device"]/1000, label="Rate-independent", lw=1.0)
    ax.plot(t, rd["M_device"]/1000, label="Rate-dependent (same spring parameters)", lw=1.0)
    ax.set(xlabel="Time (s)", ylabel="Transmitted base moment (kN m)",
           title="Transmitted base moment time histories")
    ax.legend(ncol=3,fontsize=8); fig.tight_layout(); fig.savefig(out_dir/"03_base_moment.png"); plt.close(fig)
    # M-u loops
    fig, ax = plt.subplots(figsize=(6.6,5.0))
    ax.plot(reference["u"], reference["M"]/1000, label="Fixed base", lw=1.0)
    ax.plot(ri["u"], ri["M_device"]/1000, label="Rate-independent", lw=0.85)
    ax.plot(rd["u"], rd["M_device"]/1000, label="Rate-dependent", lw=0.85)
    ax.set(xlabel="Top displacement relative to ground (m)", ylabel="Base moment (kN m)",
           title="Base moment - top displacement response")
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(out_dir/"04_moment_vs_top_displacement.png"); plt.close(fig)
    # Rotational spring loops
    fig, ax = plt.subplots(figsize=(6.6,5.0))
    ax.plot(ri["theta"], ri["M_h"]/1000, label="Rate-independent spring", lw=0.9)
    ax.plot(rd["theta"], rd["M_h"]/1000,
            label="Rate-dependent spring (hysteretic component)", lw=0.9)
    ax.axhline(my/1000, color="0.5", ls="--", lw=0.7)
    ax.axhline(-my/1000, color="0.5", ls="--", lw=0.7)
    ax.set(xlabel="Base rotation (rad)", ylabel="Rotational spring moment (kN m)",
           title="Hysteretic spring moment-rotation response")
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(out_dir/"05_moment_vs_rotation.png"); plt.close(fig)
    # Decomposition at each time
    fig, ax = plt.subplots(figsize=(9,3.6))
    ax.plot(t, ri["delta"], label="Member flexural deformation delta", lw=1.0)
    ax.plot(t, HEIGHT*ri["theta"], label="Base rotation contribution h theta", lw=1.0)
    ax.plot(t, ri["u"], label="Total top displacement u", lw=1.0)
    ax.set(xlabel="Time (s)", ylabel="Displacement (m)",
           title="Kinematic decomposition: u = delta + h theta")
    ax.legend(ncol=3,fontsize=8); fig.tight_layout(); fig.savefig(out_dir/"06_displacement_decomposition.png"); plt.close(fig)
    # Bilinear backbone
    theta_y = my/k0
    theta_max = max(np.max(np.abs(ri["theta"])), 1.25*theta_y)
    thline = np.linspace(-theta_max, theta_max, 300)
    # Bilinear symmetric backbone (monotonic envelope)
    moment = np.sign(thline)*np.where(np.abs(thline)<=theta_y,
              k0*np.abs(thline), my+POST_YIELD_RATIO*k0*(np.abs(thline)-theta_y))
    fig, ax = plt.subplots(figsize=(6.6,4.5))
    ax.plot(thline, moment/1000, label="Bilinear backbone")
    ax.scatter([theta_y,-theta_y],[my/1000,-my/1000],s=18,label="Yield points")
    ax.set(xlabel="Base rotation (rad)", ylabel="Moment (kN m)",
           title="Chosen rotational spring backbone")
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(out_dir/"07_spring_backbone.png"); plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, default=None,
                        help="Optional two-column file: time[s], acceleration[g].")
    parser.add_argument("--out", type=Path, default=Path("results"),
                        help="Output directory (default: results).")
    parser.add_argument("--dt", type=float, default=0.01,
                        help="Integration step for synthetic record (default 0.01 s).")
    args = parser.parse_args()
    if args.record:
        t, ag = read_two_column_record(args.record)
        dt = float(np.median(np.diff(t)))
        motion_type = f"External record: {args.record.name} (acceleration input assumed in g)"
    else:
        t, ag = synthetic_ground_motion(dt=args.dt)
        dt = args.dt
        motion_type = "Synthetic seeded band-limited earthquake-like motion; not recorded data"

    ref = fixed_base_newmark(ag, dt)
    k0, my, opt_ri = tune_rate_independent(ag, dt, ref)
    ri = isolated_newmark(ag, dt, k0, my, POST_YIELD_RATIO, 0.0)
    # Bonus: add a parallel rotational dashpot while keeping the calibrated
    # rate-independent spring K0, My and alpha unchanged (apples-to-apples).
    ctheta = RATE_LOSS_FACTOR*k0/OMEGA_FIXED
    rd = isolated_newmark(ag, dt, k0, my, POST_YIELD_RATIO, ctheta)

    # Additional bonus: re-tune the rate-dependent branch to satisfy the same
    # two performance targets. The same-parameter RD case above isolates the
    # dashpot effect; this optimized case demonstrates an RD design can also
    # meet both constraints.
    k0_rd, my_rd, ctheta_rd, opt_rd = tune_rate_dependent(ag, dt, ref)
    rd_tuned = isolated_newmark(ag, dt, k0_rd, my_rd, POST_YIELD_RATIO, ctheta_rd)

    ref_u = float(np.max(np.abs(ref["u"])))
    ref_m = float(np.max(np.abs(ref["M"])))
    ri_metrics = response_metrics(t,ri,ref,dt,0.0,my)
    rd_metrics = response_metrics(t,rd,ref,dt,ctheta,my)
    rd_tuned_metrics = response_metrics(t,rd_tuned,ref,dt,ctheta_rd,my_rd)
    fixed_metrics = {"peak_top_displacement_m":ref_u,
                     "peak_base_moment_kNm":ref_m/1000.0,
                     "peak_ground_acceleration_g":float(np.max(np.abs(ag))/G)}
    hardening = (POST_YIELD_RATIO/(1-POST_YIELD_RATIO))*k0
    k_lateral_iso = 1.0/(1.0/K_STRUCT + HEIGHT**2/k0)
    t_iso_initial = 2*np.pi*np.sqrt(MASS/k_lateral_iso)
    results = {
        "motion": motion_type,
        "assumptions": {"mass_kg":MASS,"height_m":HEIGHT,"fixed_base_period_s":T_FIXED,
            "fixed_base_damping_ratio":ZETA_FIXED,"integration_method":"Newmark average acceleration (beta=1/4, gamma=1/2)",
            "structural_stiffness_N_per_m":K_STRUCT,"structural_damping_Ns_per_m":C_STRUCT,
            "equivalent_cantilever_EI_Nm2":EI_EQ,"post_yield_ratio":POST_YIELD_RATIO,
            "model_note":"massless member/base rotation; all 4,000 kg is lumped at the top; one translational inertia plus one massless internal rotational coordinate."},
        "fixed_base":fixed_metrics,
        "rate_independent_parameters": {"Ktheta_Nm_per_rad":k0,"My_Nm":my,
            "theta_y_rad":my/k0,"theta_y_deg":float(np.rad2deg(my/k0)),
            "post_yield_tangent_Nm_per_rad":POST_YIELD_RATIO*k0,
            "kinematic_hardening_modulus_Nm_per_rad":hardening,
            "linearized_initial_period_with_base_spring_s":t_iso_initial},
        "rate_independent_response":ri_metrics,
        "rate_dependent_parameters_same_spring": {"Ktheta_Nm_per_rad":k0,"My_Nm":my,
            "post_yield_ratio":POST_YIELD_RATIO,"Ctheta_Nms_per_rad":ctheta,
            "loss_factor_at_fixed_base_frequency":RATE_LOSS_FACTOR},
        "rate_dependent_response_same_spring":rd_metrics,
        "rate_dependent_retuned_parameters": {"Ktheta_Nm_per_rad":k0_rd,"My_Nm":my_rd,
            "post_yield_ratio":POST_YIELD_RATIO,"Ctheta_Nms_per_rad":ctheta_rd,
            "loss_factor_at_fixed_base_frequency":RATE_LOSS_FACTOR},
        "rate_dependent_retuned_response":rd_tuned_metrics,
        "optimization_rate_dependent_retuned": {"method":"bounded scipy least_squares in log(Ktheta factor, My/reference peak moment)",
            "targets":{"peak_top_displacement_ratio":1.0,"base_moment_reduction":TARGET_REDUCTION},
            "residuals":opt_rd.fun.tolist(),"success":bool(opt_rd.success),
            "targets_met":bool(np.max(np.abs(opt_rd.fun)) <= TUNING_RESIDUAL_TOL),
            "message":str(opt_rd.message)},
        "optimization": {"method":"bounded scipy least_squares in log(Ktheta factor, My/reference peak moment)",
            "targets":{"peak_top_displacement_ratio":1.0,"base_moment_reduction":TARGET_REDUCTION},
            "residuals":opt_ri.fun.tolist(),"success":bool(opt_ri.success),
            "targets_met":bool(np.max(np.abs(opt_ri.fun)) <= TUNING_RESIDUAL_TOL),
            "message":str(opt_ri.message)},
        "numerical": {"dt_s":dt,"samples":len(t),
            "max_equilibrium_force_residual_N":ri["max_force_residual_N"],
            "max_equilibrium_moment_residual_Nm":ri["max_moment_residual_Nm"],
            "max_newton_iterations":int(max(
                np.max(ri["iterations"]),np.max(rd["iterations"]),
                np.max(rd_tuned["iterations"])))},
    }

    # Time-step convergence check: linearly interpolate the same input record
    # onto a half-sized time step and re-run the calibrated models.
    if len(t)>10:
        dt_fine=dt/2.0
        t_fine=np.arange(t[0],t[-1]+0.5*dt_fine,dt_fine)
        ag_fine=np.interp(t_fine,t,ag)
        ref_f=fixed_base_newmark(ag_fine,dt_fine)
        ri_f=isolated_newmark(ag_fine,dt_fine,k0,my,POST_YIELD_RATIO,0.0)
        rd_f=isolated_newmark(ag_fine,dt_fine,k0,my,POST_YIELD_RATIO,ctheta)
        rd_tuned_f=isolated_newmark(ag_fine,dt_fine,k0_rd,my_rd,
                                    POST_YIELD_RATIO,ctheta_rd)
        results["time_step_check_half_vs_full"] = {
            "fine_dt_s":dt_fine,"coarse_dt_s":dt,
            "RI_peak_displacement_change_percent":100*(np.max(np.abs(ri_f["u"]))/np.max(np.abs(ri["u"]))-1),
            "RI_peak_moment_change_percent":100*(np.max(np.abs(ri_f["M_device"]))/np.max(np.abs(ri["M_device"]))-1),
            "RD_peak_displacement_change_percent":100*(np.max(np.abs(rd_f["u"]))/np.max(np.abs(rd["u"]))-1),
            "RD_peak_moment_change_percent":100*(np.max(np.abs(rd_f["M_device"]))/np.max(np.abs(rd["M_device"]))-1),
            "RD_retuned_peak_displacement_change_percent":100*(np.max(np.abs(rd_tuned_f["u"]))/np.max(np.abs(rd_tuned["u"]))-1),
            "RD_retuned_peak_moment_change_percent":100*(np.max(np.abs(rd_tuned_f["M_device"]))/np.max(np.abs(rd_tuned["M_device"]))-1),
        }

    args.out.mkdir(parents=True, exist_ok=True)
    save_figures(args.out,t,ag,ref,ri,rd,k0,my,ctheta)
    fig, ax = plt.subplots(figsize=(6.6,5.0))
    ax.plot(ref["u"],ref["M"]/1000,label="Fixed base",lw=1.0)
    ax.plot(ri["u"],ri["M_device"]/1000,label="Rate-independent",lw=0.9)
    ax.plot(rd_tuned["u"],rd_tuned["M_device"]/1000,
            label="Rate-dependent, retuned",lw=0.9)
    ax.set(xlabel="Top displacement relative to ground (m)",
           ylabel="Base moment (kN m)",
           title="Moment-displacement response after retuning")
    ax.legend(fontsize=8); fig.tight_layout()
    fig.savefig(args.out/"08_moment_vs_top_displacement_retuned.png"); plt.close(fig)
    (args.out/"results.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    np.savetxt(args.out/"response_histories.csv",
        np.column_stack([
            t,ag/G,ref["u"],ref["M"]/1000,ri["u"],ri["theta"],
            ri["M_h"]/1000,ri["M_device"]/1000,rd["u"],rd["theta"],
            rd["M_h"]/1000,rd["M_device"]/1000,
        ]),
        delimiter=",",
        header=(
            "time_s,ag_g,fixed_top_u_m,fixed_M_kNm,RI_top_u_m,RI_theta_rad,"
            "RI_M_h_kNm,RI_M_device_kNm,RD_top_u_m,RD_theta_rad,"
            "RD_M_h_kNm,RD_M_device_kNm"
        ),
        comments="")
    ground_motion_name = "ground_motion.csv" if args.record else "synthetic_ground_motion.csv"
    np.savetxt(args.out/ground_motion_name,np.column_stack([t,ag/G]),
        delimiter=",",header="time_s,acceleration_g",comments="")
    np.savetxt(args.out/"rate_dependent_retuned_histories.csv",
        np.column_stack([
            t,ag/G,rd_tuned["u"],rd_tuned["theta"],
            rd_tuned["M_h"]/1000,rd_tuned["M_device"]/1000,
        ]),
        delimiter=",",
        header=(
            "time_s,ag_g,RD_tuned_top_u_m,RD_tuned_theta_rad,"
            "RD_tuned_M_h_kNm,RD_tuned_M_device_kNm"
        ),
        comments="")
    print(json.dumps(results,indent=2))

if __name__ == "__main__":
    main()
