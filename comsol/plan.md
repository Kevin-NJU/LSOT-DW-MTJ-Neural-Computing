# COMSOL Simulation Plan

## Completed

- [x] Built `800 x 5 x 1 nm` SAF geometry with a structured mesh of 1,000 hexahedra.
- [x] Established static SAF Néel domain-wall baseline (`mm1`/`mm2`) with RKKY coupling, interfacial DMI, antiparallel initialization, and parabolic absorbing damping `alpha_abl`.
- [x] Standardized parameter, variable, and node names; verified numerical equivalence (`RMS ~ 2e-4` at `rtol=1e-3`).
- [x] **Step A · Global y-SOT**: `Je_gsot=4e11 A/m^2`, `sigY_gsot=1`, confirming steady DW translation.
- [x] **Step B · Single local x-SOT window**: `sot1` centered at `380 nm`, `Je_sot1=2e12 A/m^2`, `sigX_sot1=-1`, pulse `0.2-1.2 ns`, confirming motion and pinning.
- [x] **Step C · Dual local x-SOT round-trip**: `sot1` at `380 nm` (`0.2-1.2 ns`) and `sot2` at `420 nm` (`1.6-2.6 ns`), solving `0-3.2 ns` (`max |m1Z+m2Z| = 0.0354`). DW center moves `420.00 -> 377.79 -> 378.02 -> 422.58 -> 425.12 nm`.
- [x] **MTJ readout & 10-cycle pulsed verification**: Added top-surface readout (`385-415 nm`, `int_mtj`/`mask_mtj`/`mzAvg_mtj`), `mrefZ_mtj=1`, `TMR0_mtj=1.5`, `fP`/`fAP`, `Rnorm`/`Rsw`/`rdev`, and calibrated 10-cycle switching (`TMRsw_mtj = 108.31%` at `3.2 ns` period).
- [x] **DW tracking & pulse-timing optimization (Stages 1-3)**: Added `int_dw`, `xDW_dw`, and Thiele-projected `vDW_dw` (central-difference correlation `0.9919`). Swept `Tp` (`1.2/1.3/1.4 ns`) and `Tgap` (`0.2/0.4/0.6/0.8 ns`), passing all 10 cycles at `Tp=1.4 ns, Tgap=0.2 ns` (`TMRsw_mtj=96.45%`).
- [x] **High-speed timing production run (`Tp=1.35 ns`, `Tgap=0.05 ns`, `357.1 MHz`)**: Passed all 10 cycles over `0-29.0 ns` (581 frames) with `max |vDW_off|=3.64 m/s`, `maxPosErr=1.13 nm`, `spread_x=0.57 nm`, `spread_mz=0.0154`, `TMRsw_mtj=95.79%`.
- [x] **Phase 0 · Conductance readout & lightweight base model**: Added `Gnorm_mtj`, `Gsw_mtj`, `gdev_mtj` and created a solution-free base model (`~1.87 MiB`, kept locally) for analog/LIF sweeps.

## Current Mainline: Linear Conductance States & LIF Neuron

- [x] **Phase 1A · Independent-point dual-current DC sweep**: 63 points across `J2/J0 = 0.40, 0.20, 0.10, 0.05` and `L_sot = 30/40/45/50 nm` (60 converged, 3 time-capped). Moving from `30 nm` to `40 nm` merges the center potential well: over `0.75 <= r <= 1.25` at `J2/J0=0.20`, `g_dev` linearity improves to `R^2 = 0.9925`, `INL = 5.23% FS`, and `r=1` settling time drops from `33.4 ns` to `19.2 ns`.
- [x] **Phase 1B · Bidirectional staircase hysteresis & symmetry**: `L_sot = 40 nm`, `J2/J0 = 0.20`, 31/31 runs reached `converged_A` with zero retries (21-step staircase, 8 left-init points, 2 mirror checks). Core-band `g_dev` achieves `R^2 = 0.991-0.993`, `INL = 4.81-5.23% FS`, max round-trip `|Delta x_DW| = 0.122 nm`, max init mismatch `0.043 nm`, and mirror residuals `-0.011 / -0.026 nm`.
- [x] **Phase 2 · Leaky pullback & minimum effective bias `J2`**: 14/14 runs completed with zero stalls (6 main pullback points `J2/J0=0.20-0.02`, 6 multi-init checks, 2 zero-bias retention checks). Minimum effective bias under strict convergence is `J2,min/J0 = 0.05` (`tau_leak = 32.11 ns`, `1/16` standby power proxy vs `0.20`). Zero-bias drift over `48 ns` is `0.044 nm` (`r_init=1.00`) and `0.357 nm` (`r_init=1.25`).
- [ ] **Phase 3 · Analog conductance weight & LIF spiking demonstrations**: Calibrate pulse-based integrate/leak/reset operation using Phase 1B/2 operating points.

## Optional Follow-ups

- [ ] **Step D · Multi-pulse & clocked timing alignment** against the reference `16 ns` protocol.
- [ ] **Step E · Additional observables** (`aveDom`, Néel vector components, and separated magnetic energy terms `Eex/Eani/EDMI/EIEC`).
- [ ] **Optional · Extended non-volatile zero-bias retention** beyond `48 ns`.
