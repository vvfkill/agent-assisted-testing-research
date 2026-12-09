# Исследование мультиагентной поддержки ручного тестирования

CLI-прототип сравнивает Single Prompt, Sequential Prompting и Multi-Agent на 10 русскоязычных наборах требований. Он готовит сценарии для ручного выполнения и не запускает тестируемый продукт.

## Установка

Нужен Python 3.11. В исследовательской среде проверена версия 3.11.16. Создайте окружение:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e '.[ollama]'
```

Зависимости Agent Framework закреплены на `agent-framework-core==1.26.0` и `agent-framework-ollama==1.0.0b261112`. Выбранная стабильная версия core исключает известные скомпрометированные релизы meta-пакета `agent-framework` 1.26.1 и 1.26.2. Конфигурация в `config/experiment.yaml`: Ollama `http://127.0.0.1:11434`, модель `qwen3:4b`, температура 0.1, seed 42, выход до 1800 токенов, контекст 4096, thinking выключен.

Убедитесь, что Ollama запущена и модель уже доступна: `ollama list`. Скачивание модели проектом не выполняется.

## Команды

```bash
python main.py validate-datasets
python main.py run --mode pilot
python main.py run --mode full --resume
python main.py run --dataset AUTH-001 --method multi-agent
python main.py agents AUTH-001 --latest
python main.py import-manual path/to/manual.json
python main.py evaluate
python main.py evaluate --llm  # предварительная, не экспертная оценка
python main.py export-expert
python main.py report
```

Pilot: один прогон каждого генеративного метода для AUTH-001. Full: 10 наборов, 3 повтора. Ошибки сохраняются как ошибки; `--resume` пропускает завершённые пары dataset/method/replicate. Вариант без ReviewAgent: `--method multi-agent-no-review`.

Ручной JSON содержит `dataset_id`, `checks`, `clarification_questions`, `hypotheses`, `uncovered_requirement_ids` и `timing`; для незафиксированного времени используйте `null`.

## Данные и оценка

Требования и эталоны находятся в разных папках. Генераторы читают только `datasets/requirements`. Все автоматически подготовленные эталоны имеют `DRAFT`; эксперт должен проверить и утвердить их до основного эксперимента. Структурная проверка не заменяет оценку семантической корректности. Метрики, требующие семантического сопоставления или экспертного решения, остаются неопределёнными. Токены сохраняются, если Ollama/SDK их возвращает.

Пилот записывает индивидуальные JSON в `results/raw`, оценку — в `results/evaluated`; `report` формирует CSV/Markdown и графики по фактическим завершённым данным. Экспорт экспертной формы не показывает метод; таблица соответствия хранится отдельно в `results/evaluated/blinding_key.json`.
