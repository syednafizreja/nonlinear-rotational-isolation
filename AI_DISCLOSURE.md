# AI assistance disclosure

AI assistance was used as a programming and engineering-review tool for this
submission. AI helped translate the simplified model assumptions into the
OpenSeesPy topology and numerical workflow; it did not independently validate
the physical model or device design.

AI-generated or AI-assisted work:

- Implemented the Python/Newmark and bilinear-hysteresis routines.
- Implemented the OpenSeesPy 2D topology, including the rigid arm,
  `Steel01` rotational spring, `Viscous` dashpots, and `UniformExcitation`.
- Implemented the bounded least-squares parameter tuning.
- Added the unretuned, one-factor sensitivity analysis for rotational
  stiffness, yield moment, and post-yield ratio.
- Connected the tuning loop to OpenSeesPy and added a cross-solver comparison
  against the Python/Newmark implementation.
- Generated time-history and constitutive-response plots.
- Prepared unit tests for the fixed-base tuning targets, spring unloading,
  and OpenSees/Newmark response parity.
- Reviewed numerical residuals and half-step convergence.
- Checked primary-source data-access terms and documented why the repository
  does not claim multi-record validation or redistribute additional records.
- Drafted portions of the README and this disclosure.
- Rebuilt the interview presentation and candidate study guide from the saved
  verified Python and OpenSeesPy results.

Parts still requiring my review and interpretation:

- The engineering assumptions and scope of a 1-DOF in-plane demonstrator.
- Whether the selected El Centro record and base model are appropriate for
  the interview task.
- The physical meaning of the spring, hysteresis, moment equilibrium,
  tuning variables, and comparison plots.
- Every result reported in a presentation or interview discussion.

The reproducible commands in this repository can be rerun independently. The
saved results and tests are evidence, not a replacement for engineering
judgment or a validated design.
