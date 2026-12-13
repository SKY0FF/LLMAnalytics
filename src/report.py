import os
import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI
import pandas as pd

# Сначала пытаемся загрузить локальный .env (для работы на компьютере)
load_dotenv()

# Если мы на Streamlit Cloud, берем ключ из Secrets
api_key = os.getenv("GROQ_API_KEY")
if not api_key:
    try:
        api_key = st.secrets["GROQ_API_KEY"]
    except Exception:
        pass

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=api_key
)


def generate_text_report(table_data: pd.DataFrame, metrics: list) -> str:
    """
    Генерирует текстовый вывод на основе уже готовой таблицы.
    Если LLM недоступна, использует запасной шаблон.
    """
    if table_data.empty:
        return "Нет данных для анализа за выбранный период."

    # Берем топ-3 строки для текста
    top_problems = table_data.head(3).copy()

    # Готовим данные для промпта (переводим в текст)
    problems_text = ""
    for _, row in top_problems.iterrows():
        text = f"Дата: {row['date']}, Смена: {row['shift']}, Участок: {row['section']}. "
        if "plan" in metrics:
            text += f"План: {row['plan']}, Факт: {row['output']}, Отклонение: {row['deviation'] * 100:.1f}%. "
        if "defect_share" in metrics:
            text += f"Брак: {row['defect_share'] * 100:.1f}%. "
        if "downtime" in metrics:
            text += f"Простои: {row['downtime_min']} мин. "
        problems_text += text + "\n"

    system_prompt = """Ты — аналитик производственного цеха. 
Твоя задача: на основе предоставленных цифр написать краткий текстовый отчет (3-4 предложения).
В зависимости от того, какие метрики запросил пользователь, сделай акцент именно на них.
Если в данных есть простои (downtime), обязательно упомяни их.
Выдели наибольшее отставание или самый большой простой.
Предложи 1-2 краткие рекомендации (например, проверить станок, перераспределить заказы).
Пиши деловым, но понятным языком. Не выдумывай цифры, используй только те, что даны.
"""

    user_prompt = f"Пользователь запросил метрики: {metrics}.\nВот данные:\n{problems_text}\nНапиши отчет."

    try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.3  # Чуть больше творчества для текста
        )
        return response.choices[0].message.content.strip()

    except Exception as e:
        print(f"Ошибка LLM при генерации отчета: {e}")
        # ЗАПАСНОЙ ВАРИАНТ (если API упал, демо не ломается)
        worst_row = top_problems.iloc[0]
        fallback_text = (
            f"Наибольшее отставание зафиксировано {worst_row['date']} в смене {worst_row['shift']} "
            f"на участке {worst_row['section']} ({worst_row['deviation'] * 100:.1f}%). "
            f"Доля брака здесь составила {worst_row['defect_share'] * 100:.1f}%. "
            f"Рекомендуется проверить загрузку оборудования и состояние станков на данном участке."
        )
        return fallback_text


if __name__ == "__main__":
    # Тестируем на данных из исполнителя
    from executor import execute_query
    from parser import parse_user_query

    test_query = "Покажи, где выпуск сильно отстаёт от плана и какой там процент брака за последние 5 смен"

    # 1. Парсим
    parsed = parse_user_query(test_query)
    # 2. Исполняем (получаем таблицу)
    result = execute_query(parsed)

    # 3. Генерируем текст
    print("\n=== ТЕКСТОВЫЙ ОТЧЕТ ===")
    report = generate_text_report(result["table"])
    print(report)