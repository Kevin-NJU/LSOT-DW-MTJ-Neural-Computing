# Micromagnetics

COMSOL 微磁学仿真项目工作目录。

- `models/templates/`：存放可复用的 COMSOL 模型模板（.mph）。
- `models/runs/`：存放各次仿真的模型副本和运行记录。
- `scripts/`：活动脚本为 `SweepPulseTiming.java`、`RunStage3Final10Cyc.java` 和 `comsol_session.ps1`。
- `scripts/archive/`：历史批处理与辅助脚本。旧探测缓存 `scripts/.mph_probe_*.json` 已清理。
- `exports/`：存放导出的数据、图像和报告。
- `exports/pulse_sweep/`：`summary.csv` 为扫参汇总，`sweeps/` 存放逐帧扫描数据，`final/` 存放两组 10 周期终验数据。
