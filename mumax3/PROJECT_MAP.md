# 项目地图

Stage 0 基线为 800 × 5 nm SAF 条带，网格为 400 × 5 × 2，单元为 2 × 1 × 1 nm。两层 Néel 畴壁初始共位于 420 nm。底层 mm2 的两个 30 nm SOT 窗位于 365–395 nm 和 405–435 nm，顶层 mm1 的 MTJ 窗为 380–420 nm。COMSOL 对照使用 385–415 nm MTJ 窗，40 nm SOT 窗在 r = J1/J2 = 1 时给出 400.008 nm 平衡位置。

- `config/` 保存已核对参数及基准结果。
- `docs/` 说明 COMSOL 与 MuMax3 的物理量映射。
- `sim/common/` 保存仿真骨架。`sim/lif_neuron/`（含 10 nm 基准 `saf_dwmtj_gap10nm_ref.mx3` 与 12 nm 对照 `saf_dwmtj_gap12nm.mx3`）和 `sim/analog_sot/` 对应两条主线。
- `analysis/` 提供 MTJ 读出（`readout.py`）和对比图/4 联势阱动图渲染（`plot_lif_suite.py`）。`results/`（含 `runs/` 与 `comparisons/`）保存本地仿真输出。
- `scripts/rog_mumax.ps1` 管理 ROG 上的 MuMax3 环境和文件同步。
- `references/lingchen_mumax3/` 归档凌晨学长的 MuMax3 脚本、后处理程序、基准图和动画。
- `legacy/comsol_exports/` 提供基准数据。`legacy/comsol_scripts/` 提供源脚本。`legacy/comsol_projectmem/` 提供 `summary.md` 和 `events.jsonl` 的只读入口。完整路径见 [索引](legacy/LEGACY_INDEX.json)。
- [plan.md](plan.md) 记录里程碑。

在根目录运行 `python analysis/readout.py` 或 `uv run analysis/readout.py`。
