import os
import json
from dotenv import load_dotenv
import streamlit as st
from openai import OpenAI
from pydantic import BaseModel, Field
from typing import List, Optional, Literal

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


# --- Схема ответа (что мы хотим получить от LLM) ---
class QueryFilters(BaseModel):
    section: Optional[Literal["А", "Б"]] = Field(None, description="Участок (А или Б)")
    machine: Optional[str] = Field(None, description="Название станка, например S-102")
    shift: Optional[List[int]] = Field(None, description="Номера смен (1, 2, 3)")
    only_downtimes_gt_30: Optional[bool] = Field(None, description="Показать только простои > 30 мин")
    top_n: Optional[int] = Field(None, description="Топ-N станков/участков")


class ParsedQuery(BaseModel):
    period_shifts: int = Field(5, description="За последние сколько смен? (по умолчанию 5)")
    metrics: List[Literal["output", "plan", "defect_share", "downtime"]] = Field(...,
                                                                                 description="Какие метрики запрошены")
    comparison: Optional[Literal["plan", "prev_week", "shifts"]] = Field(None, description="С чем сравнивать")
    group_by: Literal["shift", "section", "machine"] = Field(..., description="Уровень агрегации")
    filters: QueryFilters = Field(default_factory=QueryFilters)


def parse_user_query(user_text: str) -> dict:
    """Отправляет запрос в LLM и возвращает распаршенный JSON."""

    system_prompt = """Ты — парсер запросов для BI-системы производства. 
Твоя задача: извлечь из фразы пользователя параметры запроса и вернуть СТРОГО JSON по схеме.

Схема:
{
  "period_shifts": int (сколько последних смен интересует, по умолчанию 5),
  "metrics": ["output", "plan", "defect_share", "downtime"], 
  "comparison": "plan" | "prev_week" | "shifts" | null,
  "group_by": "shift" | "section" | "machine",
  "filters": {
     "section": "А" | "Б" | null,
     "machine": "S-102" | null,
     "shift": [1, 2] | null,
     "only_downtimes_gt_30": true | null,
     "top_n": int | null
  }
}

Примеры:
Запрос: "Покажи, где выпуск сильно отстаёт от плана и какой там процент брака за последние 5 смен"
Ответ: {"period_shifts": 5, "metrics": ["output", "plan", "defect_share"], "comparison": "plan", "group_by": "section", "filters": {}}

Запрос: "покажи простои длиннее 30 минут с причиной на станке S-102"
Ответ: {"period_shifts": 5, "metrics": ["downtime"], "group_by": "machine", "filters": {"machine": "S-102", "only_downtimes_gt_30": true}}

Запрос: "сравни с прошлой неделей ночные смены"
Ответ: {"period_shifts": 5, "metrics": ["output"], "comparison": "prev_week", "group_by": "shift", "filters": {"shift": [3]}}
"""

    try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",  # Модель Groq, хорошо понимает русский и JSON
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text}
            ],
            response_format={"type": "json_object"},  # Просим вернуть JSON
            temperature=0.0  # Чтобы не фантазировал
        )

        raw_json = response.choices[0].message.content
        parsed = json.loads(raw_json)

        # Валидация через Pydantic (чтобы отсеять галлюцинации)
        validated = ParsedQuery(**parsed)
        # Если метрики не указаны, но есть период или фильтры — ставим дефолтные (План, Факт, Брак)
        if not validated.metrics:
            validated.metrics = ["plan", "defect_share"]

        # Защита от полного бреда (если метрики вообще нет и фильтров нет, и запрос короткий)
        if len(user_text.split()) <= 2 and not validated.metrics and not validated.filters.shift:
            return None

        return validated.model_dump()
        return validated.model_dump()

    except Exception as e:
        print(f"Ошибка парсинга: {e}")
        return None


if __name__ == "__main__":
    # Тестируем на фразах из ТЗ
    test_queries = [
        "Покажи, где выпуск сильно отстаёт от плана и какой там процент брака за последние 5 смен",
        "покажи только ночные смены",
        "выведи топ-3 станка по доле брака",
        "покажи простои длиннее 30 минут с причиной"
    ]

    for q in test_queries:
        print(f"\nЗапрос: {q}")
        print("Результат:", parse_user_query(q))