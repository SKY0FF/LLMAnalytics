import os
from dotenv import load_dotenv
from openai import OpenAI
import pandas as pd
import streamlit as st

load_dotenv()

# получение ключа api из окружения или secrets
api_key = os.getenv("GROQ_API_KEY")
if not api_key:
    try:
        api_key = st.secrets["GROQ_API_KEY"]
    except Exception:
        api_key = None

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=api_key or "missing-key",
)


def _format_fallback(row: pd.Series, metrics: list) -> str:
    """Безопасный текстовый отчёт без зависимости от всех колонок."""
    # сборка описания объекта (дата, смена, участок, станок)
    parts = [f"Дата: {row.get('date', '—')}, смена {row.get('shift', '—')}"]
    if pd.notna(row.get("section")):
        parts.append(f"участок {row['section']}")
    if pd.notna(row.get("machine")):
        parts.append(f"станок {row['machine']}")

    detail = ", ".join(parts)
    details_list = []

    # сборка доступных метрик из строки
    if "plan" in metrics and pd.notna(row.get("deviation")):
        details_list.append(f"отклонение от плана {float(row['deviation']) * 100:.1f}%")
    if "defect_share" in metrics and pd.notna(row.get("defect_share")):
        details_list.append(f"доля брака {float(row['defect_share']) * 100:.1f}%")
    if "downtime" in metrics and pd.notna(row.get("downtime_min")):
        details_list.append(f"простои {int(row['downtime_min'])} мин")

    extra = f" ({', '.join(details_list)})" if details_list else ""
    return (
        f"Ключевая позиция: {detail}{extra}. "
        f"Рекомендуется проверить состояние оборудования и причины отклонений на этом участке."
    )


def generate_text_report(table_data: pd.DataFrame, metrics: list) -> str:
    """Генерирует краткий отчёт по таблице с безопасным фолбэком."""
    if table_data is None or table_data.empty:
        return "Нет данных для анализа за выбранный период."

    metrics = metrics or ["plan", "defect_share"]
    # топ-3 строки для текста
    top_problems = table_data.head(3).copy()

    # данные для промпта
    lines = []
    for _, row in top_problems.iterrows():
        line = f"Дата: {row.get('date')}, Смена: {row.get('shift')}"
        if "section" in row and pd.notna(row["section"]):
            line += f", Участок: {row['section']}"
        if "machine" in row and pd.notna(row["machine"]):
            line += f", Станок: {row['machine']}"
        line += ". "

        if "plan" in metrics and {"plan", "output", "deviation"}.issubset(row.index):
            line += (
                f"План: {row['plan']}, Факт: {row['output']}, "
                f"Отклонение: {float(row['deviation']) * 100:.1f}%. "
            )
        if "defect_share" in metrics and "defect_share" in row.index:
            line += f"Брак: {float(row['defect_share']) * 100:.1f}%. "
        if "downtime" in metrics and "downtime_min" in row.index:
            line += f"Простои: {row['downtime_min']} мин. "

        lines.append(line.strip())

    problems_text = "\n".join(lines)

    system_prompt = """Ты — аналитик производственного цеха.
Напиши краткий текстовый отчет (3-4 предложения) строго по переданным цифрам.
Сделай акцент на запрошенных метриках, упомяни простои, если они есть, выдели худший показатель и дай 1-2 конкретные рекомендации.
Не выдумывай цифры и факты, которых нет в данных."""

    user_prompt = (
        f"Запрошенные метрики: {metrics}.\n"
        f"Данные:\n{problems_text}\n"
        f"Сформируй отчет."
    )

    try:
        if not api_key:
            raise RuntimeError("GROQ_API_KEY не задан")

        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,  # чуть больше творчества для текста
        )
        content = response.choices[0].message.content
        if content and content.strip():
            return content.strip()
        raise RuntimeError("Пустой ответ от модели")

    except Exception as e:
        st.warning(f"LLM недоступна, использован резервный отчёт: {e}")
        # 2 вариант если апишка упала
        return _format_fallback(top_problems.iloc[0], metrics)