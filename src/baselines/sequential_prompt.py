from src.agents.common import create_agent,invoke
async def run(c,r,no_review=False):
 a=create_agent(c,'SequentialPrompt','Работай последовательно, используя накопленный контекст и соблюдая ограничения требований.')
 stages=[('Анализ','Выдели правила и вопросы.'),('Функциональные сценарии','Составь позитивные проверки.'),('Негативные сценарии','Добавь негативные и граничные проверки.'),('Покрытие','Найди пробелы и добавь проверки.')]
 if not no_review: stages.append(('Рецензирование','Убери дубликаты и неподтверждённые проверки.'))
 prior=[]; rawmap={}; latest=None
 for name,task in stages:
  latest,raw=await invoke(a,f'Требования: {r}\nНакопленные результаты: {prior}\nЭтап {name}: {task}\nВерни полный актуальный JSON.',r['dataset_id'],'sequential-prompt')
  rawmap[name]=raw; prior.append(latest.model_dump())
 return latest,rawmap,{'sequential_prompt':a.usage}
