# 项目地图

## 项目目标

在 COMSOL 6.4 英文界面中，以 `Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph` 为工作模型，逐步复现参考模型 `Neel_xSOT_pinning_motion_mesh_fixed_DWMTJ_same_Time.mph` 的双子晶格 SAF Néel 畴壁（DW）、局部 x-SOT 钉扎与运动，以及 DW-MTJ 读出。本文供后续维护和复现仿真的人员交接使用。

## 关键文件

- 工作模型 `models/templates/Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph`（1,123.019145 MB，即 1070.99451541900634765625 MiB）。已按 `Tp=1.35[ns]`、`Tgap=0.05[ns]` 求解 `0..29.0 ns`（`10` 周期，`T=2.8 ns`，输出步长 `0.05 ns`，共 581 帧，`maxstep=0.05 ns`，`rtol=1e-3`）。
- `models/runs/Local-SOT-DWMTJ_analog_lif_base.mph`（1.965572 MB，即 1.874515533447265625 MiB）是模拟电导线性度和 LIF 扫参的无解数据轻量基模。保留几何、网格和读出定义。
- `scripts/archive/AddMtjConductanceAndLiteBase.java` 添加 MTJ 电导读出，验证并保存主力模型与轻量基模。
- 只读参考 `models/templates/Neel_xSOT_pinning_motion_mesh_fixed_DWMTJ_same_Time.mph`（7.08 MB）。含 35 个参数、12 个变量组和 6 个耦合算子，物理场标签为 `mm`/`mm2`，仿真至 `16 ns`。
- 归档目录 `models/templates/Other/`。包含改名前的 `Local-SOT-DWMTJ-Kevin(cover Lingchen).mph`、`AF-Block.mph` 和 `DW-1D.mph`。
- `scripts/archive/mph_probe.ps1` 使用原生 PowerShell 5.1 和 `FileShare.ReadWrite`，监听 `.mph` 保存并探测差异。默认路径仍指向改名前的模型。重新启用时传入 `-TargetPath "models\templates\Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph"`。
- `scripts/archive/StandardizeMph.java` 使用 COMSOL 6.4 Java API 批量重命名参数、变量与节点标签，并验证数值等价性。
- `scripts/archive/AddLocalSot2.java` 使用同一 API 添加 Step C 的双窗口（`par8`、`var7`、`pg5`），并求解 `0..3.2 ns`。
- `scripts/comsol_session.ps1` 用于查询、快照、关闭和恢复 COMSOL GUI 会话，支持通过桌面会话桥接远程执行。
- `scripts/archive/start_comsol_bridge.cmd`（桌面会话桥接启动脚本）。
- `scripts/archive/AddMtjParams.java` 用于写入 Step 1 MTJ 读出参数组 `par9`。
- `scripts/archive/AddMtjIntegral.java` 用于写入 Step 2 顶面积分算子 `intop1` (`int_mtj`)、变量组 `var8` 与全局计算 `gev1`/`tbl1`。
- `scripts/archive/RunMtj10Cycles.java` 用于配置 MTJ AP/P 与归一化阻态（`par9`/`var8`）、10 周期双窗脉冲（`par7`/`par8`/`var6`/`var7`），求解 `0..33.0 ns`（331 帧）并校准极限开关比 `TMRsw_mtj`。
- `scripts/archive/AddDwTracking.java` 用于添加 Edge 3 线积分 `intop2` (`int_dw`)、梯度加权中心与投影速度 `var9`（`xDW_dw`/`vDW_dw`）及 `gev2`/`tbl2`（`Update Solution` 刷新）。
- `scripts/SweepPulseTiming.java` 用于只读加载模型并单变量扫描脉宽 `Tp` / 间隔 `Tgap`，导出时间序列至 `exports/pulse_sweep/sweeps/`，并更新 `exports/pulse_sweep/summary.csv`。
- `scripts/RunStage3Final10Cyc.java` 用于写入选定脉冲时序（当前为 `Tp=1.35[ns]`、`Tgap=0.05[ns]`、`N=10`）、求解 `0..29.0 ns`、重校准 `fPmin_mtj`/`fPmax_mtj`/`TMRsw_mtj` 并刷新 `tbl1`/`tbl2`。
- 扫参数据 `exports/pulse_sweep/`。含单变量对比汇总 `summary.csv`、`sweeps/` 中各组逐帧 CSV，以及终验 10 周期全量数据 `final/final_Tp1.4_Tgap0.2_N10.csv`、`final/final_Tp1.35_Tgap0.05_N10.csv`。
- 历史脚本位于 `scripts/archive/`。旧探测缓存 `scripts/.mph_probe_ref.json` 和 `scripts/.mph_probe_state.json` 已清理。
- `scripts/SweepAnalogDc.java` 用于独立点双电流 DC 扫描和 MTJ/DW 时序导出。
- `scripts/SweepAnalogDcAdaptive.java` 分段延长 DC 求解，检查尾窗速度和位置跨度，记录收敛或时间上限。
- `scripts/run_phase1a_longplan.py` 组织多档偏置和 SOT 窗宽探查，维护扫描队列、运行状态和分组汇总。
- `exports/analog_lif/phase1a/` 保存各档与窗宽的原始端点、逐帧轨迹及复核数据。Wave 4 汇总见 `summary_multi_j2.csv`、`phase1a_full_report.json`、`plots/plot_manifest.json` 和 `discussion_guide_zh.md`。以 `uv run exports/analog_lif/phase1a/plot_phase1a_report.py` 重生成报表与六张图。

## 命名规范

依据 `projectmem` 事件 `evt_b81a08bf05a94ec6b6f4`。

- 参数和变量采用 `<qty>_<mod>`。几何尺寸固定用 `LX`、`LY`、`LZ`，上下层后缀用 `_1`、`_2`，吸收阻尼模块用 `abl`，SOT 通道用 `gsot`、`sot1`、`sot2`。
- 向量分量用大写 `X/Y/Z`，如 `sigX_sot1`、`tauX_sot1`，与 COMSOL 的 `m1X`、`m2X` 一致。
- 节点标签沿用 COMSOL 英文 Title Case。`SOT/DW/SAF/3D` 保持大写，`of/in/and/for` 小写，例如 `Global SOT Config`、`m of Top Layer`、`Local SOT Windows in SAF`。
- 提供给用户的每张参数表或变量表都包含 `Description` 列。

## 当前模型结构

- **Geometry (`geom1`)**。Block 尺寸为 `LX=800[nm]`、`LY=5[nm]`、`LZ=1[nm]`。
- **Mesh (`mesh1`)**。`Mapped 1` 在 Boundary 1 上划分，Edge 4 设 `numelem=2`。`Swept 1` 从 Boundary 1 扫掠至 Boundary 6，设 `numelem=500`。共 1000 个六面体，网格质量 1.00。
- **Physics**。`mm1` 求解 `m1X/m1Y/m1Z`，`mm2` 求解 `m2X/m2Y/m2Z`。材料与 DMI 参数为 `Ms=1.1e6`、`A=1.45e-11`、`K=0.3625e5`、`D=1.45e-3`、`Ditype=1`。RKKY 耦合场在两层分别为 `-He*m2` 和 `-He*m1`，其中 `He=3.62e5[A/m]`。
- **ABL 与 SOT**。`alpha = alpha_abl`，中段为 `0.06`，两端各 `250 nm` 内按抛物线升至 `1`。`mm2.tau = en_gsot*tau_gsot + en_sot1*tau_sot1 + en_sot2*tau_sot2`，对应开关为 `en_gsot=0`、`en_sot1=1`、`en_sot2=1`。
- **MTJ 与 DW 跟踪**。`intop1` (`int_mtj`，Boundary 4 顶面) 与 `var8` 计算 `mask_mtj`（`385–415 nm`）及 MTJ 读出。`tbl1` 为 581 行 × 10 列，依次为时间、`mzAvg_mtj`、`fP_mtj`、`fAP_mtj`、`Rnorm_mtj`、`Rsw_mtj`、`rdev_mtj`、`Gnorm_mtj`、`Gsw_mtj`、`gdev_mtj`。`par9` 设 `mrefZ_mtj=1`、`TMR0_mtj=1.5`、`fPmin_mtj=0.12254`、`fPmax_mtj=0.87852`、`TMRsw_mtj=95.79%`。`intop2` (`int_dw`，Edge 3) 与 `var9` 计算 `xDW_dw` 和 Thiele 投影速度 `vDW_dw`。
- **Results**。`pg1` `3D Plot Group for SAF m`，`pg2` `m of Top Layer`，`pg3` `m of Bottom Layer`，`pg4` `α Window in SAF`，`pg5` `Local SOT Windows in SAF`，`pg8` `Top Layer m1Z under MTJ Masked`（含 `mzAvg_mtj`/`p_sot`/`fP,fAP`/`Rnorm,Rsw,rdev`），`pg9` `DW Motion`（含 `xDW_dw`/`vDW_dw`）；派生值 `gev1` → `tbl1` (`MTJ Readout Table`)，`gev2` → `tbl2` (`DW Tracking Table`)。

## 操作要点

- 移植公式时按所属层映射物理场前缀。参考模型使用 `mm`/`mm2`，工作模型使用 `mm1`/`mm2`，将参考公式中的 `mm.*` 按对应层映射到 `mm1.*` 或 `mm2.*`。
- 检查已打开的 `.mph` 时始终使用 `FileShare.ReadWrite`。静默运行 `comsolcompile` 和 `comsolbatch` 写入前，先关闭 COMSOL GUI。沙箱内将 `-prefsdir`、`-tmpdir`、`-configuration` 指向工作区内的目录。
- 用户手动按 `Ctrl+S` 保存、关闭及重开 COMSOL GUI。代理在批处理写入前运行 `scripts/comsol_session.ps1 -Action Status` 确认 `ComsolUI` 已关闭（`scripts/comsol_session.ps1` 与 `scripts/archive/start_comsol_bridge.cmd` 保留为可选脚本）。仅修改参数或后处理时使用 `Update Solution`，修改物理场、几何、网格或时间步时重跑 `Compute`；验证完成后通知用户手动重开界面检查。
