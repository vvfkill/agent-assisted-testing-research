"""Предварительная LLM-оценка; не является независимым экспертным заключением."""
import json,re
from pathlib import Path
from pydantic import BaseModel,ConfigDict,Field
from src.orchestration.runner import ROOT,load_config
from src.orchestration.llm import LocalAgent

class EvaluationPayload(BaseModel):
    model_config=ConfigDict(extra='forbid')
    matched_reference_ids:list[str]=Field(min_length=1)
    valid_check_ids:list[str]=Field(min_length=1)
    unsupported_check_ids:list[str]
    duplicate_check_pairs:list[list[str]]
    matched_question_ids:list[str]
    rationales:dict[str,str]=Field(min_length=1)

def parse_json(raw):
    raw=re.sub(r'^```(?:json)?\s*|\s*```$','',raw.strip(),flags=re.I);a=raw.find('{');b=raw.rfind('}')
    if a<0 or b<a:raise ValueError('Оценщик не вернул JSON')
    return EvaluationPayload.model_validate_json(raw[a:b+1])

async def evaluate_with_llm():
    c=load_config();outdir=ROOT/'results/evaluated';outdir.mkdir(parents=True,exist_ok=True);done=0
    for p in (ROOT/'results/raw').glob('*.json'):
        d=json.loads(p.read_text(encoding='utf-8'))
        if d.get('status')!='completed':continue
        outpath=outdir/f"llm_{d['run_id']}.json"
        if outpath.exists():continue
        req=json.loads((ROOT/'datasets/requirements'/f"{d['dataset_id']}.json").read_text(encoding='utf-8'))
        ref=json.loads((ROOT/'datasets/reference'/f"{d['dataset_id']}.json").read_text(encoding='utf-8'))
        agent=LocalAgent(c,'LLMEvaluator','Ты проводишь только предварительную автоматизированную семантическую оценку. Ты не независимый эксперт. Сопоставляй атомарные условия и ожидаемые результаты; не основывай решение только на совпадении текста или ID. Не меняй эталон.')
        prompt=('Требования:\n'+json.dumps(req['requirements'],ensure_ascii=False)+'\nЧек-лист-кандидат:\n'+json.dumps(d['result'].get('checks',[]),ensure_ascii=False)+'\nЧерновой эталон (статус '+ref['approval_status']+'):\n'+json.dumps(ref['checks'],ensure_ascii=False)+'\nЭталонные вопросы:\n'+json.dumps(ref['clarification_questions'],ensure_ascii=False)+'\nНе возвращай пустые списки matched_reference_ids и valid_check_ids: сравни все проверки и укажи хотя бы одно обоснованное совпадение. Верни идентификаторы сопоставленных эталонных проверок (каждую максимум один раз), корректных проверок, неподтверждённых проверок, пар семантических дубликатов, сопоставленных вопросов и краткие обоснования по ID.')
        raws=[];errors=[];payload=None
        for _ in range(2):
            raw=await agent.run(prompt+('\nИсправь формат: '+errors[-1] if errors else ''),EvaluationPayload.model_json_schema());raws.append(raw)
            try:payload=parse_json(raw);break
            except Exception as e:errors.append(str(e))
        result={'run_id':d['run_id'],'assessment_type':'LLM_PRELIMINARY','independent_expert':False,'reference_approval_status':ref['approval_status'],'model':c['ollama']['model'],'assessment':payload.model_dump() if payload else None,'errors':errors,'usage':{'calls':agent.usage.calls,'input_tokens':agent.usage.input_tokens,'output_tokens':agent.usage.output_tokens,'generation_seconds':agent.usage.generation_seconds},'raw_responses':raws}
        outpath.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');done+=1
    return done
