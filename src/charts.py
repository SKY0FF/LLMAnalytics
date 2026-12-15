import pandas as pd
import plotly.graph_objects as go


def create_shift_chart(chart_data: pd.DataFrame):
    """График 1: План/Факт по сменам (столбчатая диаграмма)."""
    if chart_data is None or chart_data.empty:
        return None

    # копия датафрейма чтобы не менять исходный
    df = chart_data.copy()
    # формат даты 2026-12-12 в 12.12.2026
    df["date_str"] = pd.to_datetime(df["date"]).dt.strftime("%d.%m.%Y")
    df["label"] = df["date_str"] + " Смена " + df["shift"].astype(str)

    fig = go.Figure()

    # столбцы для плана
    fig.add_trace(
        go.Bar(x=df["label"], y=df["plan"], name="План", marker_color="lightgrey")
    )

    # столбцы для факта
    fig.add_trace(
        go.Bar(x=df["label"], y=df["output"], name="Факт", marker_color="steelblue")
    )

    fig.update_layout(
        title="План / Факт по сменам",
        barmode="group",  # столбцы рядом друг с другом
        xaxis_title="Смена",
        yaxis_title="Выпуск (шт)",
        template="plotly_white",
    )
    return fig


def create_hourly_chart(hourly_data: pd.DataFrame, section_filter=None):
    """График 2: Выпуск по часам с линией плана и маркерами простоев."""
    if hourly_data is None or hourly_data.empty:
        return None

    df = hourly_data.copy()
    # фильтрация по участку если передан
    if section_filter and "section" in df.columns:
        df = df[df["section"] == section_filter]
    if df.empty:
        return None

    # создание временной метки
    df["date_str"] = pd.to_datetime(df["date"]).dt.strftime("%d.%m")
    df["time_label"] = (
        df["date_str"]
        + " См."
        + df["shift"].astype(str)
        + " Ч."
        + df["hour"].astype(str)
    )

    fig = go.Figure()

    # 1 линия плана (серая пунктирная)
    fig.add_trace(
        go.Scatter(
            x=df["time_label"],
            y=df["plan"],
            mode="lines",
            name="План",
            line=dict(color="grey", width=1, dash="dash"),
        )
    )

    # 2 линия факта (синяя)
    fig.add_trace(
        go.Scatter(
            x=df["time_label"],
            y=df["output"],
            mode="lines+markers",
            name="Факт",
            line=dict(color="steelblue", width=2),
        )
    )

    # 3 маркеры простоев (красные точки)
    downtimes = df[df["downtime_min"] > 0]
    if not downtimes.empty:
        fig.add_trace(
            go.Scatter(
                x=downtimes["time_label"],
                y=downtimes["output"],
                mode="markers",
                name="Простой",
                marker=dict(color="red", size=10, symbol="x"),
                text=downtimes["downtime_min"].apply(lambda m: f"Простой: {m} мин"),
                hoverinfo="text",
            )
        )

    fig.update_layout(
        title="Динамика выпуска по часам (с отметками простоев)",
        xaxis_title="Время",
        yaxis_title="Выпуск (шт)",
        template="plotly_white",
        xaxis=dict(showticklabels=False),
    )
    return fig