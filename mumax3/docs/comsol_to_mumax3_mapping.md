# COMSOL 到 MuMax3 的物理映射

## 材料换算与 SAF 层

已核对 `Manual_for_Micromagnetics_Module.pdf`（V2.13）式 (2)/(5)。COMSOL 以场量（A/m）给出 `H_eff = A*lap(m) + K*(eK.m)eK + H + H_DMI + H_T`，其中界面 DMI 为 `H_DMI^i = D[(div m)ez - grad mz]`。MuMax3 用磁感应强度表示有效场。将 COMSOL 的场乘以 `mu0`，再与 MuMax3 的交换、各向异性和 DMI 场系数 `2*Aex/Ms`、`2*Ku1/Ms`、`2*Dind/Ms` 逐项相等，得到 `Aex = 0.5*mu0*Ms*A`、`Ku1 = 0.5*mu0*Ms*K`、`Dind = 0.5*mu0*Ms*D`。

Stage 0 设置 `EnableDemag = false`，以换算后的 `Ku1` 表示有效各向异性。薄膜退磁能密度尺度 `0.5*mu0*Ms^2 ≈ 7.60e5 J/m³`，显式退磁对照需重标定本征各向异性。

底层为 mm2，顶层为 mm1。COMSOL 的层间场为 `H_RKKY = -He*m_other`。界面能按 `-sigma_RKKY*m1·m2` 定义，故 `sigma_RKKY = -mu0*Ms*He*cz`。令 MuMax3 的层间交换场系数 `2*A_inter/(Ms*cz^2)` 等于 `-mu0*He`，得 `A_inter = sigma_RKKY*cz/2`。两层 `Aex` 相同，故 `scale_RKKY = A_inter/Aex = -He*cz^2/A`，由 `ext_ScaleExchange` 设置。

当前 Stage 0 对齐网格为 `400×5×2`，`cx=2 nm, cy=1 nm, cz=1 nm`。底层 30 nm SOT 窗分别位于 365–395 nm 和 405–435 nm，顶层 MTJ 窗为 380–420 nm，对应半开 x 索引 `[190, 210)`。

## 阻尼和局域 SOT

已核对 Slonczewski 局域 SOT 映射。采用 `DisableZhangLiTorque=true`、`Lambda=1`、`EpsilonPrime=0`、`FreeLayerThickness=1e-9` 和 `FixedLayer=(-1,0,0)`，仅在底层 SOT 区域设置 `Pol=0.1`，其余区域取 0。`Lambda=1` 时 Slonczewski 效率为 `Pol/2`，阻尼型扭矩系数为 `GammaLL*hbar*Pol*Je/(2*e*Ms*d)`。用 `GammaLL*hbar/2 = muB` 和 `Pol=|thSH|`，逐项对应 COMSOL 的 `c_sot1 = muB*|thSH|*Je/(e*Ms*d)`，扭矩强度 1:1 对应。

端部吸收层取 `d = min(x, LX-x)`、`u = max(0, 1-d/L_abl)`，阻尼为 `alpha_min + (alpha_max-alpha_min)*u^2`。两个底层 SOT 窗分别使用 `w_sot1`、`w_sot2`，其中 `w_i = flc2hs(x-(xc_i-L_i/2),ds_i)*flc2hs((xc_i+L_i/2)-x,ds_i)`。将局域电流和极化方向映射到阻尼型扭矩，验证符号与量纲。MuMax3 最多 256 个区域，离散分箱需为跨层区域配对维持 RKKY。平滑方案可用空间掩模和依赖磁化的自定义有效场（`AddFieldTerm`）表达等价扭矩，并验证 Gilbert 转换。

## 读出与对照指标

- `xDW_dw = ∫x*(∂x m1z)^2 dx / ∫(∂x m1z)^2 dx`。
- `vDW_dw = -∫(∂t m1z)*(∂x m1z) dx / ∫(∂x m1z)^2 dx`。
- `mzAvg_mtj = ∫mask_mtj*m1z dA / ∫mask_mtj dA`，Stage 0 顶层窗口为 380–420 nm，既有 COMSOL 基准窗口为 385–415 nm。
- `fP = (1 + mrefZ*mzAvg_mtj)/2`，`fAP = 1-fP`。令 `T = TMR0`，则 `Gnorm = (1+fP*T)/(1+T)`，`Rnorm = 1/Gnorm`。
- `Rsw = (1+fPmax*T)/(1+fP*T)`，`Gsw = 1/Rsw`，`gdev = (fP-fPmin)/(fPmax-fPmin)`，`rdev = (Rsw-1)/TMRsw`，其中 `TMRsw = (fPmax-fPmin)*T/(1+fPmin*T)`。
- 带截距 OLS 给出 `R² = 1-SSE/SST`，`INL %FS = 100*max|y-y_fit|/(max(y)-min(y))`。
- 对已完成的正向回拉，以末帧为 `x_end`，令 `Δx = x_end-x_start`。在 10%–90% 位移区间对 `ln(x_end-x(t))` 与时间做 OLS，负斜率给出 `tau_leak = -1/slope`。首个达到 `x_start+0.9*Δx` 的采样时刻为 `t90`，415 nm 到达时间采用相同的首帧判据。
