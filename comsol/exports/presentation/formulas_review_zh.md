# DW–MTJ 公式审阅稿

主力标定采用 $T_p=1.35\,\mathrm{ns}$、$T_{\mathrm{gap}}=0.05\,\mathrm{ns}$、$N=10$ 的主力 CSV（0–29 ns，步长 0.05 ns，共 581 帧）。数值按全程或指定检查点统计。COMSOL 引文保留脚本原式。

## 1. 畴壁动力学观测量

Edge 3 上的线积分算子为 $I_{\mathrm{DW}}[q]=\int_{\mathrm{Edge\,3}}q\,d\ell$，COMSOL 名为 `int_dw`（`intop2`）。`var9` 定义畴壁中心和投影速度，`gev2` 计算后输出到 `tbl2`。

| 量 | 数学公式 | COMSOL 表达式 | 物理直觉、单位与标定 |
|---|---|---|---|
| 梯度平方权重 | $w=(\partial_x m_{1Z})^2$ | `dtang(m1Z,x)^2` | 均匀畴内磁化近乎恒定，梯度接近零。畴壁过渡区变化最快，平方强化这段信号，并让两种过渡方向都贡献正权重。量纲为长度$^{-2}$（SI 为 $\mathrm{m^{-2}}$），范围 $[0,\infty)$。主力 CSV 未单独导出空间权重。 |
| `xDW_dw` | $x_{\mathrm{DW}}=I_{\mathrm{DW}}[xw]/I_{\mathrm{DW}}[w]$ | `int_dw(x*dtang(m1Z,x)^2)/int_dw(dtang(m1Z,x)^2)` | 等于磁化过渡区的加权中心。只要总权重为正，结果位于积分边的 $x$ 坐标范围内。导出单位 nm，目标 380/420 nm，全程实测 377.602–422.480 nm。 |
| `vDW_dw` | $v_{\mathrm{DW}}=-I_{\mathrm{DW}}[(\partial_t m_{1Z})(\partial_x m_{1Z})]/I_{\mathrm{DW}}[w]$ | `-int_dw(d(m1Z,t)*dtang(m1Z,x))/int_dw(dtang(m1Z,x)^2)` | 把局部磁化变化投影到沿 $x$ 平移的模式，正值沿 $+x$。单位 m/s，数学上可正可负，全程实测 −90.420 至 +91.763 m/s，关断检查点最大绝对值 3.639 m/s。 |
| `cant_dw` | $c_{\mathrm{DW}}=I_{\mathrm{DW}}[(m_{1Z}+m_{2Z})w]/I_{\mathrm{DW}}[w]$ | `int_dw((m1Z+m2Z)*dtang(m1Z,x)^2)/int_dw(dtang(m1Z,x)^2)` | 理想反向 SAF 的两层 $z$ 分量相消，结果为 0。该量读出畴壁处有方向的净 $z$ 残量，可反映两层反对称性破缺。无量纲，理论 $[-2,2]$。同工况十周期 sweep 的间隙末端峰值绝对量为 $7.73\times10^{-4}$，典型末端量级低于 $10^{-3}$。主力 CSV 无此列。 |

投影速度来自行波近似 $m_{1Z}(x,t)\approx M(x-X(t))$，由链式法则有 $\partial_t m_{1Z}=-v_{\mathrm{DW}}\partial_x m_{1Z}$。两侧乘 $\partial_x m_{1Z}$ 后沿 Edge 3 积分，再除以 $I_{\mathrm{DW}}[w]$。畴壁发生形变时，结果仍给出最贴合平移模式的投影速度。表达式使用求解器内的时间导数，并沿边整合梯度信息，避免对相邻导出位置做有限差分时放大采样噪声。历史验证记录的中心差分 Pearson 相关系数为 **0.9919**。

### Phase 1A 尾窗判定与 `t_settle`

令 $W=[t_{\mathrm{end}}-1.0\,\mathrm{ns},t_{\mathrm{end}}]$，$V_W=\max_W|v_{\mathrm{DW}}|$，$X_W=\max_W x_{\mathrm{DW}}-\min_W x_{\mathrm{DW}}$。

- **Class A**：$V_W<0.05\,\mathrm{m/s}$、$X_W<0.05\,\mathrm{nm}$ 且 $\min_W v<0<\max_W v$。低速且位移受限的双向摆动符合在平衡位置附近徘徊。
- **Class B**：$V_W<0.02\,\mathrm{m/s}$、$X_W<0.02\,\mathrm{nm}$。更严格的速度和位移限制覆盖缓慢单向靠近平衡的情况。
- **报表时间**：$t_{\mathrm{settle}}=t_* - t_{\mathrm{pre}}$，$t_{\mathrm{pre}}=0.2\,\mathrm{ns}$。$t_*$ 为从仿真末帧向前回溯得到的最早合格样本（绝对时刻至少 1 ns）。整个后缀均须满足 $\max|v|<0.05\,\mathrm{m/s}$、位置跨度 $<0.05\,\mathrm{nm}$。这一报表算法共用于 A/B，两类身份由前述 1 ns 尾窗判定。
- **实现与数值**：`SweepAnalogDcAdaptive.java` 用 Java 的 `trailing`、`convergence`、`settle` 处理 COMSOL 的位置和速度序列。`t_settle` 是后处理量，无单一 COMSOL 表达式。单位 ns，物理上为非负。$r=1$、$J_2/J_0=0.20$ 时，30/40 nm SOT 窗分别为 33.4/19.2 ns。零驱动与到达时间上限的行留空。

## 2. MTJ 顶面读出映射链

Boundary 4 顶面用 $I_{\mathrm{MTJ}}[q]=\int_{\mathrm{Boundary\,4}}q\,dA$，对应 `int_mtj`（`intop1`）。`var8` 定义读出链，`par9` 保存窗口与标定常数，`gev1` 输出到 `tbl1`。

### 2.1 磁化转换为等效平行比例

| 量 | 数学公式 | COMSOL 表达式 | 物理直觉、单位与标定 |
|---|---|---|---|
| `mask_mtj` | $M(x)=\mathbf{1}_{[x_c-L/2,\,x_c+L/2]}(x)$ | `if((x>=xc_mtj-L_mtj/2)&&(x<=xc_mtj+L_mtj/2),1,0)` | 用 1 挑出参与读出的顶面区域。无量纲，取 $\{0,1\}$。`xc_mtj` = `400[nm]`，`L_mtj` = `30[nm]`，覆盖 385–415 nm。 |
| `mzAvg_mtj` | $\bar m_z=I_{\mathrm{MTJ}}[M m_{1Z}]/I_{\mathrm{MTJ}}[M]$ | `int_mtj(mask_mtj*m1Z)/int_mtj(mask_mtj)` | 以有效顶面积做归一化，得到窗口内上层磁化的面积平均。无量纲，理论 $[-1,1]$，主力全程 $[-0.754911,\ 0.757041]$。 |
| `fP_mtj` | $f_P=(1+m_{\mathrm{refZ}}\bar m_z)/2$ | `(1+mrefZ_mtj*mzAvg_mtj)/2` | 参考层固定 $m_{\mathrm{refZ}}=+1$（`1`）。窗口全为 $m_{1Z}=+1$ 时两层平行，$f_P=1$。全为 $-1$ 时反平行，$f_P=0$。混合磁化映射为等效平行比例。无量纲，理论 $[0,1]$，主力 $[0.122545,\ 0.878520]$。 |
| `fAP_mtj` | $f_{\mathrm{AP}}=1-f_P$ | `1-fP_mtj` | 将其余部分计入等效反平行通道。无量纲，理论 $[0,1]$，主力 $[0.121480,\ 0.877455]$。 |

### 2.2 并联电导与归一化电阻

$\mathrm{TMR}_0=(R_{\mathrm{AP}}-R_P)/R_P=1.5$（150%，COMSOL `TMR0_mtj` = `1.5`，无量纲非负）。因此 $R_{\mathrm{AP}}=(1+\mathrm{TMR}_0)R_P$，$G_{\mathrm{AP}}=G_P/(1+\mathrm{TMR}_0)=0.4G_P$。绝对电阻和电导分别用 $\Omega$、S 表示，模型输出用 $R_P$、$G_P$ 作归一化。

两类面积通道承受相同电压，各路电流相加，所以电导按份额直接相加：
$$G=f_PG_P+(1-f_P)G_{\mathrm{AP}}
 =G_{\mathrm{AP}}+(G_P-G_{\mathrm{AP}})f_P.$$
每增加同样的平行比例，电导就增加同样的量。电阻取总电导的倒数，形成 $1/(a+b f_P)$ 曲线，等量改变 $f_P$ 时电阻变化量随工作点而变。

| 量 | 数学公式 | COMSOL 表达式 | 量纲与取值 |
|---|---|---|---|
| `Gnorm_mtj` | $G/G_P=1/R_{\mathrm{norm}}=(1+f_P\mathrm{TMR}_0)/(1+\mathrm{TMR}_0)$ | `1/Rnorm_mtj` | 无量纲，理论 $[0.4,1]$，主力 $[0.473527,0.927112]$。右端分式为代数展开，脚本使用倒数写法。 |
| `Rnorm_mtj` | $R/R_P=(1+\mathrm{TMR}_0)/(1+f_P\mathrm{TMR}_0)$ | `(1+TMR0_mtj)/(1+fP_mtj*TMR0_mtj)` | 无量纲，理论 $[1,2.5]$，主力约 $[1.07862,2.11181]$，平行份额越大，阻值越低。 |

### 2.3 用器件轨迹极值标定读出

取主力 581 帧的 $f_{\min}=\min_t f_P(t)$、$f_{\max}=\max_t f_P(t)$，对应参数 `fPmin_mtj`、`fPmax_mtj`，约 0.12254、0.87852，均为无量纲且位于 $[0,1]$。以 $R_{\mathrm{low}}=R(f_{\max})$ 和 $G_{\mathrm{high}}=G(f_{\max})$ 为器件参考端，令 $R_{\mathrm{high}}=R(f_{\min})$。

| 量 | 数学公式 | COMSOL 表达式 | 物理直觉、单位与标定 |
|---|---|---|---|
| `TMRsw_mtj` | $\mathrm{TMR}_{\mathrm{sw}}=R_{\mathrm{high}}/R_{\mathrm{low}}-1=\frac{(f_{\max}-f_{\min})\mathrm{TMR}_0}{1+f_{\min}\mathrm{TMR}_0}$ | `(fPmax_mtj-fPmin_mtj)*TMR0_mtj/(1+fPmin_mtj*TMR0_mtj)` | 实际可到达的高低阻态之比减 1。无量纲，理论 $[0,1.5]$，主力 **95.78878%**。 |
| `Rsw_mtj` | $R/R_{\mathrm{low}}=\frac{1+f_{\max}\mathrm{TMR}_0}{1+f_P\mathrm{TMR}_0}$ | `(1+fPmax_mtj*TMR0_mtj)/(1+fP_mtj*TMR0_mtj)` | 用最低实际阻值作标尺。无量纲，主力 $[1,1.957888]$。 |
| `Gsw_mtj` | $G/G_{\mathrm{high}}=1/R_{\mathrm{sw}}$ | `1/Rsw_mtj` | 用最高实际电导作标尺。无量纲，主力 $[0.510754,1]$。 |
| `gdev_mtj` | $g_{\mathrm{dev}}=\frac{G-G(f_{\min})}{G(f_{\max})-G(f_{\min})}=\frac{f_P-f_{\min}}{f_{\max}-f_{\min}}$ | `(fP_mtj-fPmin_mtj)/(fPmax_mtj-fPmin_mtj)` | 以低、高电导分别为 0、1。电导斜率因子相消，状态独立于 $\mathrm{TMR}_0$。主力无量纲范围 $[0,1]$。 |
| `rdev_mtj` | $r_{\mathrm{dev}}=(R_{\mathrm{sw}}-1)/\mathrm{TMR}_{\mathrm{sw}}$ | `(Rsw_mtj-1)/TMRsw_mtj` | 以低、高电阻分别为 0、1，保留电阻倒数映射的曲率。主力无量纲范围 $[0,1]$。 |

四个归一化器件读出范围适用于标定窗口 $f_P\in[f_{\min},f_{\max}]$。其他工况超出窗口时，读出可以超出相应区间，表达式保持连续，无钳位。

## 3. 两套量化评价指标

### 3.1 十周期脉冲四判据

第 $k$ 周期的两次脉冲关断帧记为 $O_{k,1},O_{k,2}$，两次间隙末帧记为 $E_{k,1},E_{k,2}$。间隙末端的两个目标为 $x_1^*=380\,\mathrm{nm}$、$x_2^*=420\,\mathrm{nm}$。根据 `SweepPulseTiming.java` 的规则将检查点时刻取整映射到输出帧。下表的判据为 Java 字符串原式；COMSOL 只提供观测时间序列。

| 指标 | 数学公式、单位与范围 | Java 判据原式 | 物理含义与主力结果 |
|---|---|---|---|
| c1 关断残速 | $\max_{k,j}\lvert v(O_{k,j})\rvert$，非负，m/s | `maxAbsVoff < 5.0` | 衡量撤去驱动瞬间是否已制动。**3.6390 m/s**。 |
| c2 落点误差 | $\max_{k,j}\lvert x(E_{k,j})-x_j^*\rvert$，非负，nm | `maxPosErr <= 3.0` | 衡量留足间隙后与双目标的最坏偏差。**1.1303 nm**。 |
| c3 读出状态 | $\max_k\bar m_z(E_{k,1})$、$\min_k\bar m_z(E_{k,2})$，无量纲，各在 $[-1,1]$ | `worstSot1Mz <= -0.65 && worstSot2Mz >= 0.65` | 用最差负态和最差正态检查两态能否分开。**−0.678565 / +0.682434**。 |
| c4 周期重复性 | $S_q=\max_j[\max_k q(E_{k,j})-\min_k q(E_{k,j})]$，分别令 $q=x,\bar m_z$。非负，单位分别为 nm、无量纲 | `spreadX < 1.5 && spreadMz < 0.03` | 两个状态分别比较同相位落点，再取较大跨度。**0.571289 nm / 0.015370**。 |

### 3.2 Phase 1A 稳态线性度

对同一电流档、同一选定范围内的收敛样本做带截距的一元最小二乘拟合。可取 $u_i=J_{1,i}/J_2$，$y_i=g_{\mathrm{dev},i}$，$\hat y_i=\hat a+\hat b u_i$。报告脚本基于 COMSOL 导出量作拟合，两个指标均为 Python 后处理量。

| 指标 | 数学公式 | 单位、范围、解释与主力结果 |
|---|---|---|
| OLS $R^2$ | $R^2=1-\frac{\sum_i(y_i-\hat y_i)^2}{\sum_i(y_i-\bar y)^2}$ | 非恒定样本的带截距样本内拟合取 $[0,1]$，无量纲。越接近 1，直线解释的整体输出波动越多。 |
| INL | $\mathrm{INL}(\%\mathrm{FS})=\frac{\max_i\lvert y_i-\hat y_i\rvert}{\max_i y_i-\min_i y_i}\times100\%$ | 非负，单位 %FS，用本次样本输出跨度作满量程。衡量最偏离拟合直线的单点。 |

40 nm SOT 窗、$J_2/J_0=0.20$、$0.75\le J_1/J_2\le1.25$ 的 $g_{\mathrm{dev}}$ 实测 $R^2=0.9925$、INL = 5.23%FS。固定电导标定下 $G_{\mathrm{norm}}$ 和 $g_{\mathrm{dev}}$ 对 $f_P$ 都是仿射变换，因而在同一批样本上有相同的 $R^2$ 和 %FS INL。两项指标均要求样本输出具有非零跨度。

**核对来源**：[AddDwTracking.java](../../scripts/archive/AddDwTracking.java)、[AddMtjIntegral.java](../../scripts/archive/AddMtjIntegral.java)、[RunMtj10Cycles.java](../../scripts/archive/RunMtj10Cycles.java)、[AddMtjConductanceAndLiteBase.java](../../scripts/archive/AddMtjConductanceAndLiteBase.java)、[SweepPulseTiming.java](../../scripts/SweepPulseTiming.java)、[SweepAnalogDcAdaptive.java](../../scripts/SweepAnalogDcAdaptive.java)、[PROJECT_MAP.md](../../PROJECT_MAP.md)、[plan.md](../../plan.md)、[Phase 1A 绘图与拟合脚本](../analog_lif/phase1a/plot_phase1a_report.py)。
