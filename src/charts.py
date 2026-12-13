import plotly.express as px
import plotly.graph_objects as go
import pandas as pd


def create_shift_chart(chart_data):
    """
    График 1: План/Факт по сменам (столбчатая диаграмма).
    chart_data: DataFrame с колонками ['date', 'shift', 'plan', 'output']
    """
    if chart_data.empty:
        return None

    # Форматируем дату из '2026-12-12' в '12.12.2026'
    chart_data['date_str'] = pd.to_datetime(chart_data['date']).dt.strftime('%d.%m.%Y')
    chart_data['label'] = chart_data['date_str'] + ' Смена ' + chart_data['shift'].astype(str)

    fig = go.Figure()

    # Добавляем столбцы для плана
    fig.add_trace(go.Bar(
        x=chart_data['label'],
        y=chart_data['plan'],
        name='План',
        marker_color='lightgrey'
    ))

    # Добавляем столбцы для факта
    fig.add_trace(go.Bar(
        x=chart_data['label'],
        y=chart_data['output'],
        name='Факт',
        marker_color='steelblue'
    ))

    fig.update_layout(
        title="План / Факт по сменам",
        barmode='group',  # Столбцы рядом друг с другом
        xaxis_title="Смена",
        yaxis_title="Выпуск (шт)",
        template="plotly_white"
    )
    return fig


def create_hourly_chart(hourly_data, section_filter=None):
    """
    График 2: Выпуск по часам с зоной плана и маркерами простоев.
    hourly_data: DataFrame с колонками ['date', 'shift', 'hour', 'plan', 'output', 'downtime_min']
    """
    if hourly_data.empty:
        return None

    # Если выбран конкретный участок, фильтруем данные
    # (в нашей витрине hourly данные уже просуммированы по всем участкам,
    # поэтому этот фильтр больше для красоты демо)

    # Создаем временную метку (склеиваем дату и час)
    hourly_data['date_str'] = pd.to_datetime(hourly_data['date']).dt.strftime('%d.%m')
    hourly_data['time_label'] = hourly_data['date_str'] + ' См.' + hourly_data['shift'].astype(str) + ' Ч.' + \
                                hourly_data['hour'].astype(str)

    fig = go.Figure()

    # 1. Линия плана (серая пунктирная)
    fig.add_trace(go.Scatter(
        x=hourly_data['time_label'],
        y=hourly_data['plan'],
        mode='lines',
        name='План',
        line=dict(color='grey', width=1, dash='dash')
    ))

    # 2. Линия факта (синяя)
    fig.add_trace(go.Scatter(
        x=hourly_data['time_label'],
        y=hourly_data['output'],
        mode='lines+markers',
        name='Факт',
        line=dict(color='steelblue', width=2)
    ))

    # 3. Маркеры простоев (красные точки)
    downtimes = hourly_data[hourly_data['downtime_min'] > 0]
    if not downtimes.empty:
        fig.add_trace(go.Scatter(
            x=downtimes['time_label'],
            y=downtimes['output'],
            mode='markers',
            name='Простой',
            marker=dict(color='red', size=10, symbol='x'),
            text="Простой: " + downtimes['downtime_min'].astype(str) + " мин",
            hoverinfo='text'
        ))

    fig.update_layout(
        title="Динамика выпуска по часам (с отметками простоев)",
        xaxis_title="Время",
        yaxis_title="Выпуск (шт)",
        template="plotly_white",
        xaxis=dict(showticklabels=False)  # Прячем подписи оси X, чтобы не было каши
    )
    return fig