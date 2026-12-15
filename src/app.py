from pathlib import Path
import pandas as pd
import streamlit as st
from charts import create_hourly_chart, create_shift_chart
from executor import execute_query, load_data
from generate_date import generate_data
from parser import parse_user_query
from report import generate_text_report

# определение путей
BASE_DIR = Path(__file__).parent.parent
data_dir = BASE_DIR / "data"
required_files = [
    data_dir / "fact_hourly.parquet",
    data_dir / "mart_shift_section.parquet",
    data_dir / "mart_hourly.parquet",
]

# проверка файлов дата
if not all(p.exists() for p in required_files):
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
if prompt := st.chat_input(
    "Например: Покажи, где выпуск отстаёт от плана и какой там брак за последние 5 смен"
):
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
                        req_metrics = parsed.get("metrics") or []
                        report_text = generate_text_report(table, req_metrics)
                        # сохранение результата в сессию
                        st.session_state.last_result = {
                            "table": table,
                            "chart_data": chart_data,
                            "report_text": report_text,
                            "metrics": req_metrics,
                            "section": (parsed.get("filters") or {}).get("section"),
                        }
                        st.markdown("### 📝 Краткий отчет")
                        st.info(report_text)
                        st.session_state.messages.append(
                            {
                                "role": "assistant",
                                "content": f"{report_text.strip()}\n\n*(Таблица и графики отрисованы ниже)*",
                            }
                        )
            except Exception as e:
                st.error(f"Произошла ошибка: {e}")

# панель ниже живёт вне `if prompt` и отрисовывается при сохранённом результате.
if st.session_state.last_result is not None:
    st.markdown("---")  # разделитель

    res = st.session_state.last_result
    table = res["table"]
    chart_data = res["chart_data"]
    display_metrics = list(res["metrics"])
    section_filter = res.get("section")

    st.markdown("### 📊 Детальные данные")

    # 1. кнопка скачивания
    # копия таблицы для выгрузки
    export_df = table.copy()
    # округление и перевод в проценты
    if "deviation" in export_df.columns:
        export_df["deviation"] = pct(export_df["deviation"])
    if "defect_share" in export_df.columns:
        export_df["defect_share"] = pct(export_df["defect_share"])

    # переименование колонок на русские
    export_df = export_df.rename(
        columns={
            "date": "Дата",
            "shift": "Смена",
            "section": "Участок",
            "machine": "Станок",
            "plan": "План",
            "output": "Факт",
            "deviation": "Отклонение",
            "defect_share": "Брак",
            "downtime_min": "Простои (мин)",
            "defect": "Брак (шт)",
        }
    )

    # сохранение в csv
    csv = export_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label="📥 Скачать данные (CSV)",
        data=csv,
        file_name="bi_report.csv",
        mime="text/csv",
    )

    # 2. таблица
    display_df = table.copy()
    if "date" in display_df.columns:
        display_df["date"] = pd.to_datetime(display_df["date"]).dt.strftime("%d.%m.%Y")
    if "deviation" in display_df.columns:
        display_df["deviation"] = pct(display_df["deviation"])
    if "defect_share" in display_df.columns:
        display_df["defect_share"] = pct(display_df["defect_share"])

    display_df = display_df.rename(
        columns={
            "date": "Дата",
            "shift": "Смена",
            "section": "Участок",
            "machine": "Станок",
            "plan": "План",
            "output": "Факт",
            "deviation": "Отклонение",
            "defect_share": "Брак",
            "downtime_min": "Простои (мин)",
        }
    )

    # набор метрик по умолчанию если ничего не выбрано
    if not display_metrics or set(display_metrics).issubset({"output"}):
        display_metrics = ["plan", "defect_share", "downtime"]

    # выбор колонок для отображения
    cols_to_show = [c for c in ["Дата", "Смена", "Участок", "Станок"] if c in display_df.columns]
    if "plan" in display_metrics:
        cols_to_show += [c for c in ["План", "Факт", "Отклонение"] if c in display_df.columns]
    if "defect_share" in display_metrics and "Брак" in display_df.columns:
        cols_to_show += ["Брак"]
    if "downtime" in display_metrics and "Простои (мин)" in display_df.columns:
        cols_to_show += ["Простои (мин)"]

    st.dataframe(display_df[cols_to_show], use_container_width=True)

    # 3. графики
    st.markdown("### 📈 Визуализация")
    col1, col2 = st.columns(2)
    with col1:
        fig1 = create_shift_chart(chart_data)
        if fig1:
            st.plotly_chart(fig1, use_container_width=True)

    with col2:
        try:
            # загрузка почасовых данных и фильтрация по датам и сменам из таблицы
            _, hourly_data, _ = load_data()
            valid_dates = table["date"].unique()
            valid_shifts = table["shift"].unique()
            hourly_filtered = hourly_data[
                (hourly_data["date"].isin(valid_dates))
                & (hourly_data["shift"].isin(valid_shifts))
            ]
            fig2 = create_hourly_chart(hourly_filtered, section_filter=section_filter)
            if fig2:
                st.plotly_chart(fig2, use_container_width=True)
        except Exception as e:
            st.warning(f"Не удалось отрисовать почасовой график: {e}")