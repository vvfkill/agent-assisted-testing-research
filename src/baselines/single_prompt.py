from src.agents.common import create_agent,invoke
async def run(c,r):
 a=create_agent(c,'SinglePrompt','Составь краткий полный чек-лист: позитивные, негативные, граничные и бизнес-проверки; вопросы и гипотезы отделяй.')
 out,raw=await invoke(a,'Сформируй не менее 8 конкретных проверок, которые в совокупности покрывают все требования. Сценарии могут покрывать несколько атомарных условий, но каждая проверка должна иметь шаг и ожидаемый результат. Не выдумывай поведение.\n'+str(r),r['dataset_id'],'single-prompt')
 return out,{'single_prompt':raw},{'single_prompt':a.usage}
