from src.agents.common import create_agent,invoke,brief
async def run(c,r,no_review=False):
 a=create_agent(c,'SequentialPrompt','Работай последовательно, используя накопленный контекст и соблюдая ограничения требований.')
 stages=[('Анализ','Выдели правила и вопросы.'),('Функциональные сценарии','Составь позитивные проверки.'),('Негативные сценарии','Добавь негативные и граничные проверки.'),('Покрытие','Найди пробелы и добавь проверки.')]
 if not no_review: stages.append(('Рецензирование','Убери дубликаты и неподтверждённые проверки.'))
 prior=[]; rawmap={}; latest=None
 for name,task in stages:
  latest,raw=await invoke(a,f'Требования: {brief(r)}\nНакопленные результаты: {prior}\nЭтап {name}: {task}\nНа этапах генерации сформируй конкретные проверки (не менее 5), сохраняя все ранее созданные проверки. Анализ требований может вернуть пустой checks. Верни полный актуальный JSON.',r['dataset_id'],'sequential-prompt',name!='Анализ')
  rawmap[name]=raw; prior.append(latest.model_dump())
 return latest,rawmap,{'sequential_prompt':a.usage}
