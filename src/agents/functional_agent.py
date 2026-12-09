from .common import create_agent,invoke,brief
async def generate(c,r,analysis):
 a=create_agent(c,'FunctionalAgent','Составь позитивные проверки основного пользовательского потока и бизнес-правил.')
 return (*await invoke(a,'Требования:\n'+str(brief(r))+'\nАнализ:\n'+str(analysis)+'\nСформируй не менее 4 конкретных функциональных проверок.',r['dataset_id'],'multi-agent'),a.usage)
