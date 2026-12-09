"""Предварительная LLM-оценка, не являющаяся независимой экспертной оценкой."""
import json,re
from pathlib import Path
from pydantic import BaseModel,ConfigDict,Field
from src.orchestration.runner import ROOT,load_config
from src.orchestration.llm import LocalAgent

class EvaluationPayload(BaseModel):
    model_config=ConfigDict(extra='forbid')
    reference_matches:dict[str,list[str]]=Field(min_length=1,description='Ключи — ID эталонных проверок; значения — ID покрывающих проверок-кандидатов.')
    valid_candidate_check_ids:list[str]=Field(min_length=1,description='Только ID проверок из переданного чек-листа-кандидата.')
    unsupported_candidate_check_ids:list[str]=Field(description='Только ID проверок-кандидатов, не подтверждённых требованиями.')
    duplicate_candidate_check_pairs:list[list[str]]=Field(description='Пары ID проверок-кандидатов, которые семантически дублируются.')
    matched_reference_question_ids:list[str]=Field(description='Только ID известных эталонных уточняющих вопросов.')
    rationales:dict[str,str]=Field(min_length=1,description='Краткое обоснование сопоставления по ID эталона.')

def parse_json(raw):
    raw=re.sub(r'^```(?:json)?\s*|\s*```$','',raw.strip(),flags=re.I);a=raw.find('{');b=raw.rfind('}')
    if a<0 or b<a:raise ValueError('Оценщик не вернул JSON')
    return EvaluationPayload.model_validate_json(raw[a:b+1])

def validate_domains(payload,reference_ids,question_ids,candidate_ids):
    problems=[]
    if set(payload.reference_matches)-reference_ids:problems.append('reference_matches содержит ID вне эталона')
    if any(not ids or not set(ids)<=candidate_ids for ids in payload.reference_matches.values()):problems.append('reference_matches должен ссылаться только на существующие candidate check IDs')
    if not set(payload.valid_candidate_check_ids)<=candidate_ids:problems.append('valid_candidate_check_ids содержит несуществующий candidate ID')
    if not set(payload.unsupported_candidate_check_ids)<=candidate_ids:problems.append('unsupported_candidate_check_ids содержит несуществующий candidate ID')
    if set(payload.valid_candidate_check_ids)&set(payload.unsupported_candidate_check_ids):problems.append('Одна candidate проверка одновременно valid и unsupported')
    if not set(payload.matched_reference_question_ids)<=question_ids:problems.append('matched_reference_question_ids содержит ID вне списка эталонных вопросов')
    if any(len(pair)!=2 or not set(pair)<=candidate_ids for pair in payload.duplicate_candidate_check_pairs):problems.append('duplicate_candidate_check_pairs должен содержать пары существующих candidate IDs')
    if set(payload.reference_matches)-set(payload.rationales):problems.append('Не хватает обоснований для сопоставленных эталонных проверок')
    if problems:raise ValueError('; '.join(problems))

async def evaluate_with_llm():
    c=load_config();outdir=ROOT/'results/evaluated';outdir.mkdir(parents=True,exist_ok=True);done=0
    for p in (ROOT/'results/raw').glob('*.json'):
        d=json.loads(p.read_text(encoding='utf-8'))
        if d.get('status')!='completed':continue
        outpath=outdir/f"llm_{d['run_id']}.json"
        if outpath.exists():continue
        req=json.loads((ROOT/'datasets/requirements'/f"{d['dataset_id']}.json").read_text(encoding='utf-8'))
        ref=json.loads((ROOT/'datasets/reference'/f"{d['dataset_id']}.json").read_text(encoding='utf-8'))
        candidate=d['result'].get('checks',[]);candidate_ids={x['id'] for x in candidate}
        reference_ids={x['id'] for x in ref['checks']};question_ids={x['id'] for x in ref['clarification_questions']}
        agent=LocalAgent(c,'LLMEvaluator','Проведи только предварительную автоматизированную семантическую оценку. Ты не независимый эксперт. Сопоставляй атомарные условия и ожидаемые результаты, а не только ID. Не меняй эталон.')
        prompt=('Требования:\n'+json.dumps(req['requirements'],ensure_ascii=False)+'\nКандидатские проверки (ID из этого списка используй в valid_candidate_check_ids, unsupported_candidate_check_ids, duplicate_candidate_check_pairs и значениях reference_matches):\n'+json.dumps(candidate,ensure_ascii=False)+'\nЧерновой эталон со статусом '+ref['approval_status']+' (ID из этого списка используй как ключи reference_matches):\n'+json.dumps(ref['checks'],ensure_ascii=False)+'\nЭталонные вопросы (только их ID указывай в matched_reference_question_ids):\n'+json.dumps(ref['clarification_questions'],ensure_ascii=False)+'\nДля каждого совпадения эталона укажи candidate ID и обоснование. Одна кандидатская проверка может покрывать несколько атомарных эталонных проверок, только если шаг и результат это подтверждают. Не возвращай вымышленные ID.')
        raws=[];errors=[];payload=None
        for _ in range(2):
            raw=await agent.run(prompt+('\nИсправь ошибки сопоставления ID: '+errors[-1] if errors else ''),EvaluationPayload.model_json_schema());raws.append(raw)
            try:
                value=parse_json(raw);validate_domains(value,reference_ids,question_ids,candidate_ids);payload=value;break
            except Exception as e:errors.append(str(e))
        result={'run_id':d['run_id'],'assessment_type':'LLM_PRELIMINARY','independent_expert':False,'reference_approval_status':ref['approval_status'],'model':c['ollama']['model'],'assessment':payload.model_dump() if payload else None,'errors':errors,'usage':{'calls':agent.usage.calls,'input_tokens':agent.usage.input_tokens,'output_tokens':agent.usage.output_tokens,'generation_seconds':agent.usage.generation_seconds,'calls_detail':agent.usage.call_records},'raw_responses':raws}
        outpath.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');done+=1
    return done
