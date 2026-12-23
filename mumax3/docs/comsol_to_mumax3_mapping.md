# COMSOL to MuMax3 Physical Mapping

## Material Conversion & SAF Layers

Verified against `Manual_for_Micromagnetics_Module.pdf` (V2.13), Eqs. (2)/(5). COMSOL defines the effective field in `A/m` as `H_eff = A*lap(m) + K*(eK.m)eK + H + H_DMI + H_T` with interfacial DMI `H_DMI^i = D[(div m)ez - grad mz]`. Multiplying by `mu0` and matching MuMax3 coefficients `2*Aex/Ms`, `2*Ku1/Ms`, and `2*Dind/Ms` yields:

- `Aex = 0.5 * mu0 * Ms * A`
- `Ku1 = 0.5 * mu0 * Ms * K`
- `Dind = 0.5 * mu0 * Ms * D`

Stage 0 uses `EnableDemag = false` so `Ku1` represents the effective perpendicular anisotropy (thin-film demagnetizing energy scale `0.5 * mu0 * Ms^2 ~ 7.60e5 J/m^3`). Explicit demag comparisons require re-calibrating intrinsic anisotropy.

With bottom layer `mm2` and top layer `mm1`, COMSOL's interlayer field is `H_RKKY = -He * m_other`. Matching MuMax3's interlayer exchange coefficient `2 * A_inter / (Ms * cz^2) = -mu0 * He` gives `sigma_RKKY = -mu0 * Ms * He * cz`, `A_inter = sigma_RKKY * cz / 2`, and `scale_RKKY = A_inter / Aex = -He * cz^2 / A` (applied via `ext_ScaleExchange`).

The aligned Stage 0 grid is `400 x 5 x 2` (`cx = 2 nm, cy = 1 nm, cz = 1 nm`). Bottom-layer `30 nm` SOT windows span `365-395 nm` and `405-435 nm`; the top-layer MTJ window spans `380-420 nm` (`x` indices `[190, 210)`).

## Damping & Local SOT

Using Slonczewski torque with `DisableZhangLiTorque = true`, `Lambda = 1`, `EpsilonPrime = 0`, `FreeLayerThickness = 1e-9`, `FixedLayer = (-1, 0, 0)`, and `Pol = |thSH| = 0.1` only inside the bottom-layer SOT windows, the damping-like torque coefficient `GammaLL * hbar * Pol * Je / (2 * e * Ms * d)` matches COMSOL's `c_sot1 = muB * |thSH| * Je / (e * Ms * d)` 1:1 (since `GammaLL * hbar / 2 = muB`).

Absorbing end damping follows `alpha_min + (alpha_max - alpha_min) * u^2`, where `d = min(x, LX - x)` and `u = max(0, 1 - d / L_abl)`. Local window envelopes use `w_i = flc2hs(x - (xc_i - L_i/2), ds_i) * flc2hs((xc_i + L_i/2) - x, ds_i)`.

## Readout & Comparison Metrics

- `xDW_dw = int(x * (dx m1z)^2) / int((dx m1z)^2)`
- `vDW_dw = -int((dt m1z) * (dx m1z)) / int((dx m1z)^2)`
- `mzAvg_mtj = int(mask_mtj * m1z dA) / int(mask_mtj dA)` (`380-420 nm` in Stage 0; `385-415 nm` in COMSOL baseline)
- `fP = (1 + mrefZ * mzAvg_mtj) / 2`, `fAP = 1 - fP`
- `Gnorm = (1 + fP * T) / (1 + T)`, `Rnorm = 1 / Gnorm` (`T = TMR0`)
- `Rsw = (1 + fPmax * T) / (1 + fP * T)`, `Gsw = 1 / Rsw`
- `gdev = (fP - fPmin) / (fPmax - fPmin)`, `rdev = (Rsw - 1) / TMRsw`, with `TMRsw = (fPmax - fPmin) * T / (1 + fPmin * T)`
- OLS with intercept gives `R^2 = 1 - SSE/SST` and `INL %FS = 100 * max|y - y_fit| / (max(y) - min(y))`.
- For completed pullback trajectories, `tau_leak = -1 / slope` from OLS on `ln(x_end - x(t))` over the `10%-90%` displacement interval; `t90` is the first frame reaching `x_start + 0.9 * (x_end - x_start)`.
