import json
from pathlib import Path
from src.evaluation.metrics import structural
ROOT=Path(__file__).resolve().parents[2]
def evaluate_all(experiment_id='pilot_v2'):
 out=ROOT/'results/evaluated'/experiment_id;out.mkdir(parents=True,exist_ok=True);n=0
 for p in (ROOT/'results/raw'/experiment_id).glob('*.json'):
  try:d=json.loads(p.read_text(encoding='utf-8'))
  except Exception:continue
  if d.get('status')!='completed':continue
  req=json.loads((ROOT/'datasets/requirements'/f"{d['dataset_id']}.json").read_text(encoding='utf-8'));ids={x['id'] for x in req['requirements']}
  m=structural(d['result'],len(ids),ids);m.update({k:d.get('timing',{}).get(k) for k in ('generation_seconds','human_active_seconds','waiting_seconds','review_seconds','correction_seconds','wall_seconds')});m['total_seconds']=sum(m[k] for k in ('generation_seconds','review_seconds','correction_seconds')) if all(isinstance(m.get(k),(int,float)) for k in ('generation_seconds','review_seconds','correction_seconds')) else None
  for k in ('calls','input_tokens','output_tokens'):m['llm_'+k]=d.get('usage',{}).get(k)
  ref=json.loads((ROOT/'datasets/reference'/f"{d['dataset_id']}.json").read_text(encoding='utf-8'));m['reference_version']=ref.get('reference_version');m['reference_approval_status']=ref.get('approval_status')
  llmpath=out/f"llm_{d['run_id']}.json"
  if llmpath.exists():
   llm=json.loads(llmpath.read_text(encoding='utf-8'));a=llm.get('assessment')
   if a:
    m['reference_completeness_pct']=100*len(set(a['reference_matches']))/len(ref['checks']) if ref['checks'] else None
    m['correctness_pct']=100*len(set(a['valid_candidate_check_ids']))/len(d['result'].get('checks',[])) if d['result'].get('checks') else None
    duplicate_ids={x for pair in a['duplicate_candidate_check_pairs'] for x in pair}
    m['exact_or_semantic_duplicates_pct']=100*len(duplicate_ids)/len(d['result'].get('checks',[])) if d['result'].get('checks') else None
    m['unsupported_checks_pct']=100*len(set(a['unsupported_candidate_check_ids']))/len(d['result'].get('checks',[])) if d['result'].get('checks') else None
    m['clarification_recall_pct']=100*len(set(a['matched_reference_question_ids']))/len(ref['clarification_questions']) if ref['clarification_questions'] else None
    m['llm_assessment_type']='Предварительная LLM-оценка, не экспертная'
  outd={'run_id':d['run_id'],'experiment_id':experiment_id,'dataset_id':d['dataset_id'],'method':d['method'],'replicate':d['replicate'],'metrics':m,'expert_assessment':None,'llm_assessment':None}
  (out/f"{d['run_id']}.json").write_text(json.dumps(outd,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');n+=1
 return n
