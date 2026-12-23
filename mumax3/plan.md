# MuMax3 Milestones

1. **Stage 0 · MuMax3–COMSOL baseline alignment**: Verify static SAF Néel DW at `x0 = 420 nm`. Reproduce DC equilibrium near `400.0 nm` (`L_sot = 40 nm, r = 1.0`) and leaky pullback at `J2/J0 = 0.20, 0.10, 0.05`.
2. **Track 1 · LIF neuron tuning (mainline)**: Sweep active/passive reset, refractory period, and multi-pulse temporal integration. Add thermal noise (`Temp > 0`) to characterize stochastic firing.
3. **Track 2 · Variable local-SOT linear states**: Sweep `L_sot = 30-50 nm`, window gap, and edge smoothing `ds_sot`. Compare Route B pulse-width modulation against Route A DC current ratio for linearity and hysteresis.
4. **Track 3 · Exploratory directions**: Assess `300 K` thermal stability, asymmetric dual SOT windows, explicit demagnetization vs `K_eff`, and multi-DW synaptic-neuron coupling.
