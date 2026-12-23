# LSOT-DW-MTJ-Neural-Computing

围绕局部SOT（LSOT）驱动SAF Néel畴壁MTJ（DW-MTJ）器件的神经形态计算研究归档。

本仓库仅保留“研究脉络、模型代码、分析脚本与最终图表”，用于沉淀思想与方向；大型`.mph`模型、原始逐帧CSV、`staging/`、`results/`中间产物、虚拟环境与缓存均保留在本地。

## 目录结构

- `mumax3/`：基于MuMax3的SAF-DWMTJ-LIF仿真代码、参数配置、物理量映射文档、参考脚本及最终静态图/代表性动图。
  - `sim/`：基线模型与LIF神经元脚本（`gap10nm`基准、`gap12nm`对照）。
  - `analysis/`：MTJ读出、对比图及势阱动图渲染脚本。
  - `config/`、`docs/`：已核对参数与COMSOL→MuMax3映射说明。
  - `references/lingchen_mumax3/`：学长基准脚本、后处理代码与参考图表。
  - `figures/`：定稿静态对比图（PNG/PDF）与代表性动图（`v5a`、`v5b`、`gap12nm`）。
- `comsol/`：基于COMSOL 6.4的微磁学建模、扫参脚本、分析讨论提纲、最终图表及阶段汇报PPT。
  - `scripts/`：COMSOL Java建模与扫参脚本、队列控制脚本及会话辅助工具（`archive/`保留历史构建脚本）。
  - `exports/pulse_sweep/`：脉宽与间隔扫参绘图脚本及最终对比图。
  - `exports/analog_lif/`：`phase1a`、`phase1b`、`phase2`的分析绘图脚本、中文讨论提纲与最终图表。
  - `exports/presentation/`：阶段汇报PPT（`DW_MTJ_Progress_Report.pptx`）、生成脚本、大纲与公式核对。

## 本地保留未上传内容

- COMSOL模型二进制文件（`*.mph`）及临时目录（`.comsol_tmp/`）
- MuMax3原始输出（`results/`、`staging/`、`*.ovf`、`*.out/`）
- 逐帧原始CSV、`run_state.json`与大体积过程日志JSON
- Python虚拟环境（`.venv/`）、`__pycache__/`、`.codegraph/`、`.projectmem/`运行日志
- 过程版动图、归档旧图及PPT预览/公式碎片图
