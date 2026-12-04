"""
影院座位智能匹配器
根据身高、体重、腰围、视力等身体数据，推荐最优观影座位。
"""

import gradio as gr
import plotly.graph_objects as go
from dataclasses import dataclass


# ---------- 数据结构 ----------

@dataclass
class BodyProfile:
    height: float        # 身高 cm
    weight: float        # 体重 kg
    waist: float         # 腰围 cm
    vision: float        # 近视度数，0=正常
    leg_length: float    # 腿长 cm
    sensitive: bool      # 怕吵/易晕
    with_kids: bool      # 带小孩


@dataclass
class CinemaHall:
    name: str
    rows: int
    cols: int
    screen_distance: float
    is_3d: bool = False


# ---------- 核心算法 ----------

def calc_bmi(weight: float, height: float) -> float:
    h = height / 100
    return round(weight / (h * h), 1)


def seat_width_needed(bmi: float, waist: float) -> float:
    base = 48
    if bmi >= 30 or waist >= 100:
        return base * 1.4
    elif bmi >= 26 or waist >= 90:
        return base * 1.2
    elif bmi < 18.5:
        return base * 0.9
    return base


def ideal_row(hall: CinemaHall, height: float, vision: float, sensitive: bool) -> int:
    total = hall.rows
    base_row = int(total * 0.6)
    vision_offset = -int(vision / 300) if vision > 0 else 0
    height_offset = 0
    if height >= 185:
        height_offset = 2
    elif height >= 175:
        height_offset = 1
    elif height < 165:
        height_offset = -1
    sensitive_offset = 1 if sensitive else 0
    row = base_row + vision_offset + height_offset + sensitive_offset
    return max(1, min(total, row))


def ideal_col(hall: CinemaHall, seat_need: float, with_kids: bool) -> int:
    center = hall.cols // 2 + 1
    if seat_need > 60:
        return 1 if center > hall.cols / 2 else hall.cols
    if with_kids:
        return 1
    return center


def match_seat(profile: BodyProfile, hall: CinemaHall) -> dict:
    bmi = calc_bmi(profile.weight, profile.height)
    seat_need = seat_width_needed(bmi, profile.waist)
    row = ideal_row(hall, profile.height, profile.vision, profile.sensitive)
    col = ideal_col(hall, seat_need, profile.with_kids)

    reasons = []
    if profile.vision > 300:
        reasons.append(f"近视 {profile.vision} 度，建议靠前以保证清晰度")
    if profile.height >= 180:
        reasons.append(f"身高 {profile.height}cm，后排避免长时间仰头")
    if bmi >= 26:
        reasons.append(f"BMI {bmi}，已为你分配更宽裕的座位")
    if profile.sensitive:
        reasons.append("对声音敏感，已避开音响直射区")
    if profile.with_kids:
        reasons.append("带小孩出行，已选择靠过道位置方便进出")
    if not reasons:
        reasons.append("身体数据均衡，推荐经典黄金观影位")

    return {
        "hall": hall.name,
        "seat": f"{row}排{col}座",
        "row": row,
        "col": col,
        "bmi": bmi,
        "seat_width": round(seat_need, 1),
        "reasons": reasons,
    }


# ---------- 座位图绘制 ----------

def draw_seat_map(hall: CinemaHall, result: dict) -> go.Figure:
    fig = go.Figure()
    rec_row, rec_col = result["row"], result["col"]

    fig.add_trace(go.Scatter(
        x=[1, hall.cols], y=[0, 0],
        mode="lines",
        line=dict(color="#333", width=6),
        name="银幕",
        hoverinfo="skip"
    ))
    fig.add_annotation(x=hall.cols/2, y=-0.8, text="🎬 银幕", showarrow=False, font=dict(size=14))

    for r in range(1, hall.rows + 1):
        for c in range(1, hall.cols + 1):
            is_rec = (r == rec_row and c == rec_col)
            is_near = (abs(r - rec_row) <= 1 and abs(c - rec_col) <= 1) and not is_rec
            color = "#ff4d4f" if is_rec else ("#91caff" if is_near else "#d9d9d9")
            size = 28 if is_rec else 18

            fig.add_trace(go.Scatter(
                x=[c], y=[r],
                mode="markers",
                marker=dict(size=size, color=color, symbol="square"),
                name=f"{r}排{c}座",
                hoverinfo="skip",
                showlegend=False
            ))

            if is_rec:
                fig.add_annotation(x=c, y=r, text="★", showarrow=False,
                                   font=dict(size=12, color="white"))

    fig.update_layout(
        title=f"{hall.name} — 推荐：{rec_row}排{rec_col}座",
        xaxis=dict(title="列", range=[0, hall.cols+1], showgrid=False),
        yaxis=dict(title="排", range=[0, hall.rows+1], autorange="reversed", showgrid=False),
        height=500,
        template="plotly_white",
        showlegend=False
    )
    return fig


# ---------- 预置影厅 ----------

HALLS = [
    CinemaHall("小厅（100座）", rows=8, cols=12, screen_distance=8),
    CinemaHall("中厅（200座）", rows=12, cols=16, screen_distance=12),
    CinemaHall("大厅（350座）", rows=16, cols=22, screen_distance=18),
    CinemaHall("IMAX厅", rows=18, cols=26, screen_distance=22, is_3d=True),
]


# ---------- 预测函数 ----------

def predict(height, weight, waist, vision, leg, sensitive, with_kids, hall_name):
    profile = BodyProfile(
        height=height, weight=weight, waist=waist, vision=vision,
        leg_length=leg if leg else height * 0.53,
        sensitive=sensitive, with_kids=with_kids,
    )
    hall = next(h for h in HALLS if h.name == hall_name)
    result = match_seat(profile, hall)

    report = f"""### 🎬 推荐座位：**{result['seat']}**

| 项目 | 数值 |
|---|---|
| 影厅 | {result['hall']} |
| BMI | {result['bmi']} |
| 建议座位宽度 | {result['seat_width']} cm |

**推荐理由：**
""" + "\n".join(f"- {r}" for r in result["reasons"])

    fig = draw_seat_map(hall, result)
    return report, result["seat"], fig


# ---------- Gradio 界面 ----------

with gr.Blocks(title="影院座位智能匹配器", theme=gr.themes.Soft()) as demo:
    gr.Markdown("# 🎬 影院座位智能匹配器\n输入身体数据，AI 为你推荐最适合的观影座位。")

    with gr.Row():
        with gr.Column():
            height = gr.Slider(140, 210, value=175, label="身高 (cm)")
            weight = gr.Slider(40, 150, value=70, label="体重 (kg)")
            waist = gr.Slider(60, 130, value=80, label="腰围 (cm)")
            vision = gr.Slider(0, 1000, value=0, step=50, label="近视度数（0=正常）")
            leg = gr.Slider(70, 120, value=93, label="腿长 (cm，可留空估算)")
            sensitive = gr.Checkbox(label="怕吵 / 易晕")
            with_kids = gr.Checkbox(label="带小孩")
            hall = gr.Dropdown([h.name for h in HALLS], value="中厅（200座）", label="影厅类型")
            btn = gr.Button("开始匹配", variant="primary")

        with gr.Column():
            output = gr.Markdown()
            seat_box = gr.Textbox(label="座位号", interactive=False)
            seat_map = gr.Plot(label="座位分布图")

    btn.click(
        predict,
        inputs=[height, weight, waist, vision, leg, sensitive, with_kids, hall],
        outputs=[output, seat_box, seat_map],
    )

if __name__ == "__main__":
    demo.launch()
