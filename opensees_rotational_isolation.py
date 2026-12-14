#!/usr/bin/env python3
"""OpenSeesPy implementation and cross-solver check for the isolation model."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import openseespy.opensees as ops
from scipy.optimize import least_squares

import rotational_isolation as reference_model


GROUND_NODE = 1
BASE_NODE = 2
ARM_NODE = 3
TOP_NODE = 4
BASE_SPRING_ELEMENT = 201
BASE_DASHPOT_ELEMENT = 202
MEMBER_SPRING_ELEMENT = 301
MEMBER_DASHPOT_ELEMENT = 302
GROUND_SERIES = 1
GROUND_PATTERN = 1


def _validate_input(ag: np.ndarray, dt: float, ktheta: float | None,
                    my: float | None, alpha: float, ctheta: float) -> None:
    if ag.ndim != 1 or len(ag) < 2 or not np.all(np.isfinite(ag)):
        raise ValueError("Ground acceleration must be a finite 1D array with at least two samples.")
    if not np.isfinite(dt) or dt <= 0.0:
        raise ValueError("Time step must be positive and finite.")
    if not np.isfinite(alpha) or not 0.0 <= alpha < 1.0:
        raise ValueError("Post-yield ratio alpha must lie in [0, 1).")
    if not np.isfinite(ctheta) or ctheta < 0.0:
        raise ValueError("Rotational damping must be non-negative and finite.")
    if ktheta is not None and (not np.isfinite(ktheta) or ktheta <= 0.0):
        raise ValueError("Rotational stiffness must be positive and finite.")
    if my is not None and (not np.isfinite(my) or my <= 0.0):
        raise ValueError("Yield moment must be positive and finite.")
    if (ktheta is None) != (my is None):
        raise ValueError("Rotational stiffness and yield moment must be provided together.")


def run_opensees(ag: np.ndarray, dt: float, ktheta: float | None = None,
                 my: float | None = None,
                 alpha: float = reference_model.POST_YIELD_RATIO,
                 ctheta: float = 0.0, fixed_base: bool = False) -> dict:
    """Run one OpenSees transient analysis; responses use the reference sign convention.

    The rigid link maps the OpenSees base rotation to the member deformation
    ``delta = u - h*theta``. OpenSeesPy owns process-global model state, so
    callers must not run this function concurrently in one process.
    """
    acceleration = np.asarray(ag, dtype=float)
    _validate_input(acceleration, dt, ktheta, my, alpha, ctheta)
    if not fixed_base and ktheta is None:
        raise ValueError("An isolated analysis requires rotational spring properties.")

    n = len(acceleration)
    response = {
        "u": np.zeros(n),
        "v": np.zeros(n),
        "a": np.zeros(n),
        "theta": np.zeros(n),
        "theta_dot": np.zeros(n),
        "p": np.zeros(n),
        "delta": np.zeros(n),
        "delta_dot": np.zeros(n),
        "Fs_spring": np.zeros(n),
        "Fs_dashpot": np.zeros(n),
        "Fs": np.zeros(n),
        "M_h": np.zeros(n),
        "M_device": np.zeros(n),
        "iterations": np.zeros(n, dtype=int),
    }
    response["a"][0] = -acceleration[0]
    max_force_residual = 0.0
    max_moment_residual = 0.0

    ops.wipe()
    try:
        ops.model("basic", "-ndm", 2, "-ndf", 3)
        height = reference_model.HEIGHT
        ops.node(GROUND_NODE, 0.0, 0.0)
        ops.node(BASE_NODE, 0.0, 0.0)
        ops.node(ARM_NODE, 0.0, height)
        ops.node(TOP_NODE, 0.0, height)

        ops.fix(GROUND_NODE, 1, 1, 1)
        if fixed_base:
            ops.fix(BASE_NODE, 1, 1, 1)
        else:
            ops.fix(BASE_NODE, 1, 1, 0)
        ops.rigidLink("beam", BASE_NODE, ARM_NODE)
        ops.fix(TOP_NODE, 0, 1, 1)
        ops.mass(TOP_NODE, reference_model.MASS, 0.0, 0.0)

        ops.uniaxialMaterial("Elastic", 1, reference_model.K_STRUCT)
        ops.uniaxialMaterial("Viscous", 2, reference_model.C_STRUCT, 1.0)
        ops.element(
            "zeroLength", MEMBER_SPRING_ELEMENT, ARM_NODE, TOP_NODE,
            "-mat", 1, "-dir", 1,
        )
        ops.element(
            "zeroLength", MEMBER_DASHPOT_ELEMENT, ARM_NODE, TOP_NODE,
            "-mat", 2, "-dir", 1,
        )

        if not fixed_base:
            ops.uniaxialMaterial("Steel01", 3, my, ktheta, alpha)
            ops.element(
                "zeroLength", BASE_SPRING_ELEMENT, GROUND_NODE, BASE_NODE,
                "-mat", 3, "-dir", 3,
            )
            if ctheta > 0.0:
                ops.uniaxialMaterial("Viscous", 4, ctheta, 1.0)
                ops.element(
                    "zeroLength", BASE_DASHPOT_ELEMENT, GROUND_NODE, BASE_NODE,
                    "-mat", 4, "-dir", 3,
                )

        ops.timeSeries(
            "Path", GROUND_SERIES, "-dt", float(dt), "-values",
            *acceleration.tolist(),
        )
        ops.pattern(
            "UniformExcitation", GROUND_PATTERN, 1, "-accel", GROUND_SERIES,
        )
        # Lagrange multipliers enforce the beam rigid-link constraints exactly.
        ops.constraints("Lagrange")
        ops.numberer("RCM")
        ops.system("FullGeneral")
        ops.test("NormDispIncr", 1e-10, 40, 0)
        ops.algorithm("Newton")
        ops.integrator("Newmark", 0.5, 0.25)
        ops.analysis("Transient")

        for i in range(1, n):
            status = ops.analyze(1, float(dt))
            if status != 0:
                raise RuntimeError(
                    f"OpenSees transient analysis failed at sample {i} "
                    f"(t={i * dt:.6f} s), status {status}."
                )
            response["u"][i] = ops.nodeDisp(TOP_NODE, 1)
            response["v"][i] = ops.nodeVel(TOP_NODE, 1)
            response["a"][i] = ops.nodeAccel(TOP_NODE, 1)
            if not fixed_base:
                response["theta"][i] = -ops.nodeDisp(BASE_NODE, 3)
                response["theta_dot"][i] = -ops.nodeVel(BASE_NODE, 3)
            response["delta"][i] = (
                response["u"][i] - height * response["theta"][i]
            )
            response["delta_dot"][i] = (
                response["v"][i] - height * response["theta_dot"][i]
            )
            elastic_force = ops.eleResponse(
                MEMBER_SPRING_ELEMENT, "material", 1, "stress",
            )
            viscous_force = ops.eleResponse(
                MEMBER_DASHPOT_ELEMENT, "material", 1, "stress",
            )
            if not elastic_force or not viscous_force:
                raise RuntimeError(
                    "OpenSees did not return member spring/dashpot stresses."
                )
            response["Fs_spring"][i] = float(elastic_force[0])
            response["Fs_dashpot"][i] = float(viscous_force[0])
            response["Fs"][i] = (
                response["Fs_spring"][i] + response["Fs_dashpot"][i]
            )
            if fixed_base:
                response["M_device"][i] = height * response["Fs"][i]
            else:
                stress = ops.eleResponse(
                    BASE_SPRING_ELEMENT, "material", 1, "stress",
                )
                if not stress:
                    raise RuntimeError(
                        "OpenSees did not return the base spring material stress."
                    )
                response["M_h"][i] = -float(stress[0])
                response["p"][i] = (
                    response["theta"][i] - response["M_h"][i] / ktheta
                )
                response["M_device"][i] = (
                    response["M_h"][i]
                    + ctheta * response["theta_dot"][i]
                )
            response["iterations"][i] = int(ops.testIter())

            force_residual = (
                reference_model.MASS
                * (response["a"][i] + acceleration[i])
                + response["Fs"][i]
            )
            moment_residual = (
                response["M_device"][i] - height * response["Fs"][i]
            )
            max_force_residual = max(max_force_residual, abs(force_residual))
            max_moment_residual = max(max_moment_residual, abs(moment_residual))
    finally:
        ops.wipe()

    response["max_force_residual_N"] = float(max_force_residual)
    response["max_moment_residual_Nm"] = float(max_moment_residual)
    if fixed_base:
        response["M"] = response["M_device"]
    return response


def _fit_opensees(ag: np.ndarray, dt: float, fixed: dict,
                  ctheta_for_stiffness) -> tuple[float, float, object]:
    reference_u = float(np.max(np.abs(fixed["u"])))
    reference_m = float(np.max(np.abs(fixed["M"])))

    def objective(log_parameters):
        stiffness_factor, yield_ratio = np.exp(log_parameters)
        ktheta = (
            stiffness_factor * reference_model.HEIGHT**2
            * reference_model.K_STRUCT
        )
        my = yield_ratio * reference_m
        ctheta = ctheta_for_stiffness(ktheta)
        try:
            result = run_opensees(
                ag, dt, ktheta, my, ctheta=ctheta,
            )
        except RuntimeError:
            return np.array([10.0, 10.0])
        displacement_ratio = np.max(np.abs(result["u"])) / reference_u
        reduction = 1.0 - (
            np.max(np.abs(result["M_device"])) / reference_m
        )
        return np.array([
            displacement_ratio - 1.0,
            reduction - reference_model.TARGET_REDUCTION,
        ])

    solution = None
    for start in reference_model.TUNING_STARTS:
        candidate = least_squares(
            objective,
            np.log(start),
            bounds=(
                np.log([0.1, 0.01]),
                np.log([30.0, 5.0]),
            ),
            xtol=1e-9,
            ftol=1e-9,
            gtol=1e-9,
            max_nfev=80,
        )
        if solution is None or np.max(np.abs(candidate.fun)) < np.max(
            np.abs(solution.fun)
        ):
            solution = candidate
        if np.max(np.abs(candidate.fun)) <= reference_model.TUNING_RESIDUAL_TOL:
            solution = candidate
            break
    if solution is None or np.max(np.abs(solution.fun)) > (
        reference_model.TUNING_RESIDUAL_TOL
    ):
        residuals = None if solution is None else solution.fun.tolist()
        message = "no optimizer result" if solution is None else solution.message
        raise RuntimeError(
            "OpenSees calibration missed its performance targets; "
            f"residuals={residuals}, termination={message}"
        )
    stiffness_factor, yield_ratio = np.exp(solution.x)
    ktheta = (
        stiffness_factor * reference_model.HEIGHT**2
        * reference_model.K_STRUCT
    )
    my = yield_ratio * reference_m
    return ktheta, my, solution


def tune_rate_independent(ag: np.ndarray, dt: float, fixed: dict):
    return _fit_opensees(ag, dt, fixed, lambda _: 0.0)


def tune_rate_dependent(ag: np.ndarray, dt: float, fixed: dict,
                        loss_factor: float = reference_model.RATE_LOSS_FACTOR):
    def dashpot(stiffness):
        return loss_factor * stiffness / reference_model.OMEGA_FIXED

    ktheta, my, solution = _fit_opensees(ag, dt, fixed, dashpot)
    return ktheta, my, dashpot(ktheta), solution


def _peak_difference_percent(first: np.ndarray | float,
                             second: np.ndarray | float) -> float:
    first_peak = float(np.max(np.abs(first)))
    second_peak = float(np.max(np.abs(second)))
    return 100.0 * (first_peak / second_peak - 1.0)


def _parameter_sensitivity(ag: np.ndarray, dt: float, fixed: dict,
                           ktheta: float, my: float,
                           alpha: float = reference_model.POST_YIELD_RATIO,
                           perturbation: float = 0.2) -> list[dict]:
    if not 0.0 < perturbation < 1.0:
        raise ValueError("Sensitivity perturbation must be between 0 and 1.")

    fixed_displacement = float(np.max(np.abs(fixed["u"])))
    fixed_moment = float(np.max(np.abs(fixed["M"])))
    cases = [("baseline", "none", 1.0, ktheta, my, alpha)]
    for parameter, parameter_index in (
        ("Ktheta", 0), ("My", 1), ("alpha", 2),
    ):
        for factor in (1.0 - perturbation, 1.0 + perturbation):
            values = [ktheta, my, alpha]
            values[parameter_index] *= factor
            suffix = f"{100.0 * (factor - 1.0):+g}%"
            cases.append((
                f"{parameter}_{suffix}", parameter, factor, *values,
            ))

    rows = []
    for name, varied_parameter, factor, case_ktheta, case_my, case_alpha in cases:
        response = run_opensees(
            ag, dt, case_ktheta, case_my, alpha=case_alpha,
        )
        peak_displacement = float(np.max(np.abs(response["u"])))
        peak_moment = float(np.max(np.abs(response["M_device"])))
        reduction = 100.0 * (1.0 - peak_moment / fixed_moment)
        rows.append({
            "case": name,
            "varied_parameter": varied_parameter,
            "factor": factor,
            "Ktheta_Nm_per_rad": case_ktheta,
            "My_Nm": case_my,
            "post_yield_ratio": case_alpha,
            "peak_top_displacement_m": peak_displacement,
            "top_displacement_difference_percent":
                100.0 * (peak_displacement / fixed_displacement - 1.0),
            "peak_base_moment_kNm": peak_moment / 1000.0,
            "base_moment_reduction_percent": reduction,
            "within_35_60_percent_moment_reduction":
                35.0 <= reduction <= 60.0,
            "max_force_residual_N": response["max_force_residual_N"],
            "max_moment_residual_Nm": response["max_moment_residual_Nm"],
            "max_newton_iterations": int(np.max(response["iterations"])),
        })
    return rows


def _max_history_difference(first: np.ndarray, second: np.ndarray) -> float:
    return float(np.max(np.abs(first - second)))


def _save_comparison(out_dir: Path, time: np.ndarray, fixed: dict,
                     ri: dict, rd: dict, rd_retuned: dict,
                     python_fixed: dict, python_ri: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    axes[0].plot(time, fixed["u"], label="Fixed, OpenSeesPy", lw=1.0)
    axes[0].plot(time, ri["u"], label="Isolated, OpenSeesPy", lw=1.0)
    axes[0].plot(time, python_ri["u"], "--", label="Isolated, Newmark reference", lw=0.9)
    axes[0].set(xlabel="Time (s)", ylabel="Top displacement (m)",
                title="Displacement response")
    axes[0].legend(fontsize=7)

    axes[1].plot(fixed["u"], fixed["M"] / 1000.0,
                 label="Fixed base", lw=0.9)
    axes[1].plot(ri["u"], ri["M_device"] / 1000.0,
                 label="Rate-independent", lw=0.9)
    axes[1].plot(rd["u"], rd["M_device"] / 1000.0,
                 label="Rate-dependent", lw=0.9)
    axes[1].plot(rd_retuned["u"], rd_retuned["M_device"] / 1000.0,
                 label="Rate-dependent, retuned", lw=0.9)
    axes[1].set(xlabel="Top displacement (m)", ylabel="Transmitted base moment (kN m)",
                title="Moment-displacement histories")
    axes[1].legend(fontsize=7)

    axes[2].plot(ri["theta"], ri["M_h"] / 1000.0,
                 label="Rate-independent spring", lw=0.9)
    axes[2].plot(rd["theta"], rd["M_h"] / 1000.0,
                 label="Rate-dependent spring component", lw=0.9)
    axes[2].set(xlabel="Base rotation (rad)", ylabel="Hysteretic spring moment (kN m)",
                title="Spring constitutive response")
    axes[2].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out_dir / "opensees_comparison.png", dpi=220)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, required=True,
                        help="Two-column time[s], acceleration[g] record.")
    parser.add_argument("--out", type=Path, default=Path("results_opensees"))
    args = parser.parse_args()

    time, acceleration = reference_model.read_two_column_record(args.record)
    dt = float(np.median(np.diff(time)))
    fixed = run_opensees(acceleration, dt, fixed_base=True)
    python_fixed = reference_model.fixed_base_newmark(acceleration, dt)
    ktheta, my, fit_ri = tune_rate_independent(acceleration, dt, fixed)
    ri = run_opensees(acceleration, dt, ktheta, my)
    ctheta = reference_model.RATE_LOSS_FACTOR * ktheta / reference_model.OMEGA_FIXED
    rd = run_opensees(acceleration, dt, ktheta, my, ctheta=ctheta)
    ktheta_rd, my_rd, ctheta_rd, fit_rd = tune_rate_dependent(
        acceleration, dt, fixed,
    )
    rd_retuned = run_opensees(
        acceleration, dt, ktheta_rd, my_rd, ctheta=ctheta_rd,
    )

    python_ri = reference_model.isolated_newmark(
        acceleration, dt, ktheta, my,
    )
    python_rd = reference_model.isolated_newmark(
        acceleration, dt, ktheta, my, ctheta=ctheta,
    )
    python_rd_retuned = reference_model.isolated_newmark(
        acceleration, dt, ktheta_rd, my_rd, ctheta=ctheta_rd,
    )
    fixed_moment = np.max(np.abs(fixed["M"]))
    fixed_displacement = np.max(np.abs(fixed["u"]))
    metrics = {
        "fixed_base": {
            "peak_top_displacement_m": float(fixed_displacement),
            "peak_base_moment_kNm": float(fixed_moment / 1000.0),
            "peak_ground_acceleration_g": float(
                np.max(np.abs(acceleration)) / reference_model.G
            ),
        },
        "rate_independent": reference_model.response_metrics(
            time, ri, fixed, dt, 0.0, my,
        ),
        "rate_dependent_same_spring": reference_model.response_metrics(
            time, rd, fixed, dt, ctheta, my,
        ),
        "rate_dependent_retuned": reference_model.response_metrics(
            time, rd_retuned, fixed, dt, ctheta_rd, my_rd,
        ),
    }
    cross_solver = {
        "fixed_base_peak_displacement_difference_percent":
            _peak_difference_percent(fixed["u"], python_fixed["u"]),
        "fixed_base_peak_moment_difference_percent":
            _peak_difference_percent(fixed["M"], python_fixed["M"]),
        "rate_independent_peak_displacement_difference_percent":
            _peak_difference_percent(ri["u"], python_ri["u"]),
        "rate_independent_peak_device_moment_difference_percent":
            _peak_difference_percent(
                ri["M_device"], python_ri["M_device"],
            ),
        "rate_independent_peak_hysteretic_moment_difference_percent":
            _peak_difference_percent(ri["M_h"], python_ri["M_h"]),
        "rate_independent_max_abs_displacement_history_difference_m":
            _max_history_difference(ri["u"], python_ri["u"]),
        "rate_independent_max_abs_device_moment_history_difference_kNm":
            _max_history_difference(
                ri["M_device"], python_ri["M_device"],
            ) / 1000.0,
        "rate_independent_max_abs_hysteretic_moment_history_difference_kNm":
            _max_history_difference(
                ri["M_h"], python_ri["M_h"],
            ) / 1000.0,
        "rate_dependent_same_spring_peak_displacement_difference_percent":
            _peak_difference_percent(rd["u"], python_rd["u"]),
        "rate_dependent_same_spring_peak_device_moment_difference_percent":
            _peak_difference_percent(
                rd["M_device"], python_rd["M_device"],
            ),
        "rate_dependent_same_spring_peak_hysteretic_moment_difference_percent":
            _peak_difference_percent(rd["M_h"], python_rd["M_h"]),
        "rate_dependent_same_spring_max_abs_displacement_history_difference_m":
            _max_history_difference(rd["u"], python_rd["u"]),
        "rate_dependent_same_spring_max_abs_device_moment_history_difference_kNm":
            _max_history_difference(
                rd["M_device"], python_rd["M_device"],
            ) / 1000.0,
        "rate_dependent_retuned_peak_displacement_difference_percent":
            _peak_difference_percent(rd_retuned["u"], python_rd_retuned["u"]),
        "rate_dependent_retuned_peak_device_moment_difference_percent":
            _peak_difference_percent(
                rd_retuned["M_device"], python_rd_retuned["M_device"],
            ),
        "rate_dependent_retuned_peak_hysteretic_moment_difference_percent":
            _peak_difference_percent(
                rd_retuned["M_h"], python_rd_retuned["M_h"],
            ),
        "rate_dependent_retuned_max_abs_displacement_history_difference_m":
            _max_history_difference(
                rd_retuned["u"], python_rd_retuned["u"],
            ),
        "rate_dependent_retuned_max_abs_device_moment_history_difference_kNm":
            _max_history_difference(
                rd_retuned["M_device"], python_rd_retuned["M_device"],
            ) / 1000.0,
    }
    sensitivity_rows = _parameter_sensitivity(
        acceleration, dt, fixed, ktheta, my,
    )
    result = {
        "engine": f"OpenSeesPy {ops.version()}",
        "record": args.record.name,
        "assumptions": {
            "mass_kg": reference_model.MASS,
            "height_m": reference_model.HEIGHT,
            "fixed_base_period_s": reference_model.T_FIXED,
            "fixed_base_damping_ratio": reference_model.ZETA_FIXED,
            "member_representation": "massless rigid arm with parallel elastic spring and viscous dashpot",
            "base_spring": "Steel01 bilinear kinematic-hardening uniaxial material",
            "integration": "Newmark average acceleration",
            "base_rotation": "massless and quasi-static",
        },
        "fixed_base": metrics["fixed_base"],
        "rate_independent_parameters": {
            "Ktheta_Nm_per_rad": ktheta,
            "My_Nm": my,
            "post_yield_ratio": reference_model.POST_YIELD_RATIO,
        },
        "rate_independent_response": metrics["rate_independent"],
        "rate_dependent_parameters_same_spring": {
            "Ktheta_Nm_per_rad": ktheta,
            "My_Nm": my,
            "Ctheta_Nms_per_rad": ctheta,
            "loss_factor": reference_model.RATE_LOSS_FACTOR,
        },
        "rate_dependent_response_same_spring":
            metrics["rate_dependent_same_spring"],
        "rate_dependent_retuned_parameters": {
            "Ktheta_Nm_per_rad": ktheta_rd,
            "My_Nm": my_rd,
            "Ctheta_Nms_per_rad": ctheta_rd,
            "loss_factor": reference_model.RATE_LOSS_FACTOR,
        },
        "rate_dependent_retuned_response": metrics["rate_dependent_retuned"],
        "calibration": {
            "optimizer": "scipy.optimize.least_squares calling OpenSeesPy for each response evaluation",
            "rate_independent_residuals": fit_ri.fun.tolist(),
            "rate_independent_success": bool(fit_ri.success),
            "rate_dependent_retuned_residuals": fit_rd.fun.tolist(),
            "rate_dependent_retuned_success": bool(fit_rd.success),
            "targets_met": bool(
                np.max(np.abs(fit_ri.fun)) <= reference_model.TUNING_RESIDUAL_TOL
                and np.max(np.abs(fit_rd.fun)) <= reference_model.TUNING_RESIDUAL_TOL
            ),
        },
        "equilibrium": {
            "rate_independent_max_force_residual_N": ri["max_force_residual_N"],
            "rate_independent_max_moment_residual_Nm": ri["max_moment_residual_Nm"],
            "rate_dependent_same_spring_max_force_residual_N": rd["max_force_residual_N"],
            "rate_dependent_same_spring_max_moment_residual_Nm": rd["max_moment_residual_Nm"],
            "rate_dependent_retuned_max_force_residual_N": rd_retuned["max_force_residual_N"],
            "rate_dependent_retuned_max_moment_residual_Nm": rd_retuned["max_moment_residual_Nm"],
            "maximum_newton_iterations": int(max(
                np.max(ri["iterations"]),
                np.max(rd["iterations"]),
                np.max(rd_retuned["iterations"]),
            )),
        },
        "cross_solver_against_python_newmark": cross_solver,
        "parameter_sensitivity": {
            "method": "one-factor-at-a-time; parameters are not retuned",
            "relative_perturbation_fraction": 0.2,
            "baseline_parameters": {
                "Ktheta_Nm_per_rad": ktheta,
                "My_Nm": my,
                "post_yield_ratio": reference_model.POST_YIELD_RATIO,
            },
            "moment_reduction_range_percent": [35.0, 60.0],
            "cases": sensitivity_rows,
        },
        "time_step_s": dt,
        "samples": len(time),
    }

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8",
    )
    with (args.out / "parameter_sensitivity.csv").open(
        "w", newline="", encoding="utf-8",
    ) as sensitivity_file:
        writer = csv.DictWriter(
            sensitivity_file, fieldnames=sensitivity_rows[0].keys(),
        )
        writer.writeheader()
        writer.writerows(sensitivity_rows)
    histories = [time, acceleration / reference_model.G]
    headers = ["time_s", "ag_g"]
    for label, response in (
        ("fixed_opensees", fixed),
        ("rate_independent_opensees", ri),
        ("rate_dependent_same_opensees", rd),
        ("rate_dependent_retuned_opensees", rd_retuned),
    ):
        histories.extend([
            response["u"],
            response["theta"],
            response["M_h"] / 1000.0,
            response["M_device"] / 1000.0,
        ])
        headers.extend([
            f"{label}_top_u_m", f"{label}_theta_rad",
            f"{label}_M_h_kNm", f"{label}_M_device_kNm",
        ])
    np.savetxt(
        args.out / "response_histories.csv",
        np.column_stack(histories),
        delimiter=",",
        header=",".join(headers),
        comments="",
    )
    _save_comparison(
        args.out, time, fixed, ri, rd, rd_retuned,
        python_fixed, python_ri,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
