from .common import create_agent,invoke
async def generate(c,r,analysis):
 a=create_agent(c,'NegativeAgent','Составь негативные, граничные и относящиеся к безопасности проверки только на основе требований.')
 return (*await invoke(a,'Требования:\n'+str(r)+'\nАнализ:\n'+str(analysis)+'\nСформируй негативные проверки.',r['dataset_id'],'multi-agent'),a.usage)
