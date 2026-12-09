from .common import create_agent,invoke
async def complete(c,r,checks):
 a=create_agent(c,'CoverageAgent','Проверь трассировку и пропуски; добавь обоснованные проверки переходов состояний и граничных условий.')
 return (*await invoke(a,'Требования:\n'+str(r)+'\nЧерновой чек-лист:\n'+str(checks)+'\nДобавь непокрытое, не дублируя существующее.',r['dataset_id'],'multi-agent'),a.usage)
