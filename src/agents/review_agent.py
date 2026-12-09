from .common import create_agent,invoke,brief
async def review(c,r,checks):
 a=create_agent(c,'ReviewAgent','Проверь соответствие требованиям, конкретность и выполнимость; устрани дубликаты; неподтверждённое вынеси в вопросы/гипотезы.')
 return (*await invoke(a,'Требования:\n'+str(brief(r))+'\nЧек-лист:\n'+str(checks)+'\nСохрани все корректные проверки; не возвращай пустой список, если входной чек-лист непустой.',r['dataset_id'],'multi-agent'),a.usage)
