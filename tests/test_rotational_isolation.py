import unittest
from pathlib import Path

import numpy as np

import rotational_isolation as model


class ElCentroDesignTests(unittest.TestCase):
    def setUp(self):
        project = Path(__file__).resolve().parents[1]
        record_path = project / "ground_motions" / "elcentro_NS.dat"
        if not record_path.is_file():
            self.skipTest(
                "El Centro record is absent. Download it and verify its SHA-256 "
                "using the instructions in README.md."
            )
        self.time, self.acceleration = model.read_two_column_record(
            record_path
        )
        self.dt = float(np.median(np.diff(self.time)))
        self.fixed = model.fixed_base_newmark(self.acceleration, self.dt)

    def assert_response_integrity(self, response, metrics, ctheta):
        self.assertLess(response["max_force_residual_N"], 1e-6)
        self.assertLess(response["max_moment_residual_Nm"], 1e-6)
        self.assertAlmostEqual(
            metrics["peak_top_displacement_m"],
            np.max(np.abs(response["u"])),
        )
        self.assertAlmostEqual(
            metrics["peak_base_moment_kNm"],
            np.max(np.abs(response["M_device"])) / 1000.0,
        )
        self.assertAlmostEqual(
            metrics["peak_hysteretic_spring_moment_kNm"],
            np.max(np.abs(response["M_h"])) / 1000.0,
        )
        np.testing.assert_allclose(
            response["M_device"],
            response["M_h"] + ctheta * response["theta_dot"],
        )

    def test_rate_independent_design_meets_both_targets(self):
        ktheta, my, fit = model.tune_rate_independent(
            self.acceleration, self.dt, self.fixed
        )
        isolated = model.isolated_newmark(
            self.acceleration, self.dt, ktheta, my, model.POST_YIELD_RATIO
        )

        metrics = model.response_metrics(
            self.time, isolated, self.fixed, self.dt, 0.0, my
        )
        self.assertLessEqual(
            abs(metrics["top_displacement_difference_percent"]),
            model.TARGET_DISP_TOL * 100.0,
        )
        self.assertGreaterEqual(metrics["base_moment_reduction_percent"], 35.0)
        self.assertLessEqual(metrics["base_moment_reduction_percent"], 60.0)
        self.assertLessEqual(
            np.max(np.abs(fit.fun)), model.TUNING_RESIDUAL_TOL
        )
        self.assert_response_integrity(isolated, metrics, 0.0)

    def test_same_parameter_rate_dependent_branch_has_equilibrium_and_consistent_metrics(self):
        ktheta, my, _ = model.tune_rate_independent(
            self.acceleration, self.dt, self.fixed
        )
        ctheta = model.RATE_LOSS_FACTOR * ktheta / model.OMEGA_FIXED
        response = model.isolated_newmark(
            self.acceleration,
            self.dt,
            ktheta,
            my,
            model.POST_YIELD_RATIO,
            ctheta,
        )
        metrics = model.response_metrics(
            self.time, response, self.fixed, self.dt, ctheta, my
        )

        self.assert_response_integrity(response, metrics, ctheta)
        self.assertGreater(
            np.max(np.abs(response["M_device"] - response["M_h"])), 0.0
        )

    def test_retuned_rate_dependent_design_meets_both_targets(self):
        ktheta, my, ctheta, fit = model.tune_rate_dependent(
            self.acceleration, self.dt, self.fixed
        )
        isolated = model.isolated_newmark(
            self.acceleration,
            self.dt,
            ktheta,
            my,
            model.POST_YIELD_RATIO,
            ctheta,
        )

        metrics = model.response_metrics(
            self.time, isolated, self.fixed, self.dt, ctheta, my
        )
        self.assertLessEqual(
            abs(metrics["top_displacement_difference_percent"]),
            model.TARGET_DISP_TOL * 100.0,
        )
        self.assertGreaterEqual(metrics["base_moment_reduction_percent"], 35.0)
        self.assertLessEqual(metrics["base_moment_reduction_percent"], 60.0)
        self.assertLessEqual(
            np.max(np.abs(fit.fun)), model.TUNING_RESIDUAL_TOL
        )
        self.assert_response_integrity(isolated, metrics, ctheta)


class ConstitutiveTests(unittest.TestCase):
    def test_fixed_base_properties_and_synthetic_motion_are_deterministic(self):
        self.assertAlmostEqual(model.K_STRUCT, 9869.604401089358)
        self.assertAlmostEqual(model.C_STRUCT, 251.32741228718345)
        time_a, acceleration_a = model.synthetic_ground_motion(
            dt=0.01, duration=20.0, seed=14, pga_g=0.30
        )
        time_b, acceleration_b = model.synthetic_ground_motion(
            dt=0.01, duration=20.0, seed=14, pga_g=0.30
        )
        np.testing.assert_array_equal(time_a, time_b)
        np.testing.assert_array_equal(acceleration_a, acceleration_b)

    def test_bilinear_spring_yields_and_unloads_elastically(self):
        moment, plastic_rotation, tangent = model.bilinear_kinematic(
            0.11, 0.0, 1000.0, 100.0, 0.05
        )
        self.assertAlmostEqual(moment, 100.5)
        self.assertAlmostEqual(plastic_rotation, 0.0095)
        self.assertAlmostEqual(tangent, 50.0)

        moment, plastic_rotation_after_unloading, tangent = (
            model.bilinear_kinematic(
                0.0, plastic_rotation, 1000.0, 100.0, 0.05
            )
        )
        self.assertAlmostEqual(moment, -9.5)
        self.assertAlmostEqual(plastic_rotation_after_unloading, plastic_rotation)
        self.assertAlmostEqual(tangent, 1000.0)


if __name__ == "__main__":
    unittest.main()
