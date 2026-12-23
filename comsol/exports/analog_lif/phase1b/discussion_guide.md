# Phase 1B Discussion Guide

## Experimental Design

Using the merged-well geometry (`L_sot = 40 nm`, window centers `380` and `420 nm`, MTJ readout `385-415 nm`) at `J2/J0 = 0.20` (`J0 = 2e12 A/m^2`), Phase 1B tests hysteresis, initialization independence, and mirror symmetry.

Because the `800 nm` strip, mesh, absorbing damping, MTJ mask, and dual x-SOT windows (`sigma_x = -1`) are symmetric about `x = 400 nm`, spatial reflection combined with a `180 deg` spin rotation about x swaps `J1 <-> J2` and left/right initializations.

All 31 new runs reached `converged_A` on the first attempt with zero retries:
- **Wave 1B-1 (Bidirectional staircase, 21 steps)**: Upsweep `r = 0 -> 1.50` then downsweep back to `0` using `0.1 ns` smooth ramps (`flc2hs`) from saved single-frame checkpoints.
- **Wave 1B-2 (Independent left-init, 8 points)**: Started at `x0 = 380 nm` with `J1` pre-relaxation for `r = 0.50-1.50`.
- **Wave 1B-3 (Mirror symmetry checks, 2 points)**: Cross-checked paired `(J1, J2)` points from opposite sides.

## Key Results

### Core-Band Linearity (`0.75 <= r <= 1.25`, `fig1_hysteresis_and_init.png`)

| Branch | Points | `x_DW` (`R^2` / INL) | `g_dev` (`R^2` / INL) | `r_dev` (`R^2` / INL) |
| --- | ---: | ---: | ---: | ---: |
| Right-init (1A) | 6 | 0.9937 / 4.71% FS | 0.9925 / 5.23% FS | 0.9931 / 4.92% FS |
| Left-init (1B) | 6 | 0.9938 / 4.52% FS | 0.9927 / 5.04% FS | 0.9935 / 4.79% FS |
| Staircase up | 8 | 0.9923 / 4.75% FS | 0.9909 / 4.87% FS | 0.9914 / 4.56% FS |
| Staircase down | 8 | 0.9926 / 4.67% FS | 0.9912 / 4.81% FS | 0.9916 / 4.51% FS |

The core band spans `~17.7 nm` in DW position and `0.476` in `g_dev`.

### Hysteresis, Initialization & Symmetry (`fig2_deviation_and_symmetry.png`)

- **Round-trip hysteresis (up - down, 10 points)**: `max |Delta x_DW| = 0.122 nm` (RMS `0.053 nm`), `max |Delta g_dev| = 0.00338` (RMS `0.00144`), comparable to the `0.05 nm` convergence tolerance.
- **Initialization difference (left - right, 8 points)**: `max |Delta x_DW| = 0.043 nm` (RMS `0.023 nm`), `max |Delta g_dev| = 0.00122` (RMS `0.00063`).
- **Mirror residuals**: Pair A yields `x_DW + x_mirror - 800 nm = -0.011 nm` (`Delta f_P = -1.96e-4`); Pair B yields `-0.026 nm` (`Delta f_P = -4.79e-4`).

### Staircase Dynamics (`fig3_staircase_dynamics.png`)

Across the stitched `420 ns` sequence (`228 ns` up, `192 ns` down), `x_DW` cycles cleanly between `420.004` and `388.354 nm` (`g_dev`: `0.965` to `0.194`). Most steps settle in `5.8-21.6 ns`; near the flat well center, settling reaches `33.0-34.9 ns`.
