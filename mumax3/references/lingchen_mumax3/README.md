# Reference MuMax3 Benchmark

Archived baseline scripts and figures for verifying the COMSOL-to-MuMax3 mapping.

- `DWMTJ_SAF_clocked_xSOT.mx3`: SAF DW-MTJ local x-SOT simulation script.
- `postprocess_dwmtj.py`: Post-processing and plotting script.
- `DWMTJ_MuMax3_benchmark.png`: Static reference figure.
- `DWMTJ_MuMax3_benchmark_animation.gif`: Reference animation.

Parameters match the COMSOL formulation via `Aex = 0.5*mu0*Ms*A`, `Ku1 = 0.5*mu0*Ms*K`, `Dind = 0.5*mu0*Ms*D`, and `scale_RKKY = -He*cz^2/A`. With `Lambda = 1`, `EpsilonPrime = 0`, and `Pol = |thSH|`, the Slonczewski damping-like torque matches COMSOL's `c_sot1 = muB*|thSH|*Je/(e*Ms*d)`.

Grid: `400 x 5 x 2` (`2 x 1 x 1 nm` cells). Two `30 nm` SOT windows sit at `365-395 nm` and `405-435 nm`, with the MTJ readout window spanning `380-420 nm`. Over `0-16 ns`, left-side pulses (`je_left = 1.2e12 A/m^2`, `Tp = 0.1 ns`, `T = 0.2 ns`) run during `1-8 ns` against a constant right bias (`je_right = 0.6e12 A/m^2`).
