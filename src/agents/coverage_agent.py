from .common import create_agent,invoke,brief
async def complete(c,r,checks):
 a=create_agent(c,'CoverageAgent','Проверь трассировку и пропуски; добавь обоснованные проверки переходов состояний и граничных условий.')
 return (*await invoke(a,'Требования:\n'+str(brief(r))+'\nЧерновой чек-лист:\n'+str(checks)+'\nСохрани все переданные проверки. Добавь пропущенное, не дублируя существующее. Если проверок нет, верни не менее 5 конкретных обоснованных проверок.',r['dataset_id'],'multi-agent'),a.usage)
