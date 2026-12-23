# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx", "matplotlib", "pillow", "numpy"]
# ///
"""Build the editable DW–MTJ report from the presentation and export assets."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
PULSE = HERE.parent / "pulse_sweep" / "plots"
ANALOG = HERE.parent / "analog_lif" / "phase1a" / "plots"
EQ = HERE / "eq_assets"
NAVY, SLATE, CARD, BORDER = "14243C", "4A5B73", "F7F9FC", "D9E2EC"
BLUE, GREEN, ORANGE, PINK, PURPLE = "0072B2", "009E73", "C56B00", "CC3377", "7559A6"
WHITE = "FFFFFF"
I = Inches


def color(value):
    return RGBColor.from_string(value)


def style(tf, value, size, ink=NAVY, bold=False):
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = tf.margin_right = I(.04)
    tf.margin_top = tf.margin_bottom = I(.015)
    for index, line in enumerate(value.split("\n")):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.line_spacing = 1.2
        p.space_after = Pt(0)
        run = p.add_run()
        run.text = line
        run.font.name = "Segoe UI"
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color(ink)
        ea = OxmlElement("a:ea")
        ea.set("typeface", "Microsoft YaHei")
        run._r.get_or_add_rPr().append(ea)


def label(slide, value, x, y, w, h, size=16, ink=NAVY, bold=False):
    shape = slide.shapes.add_textbox(I(x), I(y), I(w), I(h))
    style(shape.text_frame, value, size, ink, bold)
    return shape


def panel(slide, x, y, w, h):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, I(x), I(y), I(w), I(h))
    shape.name = "Container | card"
    shape.fill.solid()
    shape.fill.fore_color.rgb = color(CARD)
    shape.line.color.rgb = color(BORDER)
    shape.line.width = Pt(.8)
    style(shape.text_frame, "", 16)


def card(slide, x, y, w, h, title, body, accent=BLUE):
    panel(slide, x, y, w, h)
    label(slide, title, x+.14, y+.09, w-.28, .34, 16, accent, True)
    label(slide, body, x+.14, y+.48, w-.28, h-.53, 15, SLATE)


def picture(slide, path, x, y, w, h):
    with Image.open(path) as source:
        pw, ph = source.size
    scale = min(w / pw, h / ph)
    width, height = pw * scale, ph * scale
    slide.shapes.add_picture(str(path), I(x+(w-width)/2), I(y+(h-height)/2), I(width), I(height))


def page(deck, number, tag, title):
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color(WHITE)
    label(slide, tag, .52, .23, 11.6, .27, 11, BLUE, True)
    label(slide, title, .52, .57, 12.29, .54, 25, NAVY, True)
    label(slide, f"{number:02d}", 12.34, .23, .44, .27, 11, SLATE)
    return slide


def figure(slide, folder, filename, wide, cards):
    if wide:
        picture(slide, folder / filename, .52, 1.18, 12.29, 4.72)
    else:
        picture(slide, folder / filename, .52, 1.18, 8.74, 5.91)
    for i, ((title, body), accent) in enumerate(zip(cards, (BLUE, GREEN, ORANGE))):
        if wide:
            card(slide, .52+i*4.15, 5.99, 3.99, 1.34, title, body, accent)
        else:
            card(slide, 9.39, 1.25+i*1.96, 3.42, 1.82, title, body, accent)


def table(slide, x, y, widths, row_height, rows):
    shape = slide.shapes.add_table(len(rows), len(widths), I(x), I(y),
                                   I(sum(widths)), I(row_height*len(rows)))
    grid = shape.table
    for col, width in zip(grid.columns, widths):
        col.width = I(width)
    for i, values in enumerate(rows):
        grid.rows[i].height = I(row_height)
        for j, value in enumerate(values):
            cell = grid.cell(i, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = color(NAVY if i == 0 else (CARD if i % 2 else WHITE))
            cell.margin_left = cell.margin_right = I(.11)
            cell.margin_top = cell.margin_bottom = I(.06)
            style(cell.text_frame, value, 15, WHITE if i == 0 else NAVY, i == 0)
            cell.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE


def flow(slide, steps, y, h):
    for i, (title, body) in enumerate(steps):
        x = .52 + i*4.26
        card(slide, x, y, 3.77, h, title, body, (BLUE, GREEN, PURPLE)[i])
        if i < 2:
            line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, I(x+3.83),
                                              I(y+h/2), I(x+4.20), I(y+h/2))
            line.line.color.rgb = color(SLATE)
            line.line.width = Pt(1.5)
            tip = OxmlElement("a:tailEnd")
            tip.set("type", "triangle")
            line._element.spPr.ln.append(tip)


DW = [
    ("梯度权重 w", r"w=(\partial_x m_{1Z})^2", "平方梯度突出畴壁过渡区。"),
    ("畴壁中心 xDW_dw", r"x_{\rm DW}=I_{\rm DW}[xw]/I_{\rm DW}[w]", "沿 Edge 3 计算位置的加权平均。"),
    ("Thiele 投影速度 vDW_dw", r"v_{\rm DW}=-I_{\rm DW}[(\partial_t m_{1Z})(\partial_x m_{1Z})]/I_{\rm DW}[w]", "将磁化演化投影到沿 x 平移的模式。"),
    ("双层偏斜 cant_dw", r"c_{\rm DW}=I_{\rm DW}[(m_{1Z}+m_{2Z})w]/I_{\rm DW}[w]", "理想反向 SAF 的加权净 z 分量为零。"),
    ("收敛时间 t_settle", r"t_{\rm settle}=t_*-t_{\rm pre}", "合格后缀首帧减去 0.2 ns 预弛豫。"),
]
MTJ = [
    ("窗口掩模与面积平均", r"M=\mathbf{1}_{[385,415]\,\mathrm{nm}},\quad \bar m_z=I_{\rm MTJ}[M m_{1Z}]/I_{\rm MTJ}[M]", "在 Boundary 4 提取 385–415 nm 顶面。"),
    ("平行与反平行比例", r"f_P=(1+\bar m_z)/2,\quad f_{\rm AP}=1-f_P", "参考层沿 +z，主力 fP 为 0.12254–0.87852。"),
    ("电导线性，电阻呈倒数曲率", r"G_{\rm norm}=f_P+0.4f_{\rm AP},\quad R_{\rm norm}=1/G_{\rm norm}", "并联电导相加，标称 TMR 为 150%。"),
    ("实际开关 TMR", r"\mathrm{TMR}_{\rm sw}=R_{\rm high}/R_{\rm low}-1=95.79\%", "高低阻取自十周期轨迹的端点标定。"),
    ("器件标定 gdev / rdev", r"g_{\rm dev}=\frac{f_P-f_{\min}}{f_{\max}-f_{\min}},\quad r_{\rm dev}=\frac{R_{\rm sw}-1}{\mathrm{TMR}_{\rm sw}}", "分别将实际电导和电阻行程映射至 0–1。"),
]


def equations(slide, key, entries, notes):
    for i, (title, formula, body) in enumerate(entries):
        y = 1.23+i*1.17
        panel(slide, .52, y, 12.29, 1.06)
        label(slide, title, .69, y+.13, 3.12, .38, 16, BLUE, True)
        label(slide, body, 8.78, y+.13, 3.81, .76, 15, SLATE)
        asset = EQ / f"{key}_{i+1}.png"
        canvas = plt.figure(figsize=(6, 1.1))
        glyph = canvas.text(0, .48, f"${formula}$", fontsize=19, color="#"+NAVY)
        canvas.canvas.draw()
        extent = glyph.get_window_extent().transformed(canvas.dpi_scale_trans.inverted())
        canvas.savefig(asset, dpi=400, transparent=True, bbox_inches=extent.padded(.055))
        plt.close(canvas)
        picture(slide, asset, 3.86, y+.12, 4.80, .80)
    slide.notes_slide.notes_text_frame.text = notes


def main():
    EQ.mkdir(exist_ok=True)
    review = (HERE / "formulas_review_zh.md").read_text(encoding="utf-8-sig")
    dw_notes = review.split("## 1.", 1)[1].split("## 2.", 1)[0]
    mtj_notes = review.split("## 2.", 1)[1].split("## 3.", 1)[0]
    deck = Presentation()
    deck.slide_width, deck.slide_height = I(13.333), I(7.5)
    slide = page(deck, 1, "DW–MTJ  /  PROGRESS REPORT", "局部 SOT 驱动 SAF 畴壁")
    label(slide, "十周期高速切换与高线性模拟电导均已验证", .52, 1.42, 12.29, .66, 25, SLATE)
    for x, value, title, detail, accent in [
        (.52, "357.1 MHz", "十周期全通过", "Tp = 1.35 ns，Tgap = 0.05 ns", BLUE),
        (6.77, "R² = 0.9925", "40 nm SOT 窗的 gdev 拟合", "J₂/J₀ = 0.20，r = 0.75–1.25", GREEN),
    ]:
        panel(slide, x, 2.78, 6.04, 2.74)
        label(slide, value, x+.25, 3.10, 5.54, .69, 32, accent, True)
        label(slide, title, x+.25, 3.96, 5.54, .40, 17, NAVY, True)
        label(slide, detail, x+.25, 4.54, 5.54, .44, 16, SLATE)

    slide = page(deck, 2, "OVERVIEW", "同一套变量串联驱动、畴壁运动与 MTJ 读出")
    flow(slide, [
        ("固定基线", "SAF 双层与双 SOT 窗\n窗心 380 / 420 nm\nMTJ 顶面 385–415 nm"),
        ("控制输入", "脉冲模式  Tp、Tgap、N\n模拟模式  J₁、J₂、Lₛₒₜ"),
        ("观测输出", "动力学  xDW、vDW、cant\n读出  mzAvg、fP、G、R"),
    ], 2.03, 2.15)
    card(slide, .52, 4.89, 12.29, 1.38, "议程",
         "观测量与机制基线　→　高速脉冲验证　→　模拟电导线性化与 LIF 路线", PURPLE)

    slide = page(deck, 3, "FORMULAS  /  01", "梯度加权定位畴壁，Thiele 投影捕捉瞬态速度")
    equations(slide, "dw", DW, dw_notes.strip())
    slide = page(deck, 4, "FORMULAS  /  02", "并联电导随平行比例线性变化")
    equations(slide, "mtj", MTJ, mtj_notes.strip())

    slide = page(deck, 5, "EVALUATION", "四项门槛验证高速切换，收敛与拟合量化模拟稳态")
    table(slide, .52, 1.57, [1.71, 2.63, 2.25], .71, [
        ("十周期判据", "通过门槛", "主力实测"),
        ("c1 关断残速", "< 5 m/s", "3.64 m/s"),
        ("c2 落点误差", "≤ 3 nm", "1.13 nm"),
        ("c3 最差读出", "≤ −0.65 / ≥ +0.65", "−0.679 / +0.682"),
        ("c4 同态跨度", "< 1.5 nm / < 0.03", "0.57 nm / 0.0154"),
    ])
    card(slide, 7.33, 1.57, 5.48, 1.98, "Phase 1A · 1 ns 尾窗",
         "A 类：峰值速度与位移跨度均 < 0.05（m/s、nm），且速度双符号。\nB 类：两项均 < 0.02。", GREEN)
    card(slide, 7.33, 3.75, 5.48, 1.88, "Phase 1A · 稳态线性度",
         "带截距 OLS 的 R² 衡量整体拟合。\nINL（%FS）为最大绝对残差除以输出跨度。", PURPLE)

    slide = page(deck, 6, "MECHANISM", "全局平移、单窗钉扎和双窗往返依次验证")
    flow(slide, [
        ("STEP A  全局 y-SOT", "4 × 10¹¹ A/m²\n畴壁持续平移。"),
        ("STEP B  单窗口钉扎", "380 nm 局部 x-SOT 窗\n2 × 10¹² A/m² 吸引并钉扎畴壁。"),
        ("STEP C  双窗口往返", "380 / 420 nm 双窗交替驱动。\n420.00 → 377.79 → 422.58 nm"),
    ], 2.18, 2.24)
    label(slide, "Step C 的后两处坐标取自两次脉冲关断时刻。", .52, 5.02, 12.29, .50, 16, SLATE)

    slide = page(deck, 7, "PULSE  /  TIMING SWEEP", "1.35 ns 脉冲与 50 ps 间隙通过高速筛选")
    figure(slide, PULSE, "pulse_fig1_timing_sweep_criteria.png", True, [
        ("短脉冲触及残速门槛", "0.6 ns 间隙下，1.2 / 1.3 ns 两点的残速为 6.92 / 5.02 m/s。"),
        ("三周期残速 1.64 m/s", "优选工况的关断残速低于 5 m/s 门槛。"),
        ("周期 2.8 ns", "T = 2(Tp + Tgap)，对应 357.1 MHz。"),
    ])
    slide = page(deck, 8, "PULSE  /  PRODUCTION", "357.1 MHz 主力模型连续十周期通过")
    figure(slide, PULSE, "pulse_fig2_10cyc_highspeed_verification.png", False, [
        ("十周期相位重合", "0–29 ns，共 581 帧。相位折叠后轨迹紧密重合。"),
        ("关断与落点", "残速 3.64 m/s，误差 1.13 nm。最差读出 −0.679 / +0.682。"),
        ("TMRsw = 95.79%", "同态位置跨度 0.57 nm，磁化跨度 0.0154。"),
    ])

    slide = page(deck, 9, "PHASE 0  /  PHASE 1A", "轻量基模支撑 63 点独立模拟扫参")
    card(slide, .52, 1.49, 5.22, 1.48, "主力模型 · 只读基线",
         "保留 581 帧。tbl1 含 Gnorm、Gsw 与 gdev。")
    card(slide, .52, 3.15, 5.22, 1.49, "轻量独立基模 · 1.97 MB",
         "保留物理与变量设置，求解结果及报表为空。", GREEN)
    card(slide, .52, 4.82, 5.22, 1.49, "60 点收敛，3 点到达时间上限",
         "逐点比较平衡位置、电导和收敛时间。", PURPLE)
    table(slide, 5.98, 1.49, [2.04, 2.57, 2.22], .58, [
        ("SOT 窗宽", "J₂/J₀", "点数"), ("30 nm", "0.40", "12"),
        ("30 nm", "0.20", "18"), ("30 nm", "0.10", "12"),
        ("30 nm", "0.05", "5"), ("40 nm", "0.20", "14"),
        ("45 / 50 nm", "0.20", "1 / 1"), ("合计", " ", "63"),
    ])

    results = [
        ("30 nm 双窗形成中心势垒，40 nm 双窗合并势阱",
         "fig1_window_and_potential.png", True, [
             ("30 nm 双阱", "两窗间在 x ≈ 400 nm 形成中心势垒。"),
             ("40 nm 合并势阱", "等驱动平衡位置为 400.008 nm。"),
             ("MTJ 保持 30 nm", "读出窗固定在 385–415 nm。势能图展示机制。")]),
        ("电流比触发双阱跃迁，低偏置维持右阱钉扎",
         "fig2_multi_j2_equilibrium_and_linearity.png", False, [
             ("0.20 档跃迁 18.455 nm", "r 从 1.00 到 1.05 时，408.096 nm 跳至 389.641 nm。"),
             ("0.05 档钉扎在右阱", "r = 1.05 时，低偏置稳在 406.695 nm；0.20 / 0.40 档落入左阱。"),
             ("30 nm 核心区 R² = 0.8157", "0.20 档、r = 0.75–1.25，gdev INL 为 30.32%FS。")]),
        ("30 nm 跨势垒再加速，40 nm 平滑减速",
         "fig3_phase_portrait_v_vs_x.png", True, [
             ("30 nm · 接近势垒", "跨阱轨迹接近中心时先减速。"),
             ("30 nm · 跨垒后", "畴壁再加速，进入左阱后减速趋稳。"),
             ("40 nm · 跨中心", "畴壁总体平滑减速至平衡。")]),
        ("临界减速随电流档变化，瞬态复核偏差为 0.027 nm",
         "fig4_critical_slowing_down_tsettle.png", True, [
             ("临界减速峰 69.5 ns", "30 nm 窗，J₂/J₀ = 0.20，r = 1.05。"),
             ("低偏置触及时间上限", "0.10 档达 150 ns，0.05 档达 240 ns。空心符号标记上限。"),
             ("rtol = 1e−4 复核", "多 1 ns 预弛豫且同驱动 23.8 ns，位置差仅 −0.027 nm。")]),
        ("Route B 以窗内线性瞬态估算短脉冲时长",
         "fig5_transient_linear_window.png", False, [
             ("30 nm · r = 1.50", "窗内 1.1–8.3 ns。gdev 拟合 R² = 0.9897。"),
             ("30 nm · r = 2.00", "窗内 0.8–3.7 ns。gdev 拟合 R² = 0.9939。"),
             ("40 nm · 窗内趋稳", "40 nm 轨迹在读出窗内趋稳。短脉冲后回拉待测。")]),
        ("SOT 窗加宽至 40 nm，打开高线性电导区",
         "fig6_geometry_before_vs_after.png", False, [
             ("目标段 R² = 0.9925", "J₂/J₀ = 0.20，r = 0.75–1.25，INL = 5.23%FS。"),
             ("等驱动收敛 19.2 ns", "30 nm 窗为 33.4 ns。40 nm 窗平衡于 400.008 nm。"),
             ("固定 MTJ 几何", "MTJ 保持 30 nm，读出映射沿用同一标定。")]),
    ]
    for number, (title, filename, wide, cards) in enumerate(results, 10):
        figure(page(deck, number, "PHASE 1A  /  ANALOG", title), ANALOG, filename, wide, cards)

    slide = page(deck, 16, "STAGE CONCLUSIONS", "高速切换与模拟电导各自建立验证基线")
    card(slide, .52, 1.65, 6.04, 2.17, "数字基线 · 357.1 MHz",
         "主力模型十周期 c1–c4 全部通过。\n实际开关 TMR = 95.79%。")
    card(slide, 6.77, 1.65, 6.04, 2.17, "模拟基线 · 40 nm SOT 窗",
         "独立平衡点在目标区间达到 R² = 0.9925。\n最大拟合偏差为 5.23%FS。", GREEN)
    card(slide, .52, 4.06, 6.04, 1.73, "已验证范围",
         "十周期脉冲序列、独立直流平衡点和窗内瞬态。")
    card(slide, 6.77, 4.06, 6.04, 1.73, "待验证范围",
         "双向历史依赖、关断回拉、模拟权重及 LIF 触发。", ORANGE)

    slide = page(deck, 17, "ROADMAP", "先测双向回线，再量化回拉，最后演示 LIF")
    flow(slide, [
        ("PHASE 1B  双向回线", "40 nm、J₂/J₀ = 0.20。\n扫描 r = 0.75–1.25，中心加密，比较左右初态。"),
        ("PHASE 2  泄漏与回拉", "关断 J₁ 后测量 τleak。\n定位最小有效 J₂ 与待机偏置。"),
        ("PHASE 3  模拟权重与 LIF", "据回拉结果选定复位机制。\n演示模拟权重与代表性 LIF 脉冲。"),
    ], 2.03, 2.67)
    deck.save(HERE / "DW_MTJ_Progress_Report.pptx")


if __name__ == "__main__":
    main()
