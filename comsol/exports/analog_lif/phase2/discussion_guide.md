# Phase 2 Discussion Guide

## Setup & Evaluation Criteria

Starting from Phase 1B steady-state checkpoints (`L_sot = 40 nm`), `J1` is ramped smoothly to `0` over `0-0.1 ns` while holding `J2` to measure leaky pullback, extract `tau_leak(J2)`, and determine the minimum effective bias. Two zero-bias runs (`J1 = J2 = 0`) evaluate short-term retention.

All 14 runs completed on the first attempt with zero retries and zero `pinned_stall` events:
- **Wave 2A (6 main pullback runs)**: `r_init = 1.25` (`391.914 nm`), `J2/J0 = 0.20, 0.15, 0.10, 0.05, 0.03, 0.02`.
- **Wave 2B (6 multi-init runs)**: `r_init = 1.00` (`400.006 nm`) and `1.50` (`388.354 nm`) at `J2/J0 = 0.20, 0.10, 0.05`.
- **Wave 2C (2 zero-bias retention runs)**: `r_init = 1.00` and `1.25` observed for `48 ns`.

Runs achieving strict convergence A/B with `x_DW >= 415 nm` are labeled `pulled_back`. Under this criterion, the minimum effective bias is **`J2,min/J0 = 0.05`** (`tau_leak = 32.11 ns`).

## Key Results

### Pullback Dynamics & Retention (`fig1_leaky_pullback_vs_j2.png`)

| `J2/J0` | Status | Final `x_DW` (nm) | `t_reach,415` (ns) | `t_90` (ns) | `tau_leak` (ns) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.20 | `pulled_back` | 419.984 | 4.4 | 5.2 | 2.06 |
| 0.15 | `pulled_back` | 419.991 | 7.6 | 9.3 | 3.63 |
| 0.10 | `pulled_back` | 419.955 | 17.1 | 20.9 | 8.24 |
| 0.05 | `pulled_back` | 419.694 | 67.7 | 80.7 | 32.11 |
| 0.03 | `cap_reached` (240 ns) | 417.609 | 184.8 | — | — |
| 0.02 | `cap_reached` (300 ns) | 410.397 | — | — | — |

At zero bias over `48 ns`, drift is only `0.044 nm` (`|Delta g_dev| = 0.00124`) from `r_init = 1.00`, and `0.357 nm` (`|Delta g_dev| = 0.00993`) from `r_init = 1.25`.

### Multi-Init Consistency (`fig2_init_state_comparison.png`)

All 9 runs across `r_init = 1.00, 1.25, 1.50` recover to the right resting state (`419.5-420.0 nm`, `g_dev ~ 0.96`). Extracted `tau_leak` values (ns) are:
- `J2/J0 = 0.20`: `1.68 / 2.06 / 2.30`
- `J2/J0 = 0.10`: `7.24 / 8.24 / 9.02`
- `J2/J0 = 0.05`: `27.75 / 32.11 / 34.75`

### Speed–Power Tradeoff (`fig3_tau_leak_power_tradeoff.png`)

Across the four converged biases, `tau_leak * (J2/J0)^2` stays nearly constant (`0.0825, 0.0816, 0.0824, 0.0803 ns`), supporting `tau_leak ~ J2^-2`. Lowering `J2/J0` from `0.20` to `0.05` reduces the standby power proxy `(J2/J0)^2` by `16x` (`0.04 -> 0.0025`).

## Operating Points for Phase 3

- **Analog weight**: Write in `0.75 <= r <= 1.25`, then drop both currents to zero for short-term retention (`< 0.36 nm` drift in `48 ns`).
- **Fast-leak LIF**: `J2/J0 = 0.10` (`tau_leak ~ 8.2 ns`, `t_90 ~ 20.9 ns`, `1/4` standby power vs `0.20`).
- **Low-power LIF**: `J2/J0 = 0.05` (`tau_leak ~ 32.1 ns`), paired with a short high-amplitude `J2` reset pulse after firing.
