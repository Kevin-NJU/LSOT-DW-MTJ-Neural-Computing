# 凌晨学长的 MuMax3 基准

复制日期为 2026-12-04。原始目录为 `C:\Users\28960\seadrive_root\GYK\My Libraries\Scientific_Study(Spintronics)\2027大创\学术\Mumax3-DW-MTJ LIF Neuron\凌晨学长成果`。

- `DWMTJ_SAF_clocked_xSOT.mx3`：SAF-DWMTJ 局域 SOT 仿真脚本。
- `postprocess_dwmtj.py`：仿真后处理程序。
- `DWMTJ_MuMax3_benchmark.png`：基准图，源文件名为 `微信图片_20261204153712_204_40.png`。
- `DWMTJ_MuMax3_benchmark_animation.gif`：基准动画。

已核对 `Manual_for_Micromagnetics_Module.pdf`（V2.13）式 (2)/(5)。COMSOL 的交换、各向异性、界面 DMI 系数以场量给出。乘以 `mu0` 后与 MuMax3 对应的 `2*Aex/Ms`、`2*Ku1/Ms`、`2*Dind/Ms` 相等，得到 `Aex = 0.5*mu0*Ms*A`、`Ku1 = 0.5*mu0*Ms*K`、`Dind = 0.5*mu0*Ms*D`。令层间交换场系数 `2*Aex*scale_RKKY/(Ms*cz^2)` 等于 `-mu0*He`，得到 `scale_RKKY = -He*cz^2/A`。

Slonczewski 扭矩在 `Lambda=1`、`EpsilonPrime=0` 时取效率 `Pol/2`。取 `Pol=|thSH|`，按 `GammaLL*hbar/2 = muB` 换算，阻尼型 SOT 系数与 COMSOL 的 `c_sot1 = muB*|thSH|*Je/(e*Ms*d)` 逐项对应。

基准网格为 400 × 5 × 2，单元为 2 × 1 × 1 nm。两个 30 nm SOT 窗位于 365–395 nm 和 405–435 nm，MTJ 窗为 380–420 nm。Scheme B 在预弛豫后运行 0–16 ns，左侧以 `je_left=1.2e12 A/m^2` 在 1–8 ns 内施加脉冲，脉宽 `Tp=0.1 ns`，周期 `T=0.2 ns`。右侧在预弛豫后恒定施加 `je_right=0.6e12 A/m^2`。
