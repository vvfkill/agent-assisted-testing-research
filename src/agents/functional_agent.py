from .common import create_agent,invoke,brief
async def generate(c,r,analysis):
 a=create_agent(c,'FunctionalAgent','Составь ровно 4 короткие проверки: поля формы R01; успешная авторизация с редиректом и сессией R04/R08/R09; скрытие пароля R07; прямой доступ в кабинет R10.')
 return (*await invoke(a,'Требования:\n'+str(brief(r))+'\nАнализ:\n'+str(analysis)+'\nСформируй только эти 4 проверки. Каждое текстовое поле держи коротким.',r['dataset_id'],'multi-agent'),a.usage)
