from .common import create_agent,invoke
async def generate(c,r,analysis):
 a=create_agent(c,'FunctionalAgent','Составь позитивные проверки основного пользовательского потока и бизнес-правил.')
 return (*await invoke(a,'Требования:\n'+str(r)+'\nАнализ:\n'+str(analysis)+'\nСформируй функциональные проверки.',r['dataset_id'],'multi-agent'),a.usage)
