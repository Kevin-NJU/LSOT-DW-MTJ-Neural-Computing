# 仿真复现计划

## 已完成

- [x] 建立 `800×5×1 nm` 几何和包含 1000 个六面体的结构化网格。
- [x] 建立静态 SAF Néel 畴壁基线。`mm1`/`mm2` 采用 RKKY 耦合、界面 DMI 和反平行初态，并启用抛物线吸收阻尼 `alpha_abl`。
- [x] 统一命名。`_renamed.mph` 已验证与原模型数值等价。`rtol=1e-3` 下，GUI 与批处理求解结果的 RMS 偏差约为 `2e-4`。
- [x] **Step A · 全局 y-SOT**。设置 `Je_gsot=4e11[A/m^2]`、`sigY_gsot=1`，验证畴壁持续平移。
- [x] **Step B · 单个局部 x-SOT 窗口**。`sot1` 位于 `380 nm`，设置 `Je_sot1=2e12[A/m^2]`、`sigX_sot1=-1`，脉冲为 `0.2–1.2 ns`。已验证畴壁向窗口移动并钉扎。
- [x] **Step C · 双局部 x-SOT 窗口往返**。`sot1` 位于 `380 nm`，在 `0.2–1.2 ns` 开启。`sot2` 位于 `420 nm`，在 `1.6–2.6 ns` 开启。`0..3.2 ns` 求解耗时 `312.2 s`，`max |m1Z+m2Z| = 0.0354`。畴壁中心依次位于 `420.00 nm (0 ns) → 377.79 nm (1.2 ns) → 378.02 nm (1.6 ns) → 422.58 nm (2.6 ns) → 425.12 nm (3.2 ns)`。
- [x] **MTJ 读出与 10 周期脉冲测试**。在 `385–415 nm` 建立顶面归一化读出（`int_mtj`/`mask_mtj`/`mzAvg_mtj`），写入 `mrefZ_mtj=1`、`TMR0_mtj=1.5`、`fP_mtj`/`fAP_mtj`、`Rnorm_mtj`/`Rsw_mtj`/`rdev_mtj`。配置 `0–1 ns` 弛豫后 10 组 `3.2 ns` 周期脉冲（`1+0.6+1+0.6 ns`），以 `range(0,0.1,33)`（331 帧，`maxstep=0.05 ns`，`rtol=1e-3`）完成求解（耗时 `2639.1 s`），校准得 `fPmin_mtj=0.08873`、`fPmax_mtj=0.90693`、`TMRsw_mtj=108.31%`。
- [x] **DW 跟踪与脉冲时序单变量优化（Stage 1–3）**。添加 `int_dw`、`xDW_dw` 与投影速度 `vDW_dw`（`gev2` → `tbl2`，中心差分相关性 `0.9919`）；单变量扫描 `Tp`（`1.2/1.3/1.4 ns`）与 `Tgap`（`0.2/0.4/0.6/0.8 ns`）后曾写入 `Tp=1.4 ns`、`Tgap=0.2 ns`（`T=3.2 ns`，`2407.2 s`，`642.3 MB`）：全 10 周期 **PASS**（`max |vDW_off|=2.62 m/s`、`maxPosErr=1.39 nm`、`spread_x=0.74 nm`、`spread_mz=0.0178`、`TMRsw_mtj=96.45%`，导出 `exports/pulse_sweep/final/final_Tp1.4_Tgap0.2_N10.csv`）。
- [x] **高速时序拓展与主力模型更新（`Tp=1.35 ns` / `Tgap=0.05 ns`）**。续扫 `1.4+0.1`、`1.35+0.1`、`1.35+0.05` 均全 PASS 后，将最优高速工况 `Tp=1.35 ns`、`Tgap=0.05 ns`（`T=2.8 ns`、`357.1 MHz`、`0..29.0 ns`、`dt_out=0.05 ns`、581 帧）写入主力模型（`1954.1 s`，`1071.0 MB`）：10 周期全 **PASS**（`max |vDW_off|=3.64 m/s`、`maxPosErr=1.13 nm`、`spread_x=0.57 nm`、`spread_mz=0.0154`、`worst_mz=-0.679/+0.682`），重校准得 `fPmin_mtj=0.12254`、`fPmax_mtj=0.87852`、`TMRsw_mtj=95.79%`，刷新 `tbl1`/`tbl2` 并导出 `exports/pulse_sweep/final/final_Tp1.35_Tgap0.05_N10.csv`。

- [x] **Phase 0 · 电导读出与轻量基模**。主力模型保留 `range(0,0.05,29)` 的 581 帧，重载后 `tbl1` 的 581 × 10 个数值通过校验。`Gnorm_mtj` 范围 `[0.4735267743027392, 0.9271122999326986]`，`Gsw_mtj` 范围 `[0.5107544947220114, 0.9999999999998905]`，`gdev_mtj` 范围 `[-1.3411951483645816E-13, 0.9999999999997763]`。轻量基模 `models/runs/Local-SOT-DWMTJ_analog_lif_base.mph`（1.965572 MB，即 1.874515533447265625 MiB）重载验证通过，`sol1`、`tbl1` 和 `tbl2` 均为空。

## 当前新主线：DW-MTJ 线性电导态与 LIF 神经元

- [x] **Phase 1A · 独立点双电流扫描**。完成四档 $J_2/J_0=0.40,0.20,0.10,0.05$ 和 40/45/50 nm 几何探查，共 63 点，60 点收敛，3 点达到时间上限。30 nm 窗在 $r=1.05$ 的 0.05 档收敛于右阱 406.695 nm，0.40/0.20 档收敛于约 389.7 nm。40 nm 窗在 0.20 档、$0.75\le r\le1.25$ 的 $g_{\mathrm{dev}}$ 拟合达 $R^2=0.9925$、INL 5.23%FS。$r=1$ 的收敛时间由 33.4 ns 降至 19.2 ns。Wave 4 报告与图见 `exports/analog_lif/phase1a/`。
- [x] **Phase 1B · 双向阶梯回线扫描**。完成 $L_\mathrm{sot}=40$ nm、$J_2/J_0=0.20$ 下的双向阶梯 21 步、左初态 8 点与镜像对称抽检 2 点（31/31 `converged_A`，零重试）。核心区 $0.75\le r\le1.25$ 四支路 $g_\mathrm{dev}$ 拟合 $R^2=0.991\text{–}0.993$，INL 为 4.81–5.23%FS。往返最大 $|\Delta x_\mathrm{DW}|=0.122$ nm，左右初态最大差 0.043 nm，镜像位置残差为 −0.011、−0.026 nm。报告、图与中文讲解稿见 `exports/analog_lif/phase1b/`。
- [x] **Phase 2 · 关断 $J_1$ 的 Leaky 动力学与最小有效 $J_2$**。完成主回拉 6 档（$J_2/J_0=0.20\text{–}0.02$）、多初态 6 组及零偏置保持 2 组（14/14，零重试，零卡死）。严格收敛口径下 $J_{2,\min}/J_0=0.05$，$\tau_\mathrm{leak}=32.11$ ns，待机功耗代理为 0.20 档的 $1/16$。0.03、0.02 档进入慢回拉区。多初态均回到右窗静息态。零偏置保持 48 ns 的位置漂移为 0.044、0.357 nm。报告、图与中文讲解稿见 `exports/analog_lif/phase2/`。
- [ ] **Phase 3 · 模拟电导权重与 LIF 脉冲代表性演示**。根据 Phase 2 数据确定复位机制。

## 文件整理

- 历史脚本归档至 `scripts/archive/`，旧探测缓存 `scripts/.mph_probe_*.json` 已清理。
- 扫参汇总保留在 `exports/pulse_sweep/summary.csv`，逐帧扫描数据位于 `exports/pulse_sweep/sweeps/`，终验 CSV 位于 `exports/pulse_sweep/final/`。

## 低优先级可选事项

- [ ] **Step D · 对齐参考模型的多脉冲和时钟时序**。`sot1` 使用 `P1+P2+P3`，触发时刻为 `t1=2 ns`、`t2=5 ns`、`t3=11 ns`。`sot2` 使用周期脉冲 `Pclk`，设置 `t0=1 ns`、`Tclk=3 ns`、`Tp=1 ns`。将 `Study 1` 延长至 `16 ns`，按需调整 `Tp_sot2`。
- [ ] **Step E · 剩余可观测量与后处理**。主力模型已实现 `mask_mtj`（`int_mtj`）与 `xDW_dw`/`vDW_dw`（`int_dw`），剩余可选项为 `aveDom`、`intop_m1`/`intop_m2`/`intop1`、Néel 矢量 `nx/ny/nz` 及磁能分项 `Eex/Eani/EDMI/EIEC`。
- [ ] **可选 · 恢复保存监听**。恢复实时监听时，将 `scripts/archive/mph_probe.ps1` 的默认 `-TargetPath` 更新为 `_renamed.mph` 的路径。
- [ ] **可选 · 非易失零偏置保持测试**。将 $J_1$ 与 $J_2$ 置零，跟踪畴壁位置与电导态随时间的变化。
