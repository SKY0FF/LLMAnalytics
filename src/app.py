import streamlit as st
import pandas as pd
import os
import subprocess
import pathlib

# Определяем базовую директорию проекта (LLMAnalytics)
BASE_DIR = pathlib.Path(__file__).parent.parent
data_path = BASE_DIR / "data" / "fact_hourly.parquet"

# Проверяем, есть ли файлы данных. Если нет — генерируем их.
if not os.path.exists(data_path):
    with st.spinner("Первый запуск: генерация тестовых данных..."):
        # Запускаем скрипт генерации, передавая ему полный путь
        gen_script = BASE_DIR / "src" / "generate_date.py"
        subprocess.run(["python", str(gen_script)], check=True)

# Импортируем наши модули (они подхватят BASE_DIR)
from parser import parse_user_query
from executor import execute_query, load_data
from charts import create_shift_chart, create_hourly_chart
from report import generate_text_report

# Настраиваем страницу
st.set_page_config(page_title="LLM BI Аналитик", layout="wide")

st.title("🏭 Интеллектуальная BI-система цеха")
st.markdown("Задайте вопрос по работе участка на естественном языке.")

# Инициализируем историю чата
if "messages" not in st.session_state:
    st.session_state.messages = []

# Отображаем историю чата
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Поле ввода
if prompt := st.chat_input("Например: Покажи, где выпуск отстаёт от плана и какой там брак за последние 5 смен"):
    # 1. Добавляем запрос пользователя в чат
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 2. Обработка запроса
    with st.chat_message("assistant"):
        with st.spinner("Анализирую данные..."):
            try:
                # Парсим запрос
                parsed = parse_user_query(prompt)

                if parsed is None:
                    st.error("Не удалось распознать запрос. Попробуйте переформулировать.")
                else:
                    # Исполняем
                    result = execute_query(parsed)
                    table = result["table"]
                    chart_data = result["chart"]

                    if table.empty:
                        st.warning(
                            "По вашему запросу данных не найдено (возможно, нет простоев или отставания за этот период).")
                    else:
                        # 3. Генерируем отчет (передаем таблицу и метрики)
                        # Если метрики пустые или только output, передаем полный набор для отчета
                        report_metrics = parsed.get("metrics", [])
                        if not report_metrics or set(report_metrics).issubset({"output"}):
                            report_metrics = ["plan", "defect_share", "downtime"]

                        report_text = generate_text_report(table, report_metrics)

                        # Выводим текст
                        st.markdown("### 📝 Краткий отчет")
                        st.info(report_text)

                        # Выводим таблицу (убираем технические колонки типа index)
                        st.markdown("### 📊 Детальные данные")

                        # Форматируем проценты для красоты
                        display_df = table.copy()
                        display_df["deviation"] = (display_df["deviation"] * 100).round(1).astype(str) + "%"
                        display_df["defect_share"] = (display_df["defect_share"] * 100).round(1).astype(str) + "%"

                        # Переименовываем колонки для отображения
                        display_df = display_df.rename(columns={
                            "date": "Дата", "shift": "Смена", "section": "Участок",
                            "plan": "План", "output": "Факт", "deviation": "Отклонение",
                            "defect_share": "Брак", "downtime_min": "Простои (мин)"
                        })

                        # Динамически выбираем колонки для показа
                        metrics = parsed.get("metrics", [])
                        # Если пользователь не указал конкретные метрики (или указал только output), показываем всё
                        if not metrics or set(metrics).issubset({"output"}):
                            metrics = ["plan", "defect_share", "downtime"]

                        cols_to_show = ["Дата", "Смена", "Участок"]
                        if "plan" in metrics:
                            cols_to_show += ["План", "Факт", "Отклонение"]
                        if "defect_share" in metrics:
                            cols_to_show += ["Брак"]
                        if "downtime" in metrics:
                            cols_to_show += ["Простои (мин)"]

                        st.dataframe(display_df[cols_to_show], use_container_width=True)

                        # Выводим графики
                        st.markdown("### 📈 Визуализация")
                        col1, col2 = st.columns(2)

                        with col1:
                            fig1 = create_shift_chart(chart_data)
                            if fig1:
                                st.plotly_chart(fig1, use_container_width=True)

                        with col2:
                            # Для графика по часам берем данные из витрины hourly
                            hourly_data = load_data()[1]
                            # Отфильтруем по тем же датам и сменам, что в таблице
                            valid_dates = table["date"].unique()
                            valid_shifts = table["shift"].unique()
                            hourly_filtered = hourly_data[
                                (hourly_data["date"].isin(valid_dates)) &
                                (hourly_data["shift"].isin(valid_shifts))
                                ]
                            fig2 = create_hourly_chart(hourly_filtered)
                            if fig2:
                                st.plotly_chart(fig2, use_container_width=True)

                        # Сохраняем ответ в историю
                        st.session_state.messages.append(
                            {"role": "assistant", "content": f"{report_text}\n\n*(Таблица и графики сгенерированы)*"})

            except Exception as e:
                st.error(f"Произошла ошибка: {e}")