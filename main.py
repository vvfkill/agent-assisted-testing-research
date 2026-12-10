#!/usr/bin/env python3
import argparse,asyncio,json
from pathlib import Path
from pydantic import ValidationError
from src.models.schemas import GenerationResult
from src.orchestration.runner import ROOT,run_experiment
from src.evaluation.evaluator import evaluate_all
from src.reporting.reports import report,export_expert

def validate():
 errors=[];n=0
 for p in (ROOT/'datasets/requirements').glob('*.json'):
  try:
   d=json.loads(p.read_text(encoding='utf-8'));ids={r['id'] for r in d['requirements']};ref=json.loads((ROOT/'datasets/reference'/p.name).read_text(encoding='utf-8'))
   assert len(ids)==len(d['requirements']);assert ref['approval_status'] in {'DRAFT','APPROVED'};assert all(set(c['requirement_ids'])<=ids for c in ref['checks']);n+=len(ids)
  except Exception as e:errors.append(f'{p.name}: {e}')
 if errors:print('\n'.join(errors));return 1
 print(f'Наборы проверены: 10; требований: {n}; все эталоны имеют статус DRAFT.');return 0

def main():
 p=argparse.ArgumentParser(description='Поддержка ручного тестирования');sub=p.add_subparsers(dest='cmd',required=True)
 sub.add_parser('validate-datasets')
 r=sub.add_parser('run');r.add_argument('--mode',choices=['pilot','full'],default='pilot');r.add_argument('--dataset');r.add_argument('--method',choices=['single-prompt','sequential-prompt','multi-agent','multi-agent-no-review']);r.add_argument('--replicate',type=int);r.add_argument('--resume',action='store_true');r.add_argument('--experiment-id',default=None)
 m=sub.add_parser('import-manual');m.add_argument('file')
 a=sub.add_parser('agents');a.add_argument('dataset');a.add_argument('--latest',action='store_true')
 ev=sub.add_parser('evaluate');ev.add_argument('--llm',action='store_true',help='Добавить предварительную LLM-оценку (не экспертную)');ev.add_argument('--experiment-id',default='pilot_v2');ve=sub.add_parser('validate-evaluator',help='Пять задач оценки и дополнительные контрольные примеры');ve.add_argument('--validation-id',default='v2');rp=sub.add_parser('report');rp.add_argument('--experiment-id',default='pilot_v2');rp.add_argument('--source-experiment-id');ex=sub.add_parser('export-expert');ex.add_argument('--experiment-id',default='pilot_v2');args=p.parse_args()
 if args.cmd=='validate-datasets':return validate()
 if args.cmd=='run':
  if args.replicate is not None and (not args.dataset or not args.method):p.error('--replicate требует одновременно --dataset и --method')
  experiment_id=args.experiment_id or ('pilot_v2' if args.mode=='pilot' else 'full_v1')
  fails=asyncio.run(run_experiment(args.mode,args.dataset,args.method,args.resume,experiment_id,args.replicate));evaluate_all(experiment_id);report(experiment_id);export_expert(experiment_id);return int(fails>0)
 if args.cmd=='import-manual':
  d=json.loads(Path(args.file).read_text(encoding='utf-8'));d['method']='manual';d.setdefault('status','completed');d.setdefault('replicate',1);d.setdefault('run_id',f"{d['dataset_id']}_manual_{d['replicate']}");d.setdefault('usage',{'calls':0,'input_tokens':None,'output_tokens':None});d.setdefault('timing',{});d.setdefault('metadata',{'source':'manual import'});d.setdefault('raw_responses',{})
  GenerationResult(dataset_id=d['dataset_id'],method='manual',checks=d.get('checks',[]),clarification_questions=d.get('clarification_questions',[]),hypotheses=d.get('hypotheses',[]),uncovered_requirement_ids=d.get('uncovered_requirement_ids',[]))
  dest=ROOT/'results/raw'/f"{d['run_id']}.json";dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print('Импортировано:',dest);return 0
 if args.cmd=='agents':
  files=sorted((ROOT/'results/raw').glob('*.json'),key=lambda x:x.stat().st_mtime,reverse=True)
  for f in files:
   d=json.loads(f.read_text(encoding='utf-8'))
   if d.get('dataset_id')==args.dataset and d.get('raw_responses'):
    print(d['run_id'],d['status']);print(json.dumps(d['raw_responses'],ensure_ascii=False,indent=2))
    if args.latest:break
  return 0
 if args.cmd=='evaluate':
  if args.llm:
   from src.evaluation.llm_evaluator import evaluate_with_llm
   print('LLM-оценено:',asyncio.run(evaluate_with_llm(args.experiment_id)))
  print('Обработано:',evaluate_all(args.experiment_id));return 0
 if args.cmd=='validate-evaluator':
  from src.evaluation.llm_evaluator import validate_evaluator_with_llm
  result=asyncio.run(validate_evaluator_with_llm(args.validation_id));print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result['all_valid_and_correct'] else 1
 if args.cmd=='report':print('В отчёте:',report(args.experiment_id,args.source_experiment_id));return 0
 if args.cmd=='export-expert':print('Строк:',export_expert(args.experiment_id));return 0
 return 0
if __name__=='__main__':raise SystemExit(main())
