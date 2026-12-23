# MuMax3 Project Map

The Stage 0 baseline models an `800 x 5 nm` SAF strip on a `400 x 5 x 2` grid (`2 x 1 x 1 nm` cells). Both Néel domain walls start co-located at `420 nm`. Two `30 nm` SOT windows in the bottom layer (`mm2`) sit at `365-395 nm` and `405-435 nm`, while the top-layer (`mm1`) MTJ readout window spans `380-420 nm` (compared with `385-415 nm` in COMSOL, where `40 nm` SOT windows give `400.008 nm` equilibrium at `r = J1/J2 = 1`).

- `config/`: Verified baseline parameters (`baseline_params.json`).
- `docs/`: Physical mapping from COMSOL to MuMax3 (`comsol_to_mumax3_mapping.md`).
- `sim/common/`: Shared simulation skeleton (`saf_dwmtj_baseline.mx3`).
- `sim/lif_neuron/`: LIF scripts (`saf_dwmtj_gap10nm_ref.mx3` and `saf_dwmtj_gap12nm.mx3`).
- `sim/analog_sot/`: Planned sweeps for variable local-SOT linear states.
- `analysis/`: MTJ readout (`readout.py`) and comparison/animation plotting (`plot_lif_suite.py`).
- `scripts/`: Remote GPU workflow helper (`rog_mumax.ps1`).
- `references/lingchen_mumax3/`: Benchmark MuMax3 script, post-processing code, and reference plots/animation.
- `figures/`: Final static comparison plots (PNG/PDF) and representative animations (`v5a`, `v5b`, `gap12nm`).

Raw simulation outputs (`results/`, `staging/`, `*.ovf`, `*.out/`) and `.venv/` remain local.
