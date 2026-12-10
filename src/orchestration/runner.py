import asyncio,hashlib,json,subprocess,time,uuid
from datetime import datetime,timezone
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[2]
def load_config():return yaml.safe_load((ROOT/'config/experiment.yaml').read_text(encoding='utf-8'))
def load_requirements(d):return json.loads((ROOT/'datasets/requirements'/f'{d}.json').read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def revision():
 try:return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,stderr=subprocess.DEVNULL).strip()
 except Exception:return None
def usage_total(usages):
 vals=list(usages.values());return {'calls':sum(v.calls for v in vals),'input_tokens':sum(v.input_tokens for v in vals if v.input_tokens is not None) if any(v.input_tokens is not None for v in vals) else None,'output_tokens':sum(v.output_tokens for v in vals if v.output_tokens is not None) if any(v.output_tokens is not None for v in vals) else None,'generation_seconds':sum(v.generation_seconds for v in vals)}
async def execute(d,method,rep=1,experiment_id='pilot_v2'):
 from src.baselines.single_prompt import run as single
 from src.baselines.sequential_prompt import run as sequential
 from src.orchestration.workflow import run as multi
 c=load_config();r=load_requirements(d); dest=ROOT/'results/raw'/experiment_id;dest.mkdir(parents=True,exist_ok=True)
 runid=f'{d}_{method}_r{rep}_{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")}_{uuid.uuid4().hex[:6]}';path=dest/f'{runid}.json'
 ref=json.loads((ROOT/'datasets/reference'/f'{d}.json').read_text(encoding='utf-8'))
 data={'run_id':runid,'experiment_id':experiment_id,'status':'running','dataset_id':d,'method':method,'replicate':rep,'result':None,'raw_responses':{},'usage':{'calls':0,'input_tokens':None,'output_tokens':None},'timing':{'generation_seconds':0.0,'human_active_seconds':None,'waiting_seconds':None,'review_seconds':None,'correction_seconds':None},'metadata':{'model':c['ollama']['model'],'host':c['ollama']['host'],'temperature':c['ollama']['temperature'],'seed':c['ollama'].get('seed'),'max_tokens':c['ollama']['max_tokens'],'context_tokens':c['ollama']['context_tokens'],'thinking':c['ollama']['thinking'],'dataset_sha256':sha(ROOT/'datasets/requirements'/f'{d}.json'),'config_sha256':sha(ROOT/'config/experiment.yaml'),'reference_version':ref.get('reference_version'),'git_commit':revision(),'started_at':datetime.now(timezone.utc).isoformat()}}
 path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); started=time.monotonic()
 try:
  if method=='single-prompt': result,raw,usages=await single(c,r)
  elif method=='sequential-prompt': result,raw,usages=await sequential(c,r)
  elif method=='multi-agent': result,raw,usages=await multi(c,r)
  elif method=='multi-agent-no-review': result,raw,usages=await multi(c,r,True)
  else:raise ValueError(f'Неизвестный метод: {method}')
  covered={rid for check in result.checks for rid in check.requirement_ids};known={item['id'] for item in r['requirements']}
  result.uncovered_requirement_ids=sorted(known-covered)
  data['result']=result.model_dump();data['raw_responses']=raw;data['usage']=usage_total(usages);data['usage']['per_agent']={n:{'calls':u.calls,'input_tokens':u.input_tokens,'output_tokens':u.output_tokens,'generation_seconds':u.generation_seconds,'calls_detail':u.call_records} for n,u in usages.items()};data['timing']['generation_seconds']=data['usage']['generation_seconds'];data['status']='completed'
 except Exception as e:
  data['status']='failed';data['error_type']=type(e).__name__;data['error']=str(e);data['invalid_response_attempts']=getattr(e,'invalid_response_attempts',0);data['raw_responses'].update(getattr(e,'partial_raw_responses',{}))
  failed_usages=getattr(e,'partial_usages',{})
  if failed_usages:
   data['usage']=usage_total(failed_usages);data['usage']['per_agent']={n:{'calls':u.calls,'input_tokens':u.input_tokens,'output_tokens':u.output_tokens,'generation_seconds':u.generation_seconds,'calls_detail':u.call_records} for n,u in failed_usages.items()};data['timing']['generation_seconds']=data['usage']['generation_seconds']
 finally:
  data['timing']['wall_seconds']=time.monotonic()-started;data['metadata']['ended_at']=datetime.now(timezone.utc).isoformat();path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(f"{data['status'].upper()}: {runid}; вызовов={data['usage']['calls']}; время={data['timing']['wall_seconds']:.1f} с")
 if data['status']=='failed':print('Ошибка: '+data.get('error',''))
 return data

def exists(d,m,r,experiment_id):
 attempts=0
 for p in (ROOT/'results/raw'/experiment_id).glob('*.json'):
  try:x=json.loads(p.read_text(encoding='utf-8'))
  except Exception:continue
  if (x.get('dataset_id'),x.get('method'),x.get('replicate'))==(d,m,r):
   if x.get('status')=='completed':return True
   attempts+=1
 return attempts>=load_config()['ollama'].get('max_attempts_per_case',2)
async def resume_pending_reviews(experiment_id='pilot_v2'):
 from src.orchestration.workflow import apply_review
 pending=[]
 for path in (ROOT/'results/raw'/experiment_id).glob('*.json'):
  try:data=json.loads(path.read_text(encoding='utf-8'))
  except Exception:continue
  if data.get('status')=='failed' and data.get('method')=='multi-agent' and 'pre_review' in data.get('raw_responses',{}) and data['raw_responses']['pre_review'].get('checks') and all(k in data['raw_responses'] for k in ('requirements_agent','functional_agent','negative_agent','coverage_agent')): pending.append((path,data))
 for path,data in pending:
  config=load_config();requirements=load_requirements(data['dataset_id']);draft=data['raw_responses']['pre_review'];started=time.monotonic()
  try:
   result,raw,usage=await apply_review(config,requirements,draft)
   data['result']=result.model_dump();data['raw_responses']['review_agent']=raw;data['status']='completed';data.pop('error',None);data.pop('error_type',None)
   old=data.get('usage',{});per=old.get('per_agent',{});per['review_agent']={'calls':usage.calls,'input_tokens':usage.input_tokens,'output_tokens':usage.output_tokens,'generation_seconds':usage.generation_seconds,'calls_detail':usage.call_records}
   data['usage']['per_agent']=per;data['usage']['calls']=old.get('calls',0)+usage.calls
   for token in ('input_tokens','output_tokens'):
    val=usage.input_tokens if token=='input_tokens' else usage.output_tokens
    if val is not None:data['usage'][token]=(old.get(token) or 0)+val
   data['usage']['generation_seconds']=old.get('generation_seconds',0)+usage.generation_seconds
   covered={rid for check in result.checks for rid in check.requirement_ids};known={x['id'] for x in requirements['requirements']};result.uncovered_requirement_ids=sorted(known-covered);data['result']=result.model_dump()
   data['timing']['generation_seconds']=data['usage']['generation_seconds'];data['timing']['wall_seconds']=data['timing'].get('wall_seconds',0)+time.monotonic()-started
   data['recovery']={'stage':'ReviewAgent','resumed_at':datetime.now(timezone.utc).isoformat(),'prior_failure_retained':True}
  except Exception as exc:data['recovery']={'stage':'ReviewAgent','resumed_at':datetime.now(timezone.utc).isoformat(),'error':str(exc)}
  path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
  print(f"Восстановление ReviewAgent: {data['status']} {data['run_id']}")
 return len(pending)

async def run_experiment(mode='pilot',dataset=None,method=None,resume=False,experiment_id=None,replicate=None):
 c=load_config()
 experiment_id=experiment_id or ('pilot_v2' if mode=='pilot' else 'full_v1')
 if not experiment_id or '/' in experiment_id or experiment_id.startswith('.'):raise ValueError('Некорректный experiment-id')
 if resume: await resume_pending_reviews(experiment_id)
 if dataset:ds=[dataset];ms=[method or 'multi-agent'];replicates=[replicate or 1]
 elif mode=='pilot':ds=c['experiment']['pilot_datasets'];ms=c['experiment']['pilot_methods'];replicates=[1]
 else:ds=c['experiment']['full_datasets'];ms=c['experiment']['full_methods'];replicates=list(range(1,c['experiment']['repeats']+1))
 if replicate is not None and (not isinstance(replicate,int) or replicate<1 or replicate>c['experiment']['repeats']):raise ValueError(f'Некорректный replicate: {replicate}')
 total=len(ds)*len(ms)*len(replicates);fail=0;print(f'Эксперимент {mode}: {total} запусков')
 for d in ds:
  for m in ms:
   for r in replicates:
    if resume and exists(d,m,r,experiment_id):print(f'Пропуск завершённого или исчерпавшего лимит запуска: {d} / {m} / {r}');continue
    fail+=int((await execute(d,m,r,experiment_id))['status']!='completed')
 print(f'Успешно: {total-fail}/{total}; ошибок: {fail}');return fail
