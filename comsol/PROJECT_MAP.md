# COMSOL Project Map

## Goal

In COMSOL 6.4, model a dual-sublattice synthetic antiferromagnet (SAF) Néel domain wall (DW) driven by local x-polarized spin-orbit torques (LSOT), with magnetic tunnel junction (MTJ) resistance and conductance readout.

## Key Scripts & Artifacts

- **Automation scripts (`scripts/`)**:
  - `SweepPulseTiming.java`: Single-variable sweep over pulse width `Tp` and gap `Tgap`.
  - `RunStage3Final10Cyc.java`: Production 10-cycle verification (`Tp=1.35 ns`, `Tgap=0.05 ns`, `0-29.0 ns`, 581 frames).
  - `SweepAnalogDc.java` / `SweepAnalogDcAdaptive.java`: Dual-current DC sweeps with adaptive runtime extension checking tail-window velocity and position span.
  - `SweepAnalogNext.java`: Continuation sweeps for bidirectional staircases, left initialization, mirror symmetry checks, and pullback tests.
  - `run_phase1a_longplan.py` / `run_analog_lif_queue.py`: Batch queue orchestration scripts.
  - `comsol_session.ps1`: Helper for checking/managing COMSOL GUI sessions before headless batch writes.
  - `archive/`: Historical construction scripts (`StandardizeMph.java`, `AddLocalSot2.java`, `AddMtjParams.java`, `AddMtjIntegral.java`, `RunMtj10Cycles.java`, `AddDwTracking.java`, `AddMtjConductanceAndLiteBase.java`, `mph_probe.ps1`, `start_comsol_bridge.cmd`).
- **Distilled exports (`exports/`)**:
  - `pulse_sweep/`: `plot_pulse_figures.py` and final timing-sweep / 10-cycle verification plots.
  - `analog_lif/phase1a/`: `analyze_phase1a.py`, `plot_phase1a_report.py`, `discussion_guide.md`, and final plots (`fig1`-`fig6`).
  - `analog_lif/phase1b/`: `plot_phase1b_report.py`, `discussion_guide.md`, and final plots (`fig1`-`fig3`).
  - `analog_lif/phase2/`: `plot_phase2_report.py`, `discussion_guide.md`, and final plots (`fig1`-`fig3`).

## Naming Conventions

- Quantities follow `<qty>_<mod>` (`LX`, `LY`, `LZ`; `_1`/`_2` for top/bottom layers; `abl` for absorbing damping; `gsot`, `sot1`, `sot2` for SOT channels).
- Vector components use uppercase `X/Y/Z` (e.g., `sigX_sot1`, `tauX_sot1`, `m1X`, `m2X`).
- COMSOL node labels use English Title Case with `SOT/DW/SAF/3D` uppercase.

## Baseline Model Structure

- **Geometry (`geom1`)**: `LX = 800 nm`, `LY = 5 nm`, `LZ = 1 nm`.
- **Mesh (`mesh1`)**: Mapped boundary (`numelem = 2` along Y) swept along X (`numelem = 500`), giving 1,000 hexahedral elements with quality 1.00.
- **Physics**: `mm1` (top layer) and `mm2` (bottom layer) with `Ms = 1.1e6 A/m`, `A = 1.45e-11`, `K = 0.3625e5`, `D = 1.45e-3`, `Ditype = 1`. Antiferromagnetic RKKY coupling fields are `-He*m2` and `-He*m1` with `He = 3.62e5 A/m`.
- **Damping & SOT**: Parabolic absorbing boundary damping `alpha_abl` rises from `0.06` in the center to `1.0` over `250 nm` at each end. Bottom-layer torque is `mm2.tau = en_gsot*tau_gsot + en_sot1*tau_sot1 + en_sot2*tau_sot2` (`en_gsot=0`, `en_sot1=1`, `en_sot2=1` in dual-window mode).
- **MTJ & DW Readout**: Top-surface integral `int_mtj` over `385-415 nm` computes `mzAvg_mtj`, `fP`/`fAP`, `Rnorm`/`Rsw`/`rdev`, and `Gnorm`/`Gsw`/`gdev` (`mrefZ_mtj=1`, `TMR0_mtj=1.5`). Edge integral `int_dw` computes gradient-weighted center `xDW_dw` and Thiele-projected velocity `vDW_dw`.
- **Production Calibration (`Tp=1.35 ns, Tgap=0.05 ns`)**: `fPmin_mtj = 0.12254`, `fPmax_mtj = 0.87852`, `TMRsw_mtj = 95.79%`.
