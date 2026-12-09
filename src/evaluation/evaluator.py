import json
from pathlib import Path
from src.evaluation.metrics import structural
ROOT=Path(__file__).resolve().parents[2]
def evaluate_all():
 out=ROOT/'results/evaluated';out.mkdir(parents=True,exist_ok=True);n=0
 for p in (ROOT/'results/raw').glob('*.json'):
  try:d=json.loads(p.read_text(encoding='utf-8'))
  except Exception:continue
  if d.get('status')!='completed':continue
  req=json.loads((ROOT/'datasets/requirements'/f"{d['dataset_id']}.json").read_text(encoding='utf-8'));ids={x['id'] for x in req['requirements']}
  m=structural(d['result'],len(ids),ids);m.update({k:d.get('timing',{}).get(k) for k in ('generation_seconds','human_active_seconds','waiting_seconds','review_seconds','correction_seconds','wall_seconds')});m['total_seconds']=sum(m[k] for k in ('generation_seconds','review_seconds','correction_seconds')) if all(isinstance(m.get(k),(int,float)) for k in ('generation_seconds','review_seconds','correction_seconds')) else None
  for k in ('calls','input_tokens','output_tokens'):m['llm_'+k]=d.get('usage',{}).get(k)
  ref=json.loads((ROOT/'datasets/reference'/f"{d['dataset_id']}.json").read_text(encoding='utf-8'));m['reference_version']=ref.get('reference_version');m['reference_approval_status']=ref.get('approval_status')
  outd={'run_id':d['run_id'],'dataset_id':d['dataset_id'],'method':d['method'],'replicate':d['replicate'],'metrics':m,'expert_assessment':None,'llm_assessment':None}
  (out/f"{d['run_id']}.json").write_text(json.dumps(outd,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');n+=1
 return n
