# LSOT-DW-MTJ-Neural-Computing

Neuromorphic computing research archive exploring **dual local x-polarized spin-orbit torque (LSOT)** control of a **synthetic antiferromagnetic (SAF) Néel domain-wall magnetic tunnel junction (DW-MTJ)**.

> **Curation principle:** This repository stores only the distilled research ideas, simulation/analysis code, parameter mappings, and final figures. Heavy `.mph` binaries, raw frame-by-frame CSVs, `results/` / `staging/` dumps, virtual environments, and intermediate logs remain local.

## Research Objectives

1. **High-speed deterministic DW-MTJ switching**: Demonstrate repeatable multi-cycle switching of a SAF Néel domain wall driven by alternating local x-SOT windows with calibrated MTJ resistance/conductance readout.
2. **Analog synaptic weight states**: Reshape the dual-LSOT window geometry (`L_sot = 30 nm -> 40 nm`) to eliminate the central pinning barrier and achieve low-hysteresis, linear conductance control (`g_dev` vs. `r = J1/J2`).
3. **Leaky Integrate-and-Fire (LIF) neuron dynamics**: Quantify passive pullback (`tau_leak`), minimum effective restoring bias (`J2,min`), speed–power scaling, and zero-bias retention across both COMSOL 6.4 and MuMax3.

## Device Schematic

![Dual LSOT SAF Néel DW-MTJ Device Schematic](assets/device_schematic.svg)

- **Strip geometry**: `800 x 5 nm` SAF dual-sublattice strip (`mm1` top free layer, `mm2` bottom driven layer, `1 nm` each) with antiferromagnetic RKKY coupling (`He = 3.62e5 A/m`), interfacial DMI, and parabolic absorbing end damping (`alpha_abl: 0.06 -> 1.0`).
- **Dual LSOT windows**: Centered at `380 nm` (`J1` input) and `420 nm` (`J2` bias/leak), with polarization `sigma_x = -1`.
- **MTJ readout**: Centered at `400 nm` (`385-415 nm` in COMSOL, `380-420 nm` in MuMax3; `TMR0 = 1.5`).

## Selected Public Simulation Results

### 1. High-Speed 10-Cycle Pulsed Verification (COMSOL 6.4)

At `Tp = 1.35 ns` and `Tgap = 0.05 ns` (`357.1 MHz`), the production model passes all 10 cycles with `TMR_sw = 95.79%`, peak turn-off speed `3.64 m/s`, and gap-end spread `0.57 nm` (`max error = 1.13 nm`).

![10-cycle high-speed verification](comsol/exports/pulse_sweep/plots/pulse_fig2_10cyc_highspeed_verification.png)

### 2. Window Geometry & Effective Potential (Phase 1A)

Widening each LSOT window from `30 nm` (`10 nm` central gap) to `40 nm` merges the double-well barrier into a smooth central well, enabling continuous analog positioning around `x = 400 nm`.

![Local torque windows and effective potential](comsol/exports/analog_lif/phase1a/plots/fig1_window_and_potential.png)

### 3. Linear Analog Conductance, Hysteresis & Symmetry (Phase 1B)

For `L_sot = 40 nm` at `J2/J0 = 0.20`, all four branches (right-init, left-init, staircase up, staircase down) collapse across the core band `0.75 <= r <= 1.25`:

- `g_dev` linearity: `R^2 = 0.991-0.993`, `INL = 4.81-5.23% FS`
- Round-trip hysteresis (up − down): `max |Delta x_DW| = 0.122 nm`
- Opposite-initialization mismatch: `max |Delta x_DW| = 0.043 nm`

![Converged branches and core-band linearity](comsol/exports/analog_lif/phase1b/plots/fig1_hysteresis_and_init.png)

![Bidirectional staircase dynamics](comsol/exports/analog_lif/phase1b/plots/fig3_staircase_dynamics.png)

### 4. Leaky Pullback, Retention & Speed–Power Tradeoff (Phase 2)

Turning off `J1` while maintaining `J2` yields controlled leaky pullback down to `J2,min/J0 = 0.05` (`tau_leak = 32.11 ns`, `16x` lower standby power proxy vs. `J2/J0 = 0.20`). At zero bias (`J1 = J2 = 0`), short-term drift over `48 ns` is `< 0.36 nm`.

![Leaky pullback and zero-bias retention](comsol/exports/analog_lif/phase2/plots/fig1_leaky_pullback_vs_j2.png)

![Leak time constant vs standby power proxy](comsol/exports/analog_lif/phase2/plots/fig3_tau_leak_power_tradeoff.png)

### 5. MuMax3 Cross-Validation: Gap Comparison & Dynamics

Comparing `10 nm` (`380/420 nm` SOT centers) and `12 nm` (`379/421 nm`) gaps in MuMax3 highlights the barrier-crossing threshold under pulsed excitation.

![MuMax3 gap10nm vs gap12nm overlay](mumax3/figures/cmp_gap10nm_vs_gap12nm_overlay.png)

| `gap10nm` (breathe-fade) | `gap12nm` (pinned oscillation) |
| :---: | :---: |
| ![gap10nm animation](mumax3/figures/gap10nm_anim_0-16ns_overview_varfps_v5a_breathe_fade.gif) | ![gap12nm animation](mumax3/figures/gap12nm_anim_0-16ns_overview_varfps.gif) |

## Repository Layout

- `assets/device_schematic.svg` — Clean vector schematic of the dual-LSOT SAF DW-MTJ device.
- `comsol/` — COMSOL 6.4 Java/Python automation scripts, historical build scripts (`scripts/archive/`), English discussion guides, plotting scripts, and final figures (`pulse_sweep/`, `analog_lif/phase1a|1b|2/`).
- `mumax3/` — MuMax3 `.mx3` scripts, parameter config, COMSOL-to-MuMax3 physical mapping (`docs/`), analysis/rendering scripts, reference benchmark, and final static plots & representative animations (`figures/`).

## Excluded Local Artifacts

- COMSOL `.mph` binaries and `.comsol_tmp/`
- MuMax3 `results/`, `staging/`, `*.ovf`, and `*.out/`
- Raw frame-by-frame CSVs, `run_state.json`, and verbose run logs
- Python virtual environments (`.venv/`), caches (`__pycache__/`, `.codegraph/`), and non-final draft figures
