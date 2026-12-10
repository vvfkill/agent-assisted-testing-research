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
    compact=[{k:x.get(k) for k in ('id','type','action','expected_result','requirement_ids')} for x in checks.get('checks',[])]
    prompt=('Требования: '+json.dumps(brief(r),ensure_ascii=False,separators=(',',':'))+'\nПроверки: '+json.dumps(compact,ensure_ascii=False,separators=(',',':'))+'\nДля каждого ID реши: сохранить, удалить как дубль либо вынести из чек-листа как неподтверждённое. Все строки пиши кратко. ID: '+str(ids))
    raws=[];errors=[];decision=None
    for _ in range(2):
        try:
            raw=await a.run(prompt+(' Исправь только структурную ошибку, используй каждый ID ровно один раз: '+errors[-1] if errors else ''),ReviewDecision.model_json_schema());raws.append(raw)
        except Exception as exc:
            exc.raw_responses=raws;exc.usage=a.usage;exc.partial_raw_responses={'review_agent_attempts':raws};exc.partial_usages={'review_agent':a.usage};raise
        try:
            text=re.sub(r'^```(?:json)?\s*|\s*```$','',raw.strip(),flags=re.I)
            decision=ReviewDecision.model_validate_json(text[text.find('{'):text.rfind('}')+1])
            kept=set(decision.kept_check_ids);duplicates=set(decision.duplicate_check_ids);unsupported=set(decision.unsupported_check_ids);known=set(ids)
            if any(len(x)!=len(set(x)) for x in (decision.kept_check_ids,decision.duplicate_check_ids,decision.unsupported_check_ids)):
                raise ValueError('ID в категории повторяются')
            if kept|duplicates|unsupported!=known or kept&duplicates or kept&unsupported or duplicates&unsupported:
                raise ValueError('категории должны непересекающе и полностью распределить исходные check IDs')
            if set(decision.rationale)-known:
                raise ValueError('rationale содержит неизвестные check IDs')
            break
        except Exception as exc:errors.append(str(exc))
    if decision is None:
        exc=ValueError('ReviewAgent вернул некорректный результат: '+'; '.join(errors));exc.raw_responses=raws;exc.partial_raw_responses={'review_agent_attempts':raws};exc.usage=a.usage;exc.partial_usages={'review_agent':a.usage};exc.invalid_response_attempts=len(raws);raise exc
    return decision,raws[-1],a.usage
