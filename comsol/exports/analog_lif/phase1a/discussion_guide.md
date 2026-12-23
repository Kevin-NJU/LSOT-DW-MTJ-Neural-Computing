# Phase 1A Discussion Guide

## Setup & Evaluation Criteria

Two local x-SOT windows are centered at `380 nm` and `420 nm`. The MTJ readout window is fixed at `385-415 nm` (center `400 nm`, length `30 nm`). Current density is scaled by `J0 = 2e12 A/m^2`, with ratio `r = J1/J2`. Every point starts from the right-side DW initial state with `J2` applied first, then `J1` turned on after pre-relaxation.

- `L_sot = 30 nm`: swept `J2/J0 = 0.40, 0.20, 0.10, 0.05` (12, 18, 12, and 5 points).
- `L_sot = 40 nm`: swept `J2/J0 = 0.20` (14 points); `45 nm` and `50 nm` checked at `r = 1`.
- Total: 63 points (60 converged, 3 reached the time cap).

Strict convergence checks the final `1 ns` window: Class A requires `max |v| < 0.05 m/s`, `span(x) < 0.05 nm`, and velocity sign reversal; Class B requires `max |v| < 0.02 m/s` and `span(x) < 0.02 nm`. Linearity is evaluated via ordinary least squares (OLS) with intercept; `INL %FS` is normalized to the measured peak-to-peak span of the fitted subset.

## Figure Highlights

- **Fig 1 (`fig1_window_and_potential.png`)**: `30 nm` windows leave a `10 nm` gap (`395-405 nm`) producing a central barrier in the DW-convolved potential proxy. `40 nm` windows meet at `400 nm` and merge into a flat-bottomed effective well.
- **Fig 2 (`fig2_multi_j2_equilibrium_and_linearity.png`)**: At `r = 1.05` (`30 nm`), `J2/J0 = 0.40` and `0.20` enter the left well (`389.777` and `389.641 nm`), while `0.05` stays in the right well (`406.695 nm`, spread `17.054 nm`). `0.10` hits the `150 ns` cap at `399.298 nm`.
- **Fig 3 (`fig3_phase_portrait_v_vs_x.png`)**: In `30 nm`, trajectories crossing the center barrier re-accelerate before decaying in the left well. In `40 nm`, `r = 1.00` settles at `400.008 nm` and cross-center motion decelerates smoothly.
- **Fig 4 (`fig4_critical_slowing_down_tsettle.png`)**: Settling time peaks near the transition (`69.5 ns` at `r = 1.05`, `J2/J0 = 0.20` for `30 nm`). Approximate `t_settle ~ 1/J2` scaling holds on shared branches (`0.40 * 35.6 = 14.24 ns` vs `0.20 * 69.5 = 13.90 ns`).
- **Fig 5 (`fig5_transient_linear_window.png`)**: Transient in-window `g_dev(t)` for `30 nm` at `r = 1.50` (`1.1-8.3 ns`) and `2.00` (`0.8-3.7 ns`) yields `R^2 = 0.9897` and `0.9939` (`INL = 10.36%` and `5.92% FS`), serving as Route B pulsed-timing references.
- **Fig 6 (`fig6_geometry_before_vs_after.png`)**: Switching from `30 nm` to `40 nm` eliminates the `18.455 nm` jump between `r = 1.00` and `1.05`. Over `0.75 <= r <= 1.25`, `g_dev` linearity improves dramatically:

| Subset | 30 nm `R^2` | 30 nm INL | 40 nm `R^2` | 40 nm INL |
| --- | ---: | ---: | ---: | ---: |
| All points | 0.3272 | 45.40% FS | 0.6478 | 32.95% FS |
| Inside `385-415 nm` | 0.7680 | 29.52% FS | 0.8952 | 19.76% FS |
| `0 <= r <= 1.25` | 0.6651 | 36.85% FS | 0.8750 | 18.40% FS |
| `0.75 <= r <= 1.25` | 0.8157 | 30.32% FS | 0.9925 | 5.23% FS |

At `r = 1.00`, settling time drops from `33.4 ns` (`30 nm`) to `19.2 ns` (`40 nm`), `18.8 ns` (`45 nm`), and `8.1 ns` (`50 nm`).

## Next-Stage Decisions

1. **Phase 1B**: Run bidirectional staircase hysteresis and left-init symmetry checks on `L_sot = 40 nm`, `J2/J0 = 0.20`.
2. **Phase 2**: Turn off `J1` from steady states to measure leaky pullback, extract `tau_leak(J2)`, and find the minimum effective bias `J2`.
3. **Phase 3**: Calibrate analog weight states and LIF integrate/leak/reset operation.
