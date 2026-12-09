from .common import create_agent,invoke,brief
async def generate(c,r,analysis):
 a=create_agent(c,'NegativeAgent','Составь ровно 4 короткие негативные проверки: обязательные поля R02; неверный формат email R03; единое сообщение при неверном пароле/пользователе R05; заблокированный пользователь R06.')
 return (*await invoke(a,'Требования:\n'+str(brief(r))+'\nАнализ:\n'+str(analysis)+'\nСформируй только эти 4 проверки. Не повторяй иные требования.',r['dataset_id'],'multi-agent'),a.usage)
