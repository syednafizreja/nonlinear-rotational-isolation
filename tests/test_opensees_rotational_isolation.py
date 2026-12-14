import unittest

import numpy as np

import opensees_rotational_isolation as opensees_model
import rotational_isolation as reference_model


class OpenSeesParityTests(unittest.TestCase):
    def test_fixed_and_isolated_branches_match_newmark_reference(self):
        dt = 0.01
        time = np.arange(0.0, 4.0 + 0.5 * dt, dt)
        acceleration = (
            2.5 * np.sin(2.0 * np.pi * 0.8 * time) * np.exp(-time / 2.0)
        )
        fixed = opensees_model.run_opensees(
            acceleration, dt, fixed_base=True,
        )
        fixed_reference = reference_model.fixed_base_newmark(
            acceleration, dt,
        )
        np.testing.assert_allclose(
            fixed["u"], fixed_reference["u"], rtol=1e-10, atol=1e-11,
        )
        np.testing.assert_allclose(
            fixed["M"], fixed_reference["M"], rtol=1e-9, atol=1e-8,
        )

        ktheta = 1.4 * reference_model.HEIGHT**2 * reference_model.K_STRUCT
        my = 0.5 * np.max(np.abs(fixed["M"]))
        ctheta = (
            reference_model.RATE_LOSS_FACTOR * ktheta
            / reference_model.OMEGA_FIXED
        )
        for damping in (0.0, ctheta):
            with self.subTest(rotational_damping=damping):
                result = opensees_model.run_opensees(
                    acceleration, dt, ktheta, my, ctheta=damping,
                )
                reference = reference_model.isolated_newmark(
                    acceleration, dt, ktheta, my, ctheta=damping,
                )
                for key in ("u", "theta", "delta", "M_h", "M_device"):
                    np.testing.assert_allclose(
                        result[key], reference[key],
                        rtol=1e-9, atol=1e-8,
                    )
                self.assertLess(result["max_force_residual_N"], 1e-6)
                self.assertLess(result["max_moment_residual_Nm"], 1e-6)
                np.testing.assert_allclose(
                    result["M_device"],
                    result["M_h"] + damping * result["theta_dot"],
                    rtol=1e-12, atol=1e-10,
                )
        self.assertGreater(
            np.max(np.abs(result["M_device"] - result["M_h"])), 0.0,
        )


if __name__ == "__main__":
    unittest.main()
