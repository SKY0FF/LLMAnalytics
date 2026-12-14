import streamlit as st
import pandas as pd
from pathlib import Path
from generate_date import generate_data
from parser import parse_user_query
from executor import execute_query, load_data
from charts import create_shift_chart, create_hourly_chart
from report import generate_text_report

# определяем пути
BASE_DIR = Path(__file__).parent.parent
data_path = BASE_DIR / "data" / "fact_hourly.parquet"

# проверка файлов дата
if not data_path.exists():
    with st.spinner("Первый запуск: генерация тестовых данных..."):
        generate_data()

# вспомогательная функция округления
def pct(series: pd.Series) -> pd.Series:
    return (series * 100).round(1).astype(str) + "%"

# настройка страницы
st.set_page_config(page_title="LLM BI Аналитика", layout="wide")

st.title("🏭 Интеллектуальная BI-система цеха")
st.markdown("Задайте вопрос по работе участка.")

# инициализация истории чата и хранилище для последнего результата
if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_result" not in st.session_state:
    st.session_state.last_result = None

# отображение истории чата
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# поле ввода
if prompt := st.chat_input("Например: Покажи, где выпуск отстаёт от плана и какой там брак за последние 5 смен"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Анализирую данные..."):
            try:
                parsed = parse_user_query(prompt)

                if parsed is None:
                    st.error("Не удалось распознать запрос. Попробуйте переформулировать.")
                else:
                    result = execute_query(parsed)
                    table = result["table"]
                    chart_data = result["chart"]
                    if table.empty:
                        st.warning("По вашему запросу данных не найдено.")
                        st.session_state.last_result = None  # сбрасывание панели если пусто
                    else:
                        # генерация отчета
                        report_metrics = parsed.get("metrics", [])
                        report_text = generate_text_report(table, report_metrics)
                        #сохранение результата в сессию
                        st.session_state.last_result = {
                            "table": table,
                            "chart_data": chart_data,
                            "report_text": report_text,
                            "metrics": parsed.get("metrics", [])
                        }
                        st.markdown("### 📝 Краткий отчет")
                        st.info(report_text)
                        st.session_state.messages.append(
                            {"role": "assistant",
                             "content": f"{report_text.strip()}\n\n*(Таблица и графики отрисованы ниже)*"}
                        )

            except Exception as e:
                st.error(f"Произошла ошибка: {e}")

# панель ниже живёт вне `if prompt` и отрисовывается при сохранённом результате.
if st.session_state.last_result is not None:
    st.markdown("---")  # Разделитель

    res = st.session_state.last_result
    table = res["table"]
    chart_data = res["chart_data"]
    metrics = res["metrics"]

    st.markdown("### 📊 Детальные данные")

    # 1. Кнопка скачивания
    # Делаем копию таблицы для выгрузки
    export_df = table.copy()
    # Округляем и делаем проценты
    export_df["deviation"] = pct(export_df["deviation"])
    export_df["defect_share"] = pct(export_df["defect_share"])
    # Переименовываем колонки на русские
    export_df = export_df.rename(columns={
        "date": "Дата", "shift": "Смена", "section": "Участок",
        "plan": "План", "output": "Факт", "deviation": "Отклонение",
        "defect_share": "Брак", "downtime_min": "Простои (мин)",
        "defect": "Брак (шт)"
    })
    # Сохраняем в CSV
    csv = export_df.to_csv(index=False).encode('utf-8-sig')
    st.download_button(
        label="📥 Скачать данные (CSV)",
        data=csv,
        file_name="bi_report.csv",
        mime="text/csv",
    )

    # 2. Таблица
    display_df = table.copy()
    display_df["date"] = pd.to_datetime(display_df["date"]).dt.strftime('%d.%m.%Y')
    display_df["deviation"] = pct(display_df["deviation"])
    display_df["defect_share"] = pct(display_df["defect_share"])

    display_df = display_df.rename(columns={
        "date": "Дата", "shift": "Смена", "section": "Участок",
        "plan": "План", "output": "Факт", "deviation": "Отклонение",
        "defect_share": "Брак", "downtime_min": "Простои (мин)"
    })

    if not metrics or set(metrics).issubset({"output"}):
        metrics = ["plan", "defect_share", "downtime"]

    cols_to_show = ["Дата", "Смена", "Участок"]
    if "plan" in metrics: cols_to_show += ["План", "Факт", "Отклонение"]
    if "defect_share" in metrics: cols_to_show += ["Брак"]
    if "downtime" in metrics: cols_to_show += ["Простои (мин)"]

    st.dataframe(display_df[cols_to_show], use_container_width=True)

    # 3. Графики
    st.markdown("### 📈 Визуализация")
    col1, col2 = st.columns(2)
    with col1:
        fig1 = create_shift_chart(chart_data)
        if fig1:
            st.plotly_chart(fig1)

    with col2:
        hourly_data = load_data()[1]
        valid_dates = table["date"].unique()
        valid_shifts = table["shift"].unique()
        hourly_filtered = hourly_data[
            (hourly_data["date"].isin(valid_dates)) &
            (hourly_data["shift"].isin(valid_shifts))
            ]
        fig2 = create_hourly_chart(hourly_filtered)
        if fig2:
            st.plotly_chart(fig2)