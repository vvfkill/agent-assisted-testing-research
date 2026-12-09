from .common import create_agent,invoke,brief
async def complete(c,r,checks):
 a=create_agent(c,'CoverageAgent','Найди непокрытые ID требований и добавь только короткие проверки для них. Не повторяй уже переданные сценарии.')
 return (*await invoke(a,'Требования:\n'+str(brief(r))+'\nУже покрытые ID: '+str(sorted({rid for check in checks.get('checks',[]) for rid in check.get('requirement_ids',[])}))+'\nЧерновой список (не переписывай его):\n'+str(checks)+'\nВерни только новые проверки непокрытых требований. Пиши компактно.',r['dataset_id'],'multi-agent'),a.usage)
