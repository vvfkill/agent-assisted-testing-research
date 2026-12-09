from .common import create_agent,invoke,brief
async def analyze(c,r):
 a=create_agent(c,'RequirementsAgent','Выдели правила, ограничения, зависимости, противоречия и вопросы к аналитику. Чек-лист оставь пустым.')
 return (*await invoke(a,'Проанализируй требования. Верни JSON с пустым checks и списками вопросов/гипотез.\n'+str(brief(r)),r['dataset_id'],'requirements-analysis',False),a.usage)
