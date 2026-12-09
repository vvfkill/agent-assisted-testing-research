from src.agents.common import create_agent,invoke,brief
async def run(c,r):
 a=create_agent(c,'SinglePrompt','Составь краткий полный чек-лист: позитивные, негативные, граничные и бизнес-проверки; вопросы и гипотезы отделяй.')
 out,raw=await invoke(a,'Сформируй ровно 5 коротких проверок, покрывающих требования R01-R10: сгруппируй связанные поля формы, успешный и неуспешный вход, блокировку, скрытие пароля, сессию и доступ к кабинету. Укажи все покрываемые requirement_ids. Не выдумывай поведение.\n'+str(brief(r)),r['dataset_id'],'single-prompt')
 return out,{'single_prompt':raw},{'single_prompt':a.usage}
