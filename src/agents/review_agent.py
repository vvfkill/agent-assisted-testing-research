from .common import create_agent,invoke
async def review(c,r,checks):
 a=create_agent(c,'ReviewAgent','Проверь соответствие требованиям, конкретность и выполнимость; устрани дубликаты; неподтверждённое вынеси в вопросы/гипотезы.')
 return (*await invoke(a,'Требования:\n'+str(r)+'\nЧек-лист:\n'+str(checks)+'\nВерни итоговый чек-лист.',r['dataset_id'],'multi-agent'),a.usage)
