# Micromagnetics (COMSOL 6.4)

COMSOL micromagnetics simulation scripts and distilled summaries for the LSOT-driven SAF Néel domain-wall MTJ (DW-MTJ) study.

- `scripts/`: Active Java/Python/PowerShell automation scripts (`SweepPulseTiming.java`, `RunStage3Final10Cyc.java`, `SweepAnalogDc.java`, `SweepAnalogDcAdaptive.java`, `SweepAnalogNext.java`, `run_phase1a_longplan.py`, `run_analog_lif_queue.py`, `comsol_session.ps1`).
- `scripts/archive/`: Historical model-construction and migration scripts kept for reproducibility.
- `exports/pulse_sweep/`: Timing-sweep plotting script and final verification figures (`pulse_fig1_timing_sweep_criteria.png`, `pulse_fig2_10cyc_highspeed_verification.png`).
- `exports/analog_lif/`: Plotting scripts, English discussion guides, and final figures for Phase 1A (DC bias sweep & geometry comparison), Phase 1B (bidirectional hysteresis & symmetry), and Phase 2 (leaky pullback & zero-bias retention).

Large `.mph` binaries, `.comsol_tmp/` caches, frame-by-frame CSVs, and intermediate logs remain local and are excluded from this repository.
