# Исследование мультиагентной поддержки ручного тестирования

Прототип сравнивает Single Prompt, Sequential Prompting и Multi-Agent на русскоязычных функциональных требованиях. Система формирует чек-листы для ручного выполнения; тесты программного продукта она не запускает. Эталонные данные находятся отдельно от требований и не передаются генераторам.

## Требования и установка

Нужен Python 3.11 (проверено: среда разработки должна сообщать `Python 3.11.x`), Ollama и локальная модель. Для Apple Silicon с 16 ГБ RAM начните с небольшой модели `qwen3:4b` или другой уже установленной; проект не скачивает веса автоматически.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e '.[ollama]'
```

Microsoft Agent Framework для Python и Ollama устанавливаются дополнительной группой `ollama`. Совместимость проверяйте в отдельном виртуальном окружении; SDK развивается и требует Python 3.11+. Параметры модели, адрес Ollama, таймаут, seed, температура и лимит токенов задаются в `config/experiment.yaml`.

```bash
ollama serve
ollama pull qwen3:4b  # только если модель ещё не установлена
ollama list
```

## Команды

```bash
python main.py validate-datasets
python main.py run --mode pilot
python main.py run --mode full --resume
python main.py run --dataset AUTH-001 --method multi-agent
python main.py agents AUTH-001 --latest
python main.py import-manual path/to/manual.json
python main.py evaluate
python main.py export-expert
python main.py report
```

Pilot запускает по одному разу три генеративных метода на AUTH-001. Full запускает 10 наборов, три повтора и по умолчанию не включает ручной метод и M4_NO_REVIEW. `--resume` пропускает уже сохранённые успешные запуски. Ошибки сохраняются как ошибки; они не заменяются фиктивными результатами. Результаты каждого вызова и промежуточные стадии доступны в `results/raw/`.

Ручной результат импортируется как JSON с полями `dataset_id`, `method` (`manual`), `checks`, `clarification_questions`, `hypotheses`, а также `timing` с `human_active_seconds`, `generation_seconds`, `waiting_seconds`, `review_seconds`, `correction_seconds`. Для отсутствующих замеров передавайте `null`, не ноль.

## Эталоны и исследовательская добросовестность

`datasets/reference/*.json` содержат автоматически подготовленные эталонные чек-листы со статусом `DRAFT`. Они не являются независимой экспертной разметкой. Просмотрите и утвердите их вручную до основного эксперимента, изменив `approval_status` на `APPROVED` и зафиксировав версию. Генераторы читают только `datasets/requirements/`; эталоны используются только при оценке. LLM-оценка предварительная и не считается экспертной. Экспорт экспертной оценки маскирует метод случайным кодом.

Результаты сохраняются в JSON. Сводные и подробные CSV, Markdown-отчёт и графики в PNG (300 DPI) строятся только по фактически имеющимся данным. Пустые метрики остаются неопределёнными. Токены сохраняются, только если провайдер их сообщает.

## Проверка окружения

В исходном окружении этого прототипа обнаружен Python 3.9.6; он ниже минимально поддерживаемого Python 3.11. Установлены Pydantic 2.13.4, pandas 2.3.3, matplotlib 3.9.4 и PyYAML 6.0.3. Пакеты Agent Framework/Ollama не установлены, Ollama daemon недоступен. Поэтому фактический LLM Pilot должен запускаться после установки Python 3.11, SDK и модели. Установка больших моделей и внешние платные API не используются.
