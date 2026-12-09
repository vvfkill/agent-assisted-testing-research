import json,re
from pydantic import BaseModel,ConfigDict
from src.orchestration.llm import LocalAgent
from .common import brief

class ReviewDecision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    kept_check_ids:list[str]
    duplicate_check_ids:list[str]
    unsupported_check_ids:list[str]
    clarification_questions:list[str]
    hypotheses:list[str]
    rationale:dict[str,str]

async def review(c,r,checks):
    a=LocalAgent(c,'ReviewAgent','Проведи короткую проверку трассируемости чек-листа. Не переписывай сценарии. Возвращай только ID оставляемых, дублирующихся и неподтверждённых проверок, вопросы и гипотезы.')
    ids=[x['id'] for x in checks.get('checks',[])]
    prompt=('Требования: '+str(brief(r))+'\nПроверки: '+json.dumps(checks.get('checks',[]),ensure_ascii=False)+'\nДля каждого ID реши: сохранить, удалить как дубль либо вынести из чек-листа как неподтверждённое. Все строки пиши кратко. ID: '+str(ids))
    raws=[];errors=[];decision=None
    for _ in range(2):
        raw=await a.run(prompt+(' Исправь ошибку: '+errors[-1] if errors else ''),ReviewDecision.model_json_schema());raws.append(raw)
        try:
            text=re.sub(r'^```(?:json)?\s*|\s*```$','',raw.strip(),flags=re.I);decision=ReviewDecision.model_validate_json(text[text.find('{'):text.rfind('}')+1]);break
        except Exception as exc:errors.append(str(exc))
    if decision is None:
        exc=ValueError('ReviewAgent вернул некорректный результат: '+'; '.join(errors));exc.raw_responses=raws;exc.usage=a.usage;raise exc
    return decision,raws[-1],a.usage
