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
python main.py validate-evaluator --validation-id v2
python main.py run --mode pilot --experiment-id pilot_v2
python main.py run --mode pilot --experiment-id pilot_v2 --resume
python main.py run --mode full --experiment-id full_v1
python main.py run --mode full --experiment-id full_v1 --resume
python main.py run --dataset AUTH-001 --method single-prompt --replicate 1 --experiment-id full_v1 --resume
python main.py run --dataset AUTH-001 --method multi-agent
python main.py agents AUTH-001 --latest
python main.py import-manual path/to/manual.json
python main.py evaluate --experiment-id pilot_v2
python main.py evaluate --llm --experiment-id pilot_v2  # только после утверждения эталонов
python main.py export-expert --experiment-id pilot_v2
python main.py report --experiment-id pilot_v2
python main.py report --experiment-id pilot_v1_publication --source-experiment-id pilot_v1
```

Pilot: один прогон каждого генеративного метода для AUTH-001. Full: 10 наборов, 3 повтора. Ошибки сохраняются как ошибки; `--resume` пропускает завершённые пары dataset/method/replicate. Вариант без ReviewAgent: `--method multi-agent-no-review`.

Ручной JSON содержит `dataset_id`, `checks`, `clarification_questions`, `hypotheses`, `uncovered_requirement_ids` и `timing`; для незафиксированного времени используйте `null`.

## Данные и оценка

Требования и эталоны находятся в разных папках. Генераторы читают только `datasets/requirements`. Все автоматически подготовленные эталоны имеют `DRAFT`; эксперт должен проверить и утвердить их до основного эксперимента. Структурная проверка не заменяет оценку семантической корректности. Метрики, требующие семантического сопоставления или экспертного решения, остаются неопределёнными. Токены сохраняются, если Ollama/SDK их возвращает.

Pilot v1 сохранён в `results/raw/pilot_v1`, `results/evaluated/pilot_v1` и `results/experiments/pilot_v1`. Новые версии используют отдельные каталоги по `experiment-id`; результаты и отчёты не смешиваются. Full рассчитан на 90 запусков (10 наборов × 3 метода × 3 повтора), поддерживает `--resume` и ограничивает число попыток одной комбинации значением `max_attempts_per_case` (2 по умолчанию).

`results/reference_review.csv` содержит требования, черновые эталонные проверки и вопросы по всем наборам. Заполните экспертные поля вручную; генераторы не изменяют и не утверждают эталоны. LLM-оценщик до ручного статуса `APPROVED` откажется оценивать реальные результаты. `python main.py validate-evaluator --validation-id v2` запускает пять задач и два дополнительных контрольных примера на `qwen3:4b`; исходный отчёт `results/evaluator_validation_v1.json` сохраняется для сравнения. В отчёт входят сырые ответы каждой попытки, структурные ошибки, токены и время. При структурно неверном ответе выполняется не более одной повторной попытки. Содержательная ошибка не вызывает автоматического повтора и должна оцениваться экспертом.

Для ручной слепой проверки Pilot v1 используйте `results/experiments/pilot_v1/pilot_blinded_expert_sample.csv`. Выборка содержит до трёх проверок на метод; поле метода и ключ соответствия хранятся отдельно. Новый запуск сохраняет аналогичную форму в каталоге эксперимента. Чёрно-белые графики, CSV-таблицы и Markdown-отчёт пишутся в `results/experiments/<experiment-id>`.

`pilot_v1_publication` — отдельный публикационный пакет, построенный из неизменённых Pilot v1 данных. `publication_comparison.csv` компактно сводит структурные метрики и все известные вызовы; графики показывают только метрики с фактическими значениями.
