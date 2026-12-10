import json,re
from pydantic import ValidationError
from src.models.schemas import GenerationResult, Check
from pydantic import BaseModel, ConfigDict, Field
class ModelPayload(BaseModel):
    model_config=ConfigDict(extra="forbid")
    checks:list[Check]
    clarification_questions:list[str]
    hypotheses:list[str]
    uncovered_requirement_ids:list[str]
    errors:list[str]
from src.orchestration.llm import LocalAgent
BASE='Отвечай на русском. Не добавляй бизнес-логику, которой нет в требованиях. Заполни все поля каждого сценария, обязательно укажи requirement_ids. Возвращай проверки в checks, не подменяй их списком errors. Подтверждённое маркируй SUPPORTED, неизвестное NEEDS_CLARIFICATION или HYPOTHESIS. Поля пиши кратко.'
class StructuredOutputError(ValueError):
    def __init__(self,message,raw,usage): super().__init__(message); self.raw_responses=raw; self.usage=usage
def brief(r): return {k:r[k] for k in ('dataset_id','module','complexity','description','requirements','known_gaps') if k in r}
def create_agent(config,name,role): return LocalAgent(config,name,BASE+' '+role)
def payload(s):
    s=re.sub(r'^```(?:json)?\s*|\s*```$','',s.strip(),flags=re.I); a=s.find('{'); b=s.rfind('}')
    if a<0 or b<a: raise ValueError('Ответ не содержит JSON-объекта')
    return s[a:b+1]
async def invoke(agent,prompt,dataset_id,method,expect_checks=True):
    raws=[]; errors=[]; schema=ModelPayload.model_json_schema()
    for _ in range(2):
        try:
            raw=await agent.run(prompt+('\nИсправь предыдущую ошибку формата: '+errors[-1] if errors else ''),schema)
            raws.append(raw)
        except Exception as exc:
            exc.raw_responses=raws
            exc.usage=agent.usage
            exc.partial_raw_responses={'agent_attempts':raws}
            exc.partial_usages={'agent':agent.usage}
            raise
        try:
            obj=ModelPayload.model_validate_json(payload(raw))
            if expect_checks and not obj.checks: raise ValueError('checks пуст; верни конкретные проверяемые сценарии с заполненными обязательными полями')
            return GenerationResult(dataset_id=dataset_id,method=method,**obj.model_dump()),raw
        except (ValueError,json.JSONDecodeError,ValidationError,TypeError) as exc: errors.append(str(exc))
    exc=StructuredOutputError('Структурированный ответ не прошёл проверку после одной повторной попытки: '+'; '.join(errors),raws,agent.usage);exc.invalid_response_attempts=len(raws);raise exc
