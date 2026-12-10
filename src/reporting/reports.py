import json, uuid, os, random
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]

def report(experiment_id='pilot_v2',source_experiment_id=None):
 os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'results/.matplotlib-cache'))
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 source_experiment_id=source_experiment_id or experiment_id
 out=ROOT/'results/evaluated'/source_experiment_id; dest=ROOT/'results/experiments'/experiment_id; dest.mkdir(parents=True,exist_ok=True)
 rows=[]
 for p in out.glob('*.json'):
  try:d=json.loads(p.read_text(encoding='utf-8'))
  except Exception:continue
  if {'run_id','dataset_id','method','replicate','metrics'}<=set(d): rows.append({'run_id':d['run_id'],'dataset_id':d['dataset_id'],'method':d['method'],'replicate':d['replicate'],**d['metrics']})
 raw=[]
 for p in (ROOT/'results/raw'/source_experiment_id).glob('*.json'):
  try:raw.append(json.loads(p.read_text(encoding='utf-8')))
  except Exception:pass
 if not rows:
  failed=[x for x in raw if x.get('status')=='failed'];calls=[c for x in raw for a in x.get('usage',{}).get('per_agent',{}).values() for c in a.get('calls_detail',[])]
  metadata={'experiment_id':experiment_id,'source_experiment_id':source_experiment_id,'successful_runs':0,'failed_runs':len(failed),'llm_calls_all_attempts':sum(x.get('usage',{}).get('calls',0) for x in raw),'llm_failed_calls':sum(c.get('status') in ('failed','timeout') for c in calls) if calls else None,'invalid_response_attempts':sum(x.get('invalid_response_attempts',0) for x in raw) if all('invalid_response_attempts' in x for x in raw) else None,'llm_input_tokens_all_attempts':(sum(x['usage']['input_tokens'] for x in raw if x.get('usage',{}).get('input_tokens') is not None) or None),'llm_output_tokens_all_attempts':(sum(x['usage']['output_tokens'] for x in raw if x.get('usage',{}).get('output_tokens') is not None) or None),'generation_seconds_all_attempts':sum(x['usage']['generation_seconds'] for x in raw) if all(x.get('usage',{}).get('generation_seconds') is not None for x in raw) else None}
  (dest/'experiment_metadata.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
  in_tokens=str(metadata['llm_input_tokens_all_attempts']) if metadata['llm_input_tokens_all_attempts'] is not None else 'нет данных';out_tokens=str(metadata['llm_output_tokens_all_attempts']) if metadata['llm_output_tokens_all_attempts'] is not None else 'нет данных';failed_calls=str(metadata['llm_failed_calls']) if metadata['llm_failed_calls'] is not None else 'не записано';invalid_responses=str(metadata['invalid_response_attempts']) if metadata['invalid_response_attempts'] is not None else 'не записано';generation_time=f'{metadata["generation_seconds_all_attempts"]:.3f} с' if metadata['generation_seconds_all_attempts'] is not None else 'неполные данные'
  (dest/'report.md').write_text(f'# Отчёт {experiment_id}\n\nЗавершённых результатов: 0; сохранённых неудачных запусков: {len(failed)}.\n\nУчтено вызовов LLM (включая неудачные): {metadata["llm_calls_all_attempts"]}; неудачных вызовов: {failed_calls}; токены вход/выход: {in_tokens}/{out_tokens}; время генерации: {generation_time}.\n\nСодержательные метрики отсутствуют.\n',encoding='utf-8');return 0
 df=pd.DataFrame(rows);df.to_csv(dest/'detailed_results.csv',index=False)
 nums=[x for x in df.select_dtypes('number').columns if x!='replicate'];df.groupby('method')[nums].agg(['mean','median','std','min','max']).to_csv(dest/'summary.csv')
 compact=[]
 for method in sorted(df.method.unique()):
  successful=df[df.method==method];attempts=[x for x in raw if x.get('method')==method]
  compact.append({'method':method,'successful_runs':len(successful),'failed_attempts':sum(x.get('status')=='failed' for x in attempts),'checks_mean':successful['check_count'].mean(),'structural_coverage_mean_pct':successful['requirement_coverage_pct'].mean(),'generation_seconds_mean':successful['generation_seconds'].mean(),'llm_calls_all_attempts':sum(x.get('usage',{}).get('calls',0) for x in attempts),'input_tokens_all_attempts':sum(x['usage']['input_tokens'] for x in attempts if x.get('usage',{}).get('input_tokens') is not None) if any(x.get('usage',{}).get('input_tokens') is not None for x in attempts) else None,'output_tokens_all_attempts':sum(x['usage']['output_tokens'] for x in attempts if x.get('usage',{}).get('output_tokens') is not None) if any(x.get('usage',{}).get('output_tokens') is not None for x in attempts) else None,'reference_status':';'.join(sorted({x.get('reference_approval_status') for x in successful.to_dict('records') if x.get('reference_approval_status')}))})
 pd.DataFrame(compact).to_csv(dest/'publication_comparison.csv',index=False)
 ch=dest/'charts';ch.mkdir(exist_ok=True)
 spec={'requirements_coverage':('requirement_coverage_pct','Структурное покрытие требований, %'),'scenarios_completeness':('reference_completeness_pct','Полнота по эталону, %'),'correctness':('correctness_pct','Предварительная корректность, %'),'duplicates':('exact_or_semantic_duplicates_pct','Дубликаты, %'),'unsupported_checks':('hypothesis_checks_pct','Проверки со статусом гипотезы, %'),'clarification_questions':('clarification_recall_pct','Вопросы, %'),'execution_time':('generation_seconds','Время генерации, с.'),'token_consumption':('llm_input_tokens','Входные токены')}
 plt.rcParams.update({'font.size':8,'axes.labelsize':8,'axes.titlesize':9,'xtick.labelsize':7,'ytick.labelsize':7,'axes.spines.top':False,'axes.spines.right':False,'font.family':'DejaVu Sans'})
 fills=['#111111','#666666','#aaaaaa','#dddddd']; hatches=['///','\\\\','xx','..']
 for name,(col,label) in spec.items():
  if col not in df: continue
  x=df.dropna(subset=[col]);
  if x.empty: continue
  agg=x.groupby('method')[col].mean();err=x.groupby('method')[col].std().fillna(0).reindex(agg.index);fig,ax=plt.subplots(figsize=(5.7,3.3));bars=ax.bar(range(len(agg)),agg.values,yerr=err.values,capsize=2,color=[fills[i%len(fills)] for i in range(len(agg))],edgecolor='black',linewidth=.6,error_kw={'elinewidth':.7,'ecolor':'black'})
  for i,bar in enumerate(bars): bar.set_hatch(hatches[i%len(hatches)])
  ax.set_xticks(range(len(agg)),agg.index,rotation=12,ha='right');ax.set_ylabel(label);ax.set_title(label);ax.grid(axis='y',color='#cccccc',linewidth=.45);ax.set_axisbelow(True);fig.tight_layout();fig.savefig(ch/f'{name}.png',dpi=300);plt.close(fig)
 llm_files=list(out.glob('llm_*.json'));llm_valid=0;llm_invalid=0
 for path in llm_files:
  try:item=json.loads(path.read_text(encoding='utf-8'))
  except Exception:llm_invalid+=1;continue
  if item.get('assessments') and not item.get('errors'):llm_valid+=1
  else:llm_invalid+=1
 completed=[x for x in raw if x.get('status')=='completed'];failed=[x for x in raw if x.get('status')=='failed']
 call_records=[call for run in raw for agent in run.get('usage',{}).get('per_agent',{}).values() for call in agent.get('calls_detail',[])]
 metadata={'experiment_id':experiment_id,'source_experiment_id':source_experiment_id,'model':completed[0].get('metadata',{}).get('model') if completed else None,'successful_runs':len(completed),'failed_runs':len(failed),'methods':sorted(df.method.unique().tolist()),'run_ids':[x.get('run_id') for x in completed],'tokens_available':sum(x.get('usage',{}).get('input_tokens') is not None and x.get('usage',{}).get('output_tokens') is not None for x in completed),'llm_calls_all_attempts':sum(x.get('usage',{}).get('calls',0) for x in raw),'llm_failed_calls':sum(c.get('status') in ('failed','timeout') for c in call_records) if call_records else None,'invalid_response_attempts':sum(x.get('invalid_response_attempts',0) for x in raw) if all('invalid_response_attempts' in x for x in raw) else None,'llm_input_tokens_all_attempts':(sum(x['usage']['input_tokens'] for x in raw if x.get('usage',{}).get('input_tokens') is not None) or None),'llm_output_tokens_all_attempts':(sum(x['usage']['output_tokens'] for x in raw if x.get('usage',{}).get('output_tokens') is not None) or None),'generation_seconds_all_attempts':sum(x['usage']['generation_seconds'] for x in raw) if all(x.get('usage',{}).get('generation_seconds') is not None for x in raw) else None,'reference_statuses':sorted({x.get('reference_approval_status') for x in rows if x.get('reference_approval_status')})}
 (dest/'experiment_metadata.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 in_tokens=str(metadata['llm_input_tokens_all_attempts']) if metadata['llm_input_tokens_all_attempts'] is not None else 'нет данных'
 out_tokens=str(metadata['llm_output_tokens_all_attempts']) if metadata['llm_output_tokens_all_attempts'] is not None else 'нет данных'
 failed_calls=str(metadata['llm_failed_calls']) if metadata['llm_failed_calls'] is not None else 'не записано'
 invalid_responses=str(metadata['invalid_response_attempts']) if metadata['invalid_response_attempts'] is not None else 'не записано'
 generation_time=f'{metadata["generation_seconds_all_attempts"]:.3f} с' if metadata['generation_seconds_all_attempts'] is not None else 'неполные данные'
 lines=[f'# Отчёт {experiment_id}', '',f'Эксперимент: `{experiment_id}`. Источник данных: `{source_experiment_id}`.','',f'Успешные запуски: {len(completed)}; сохранённые неудачные попытки: {len(failed)}.',f'Предварительная LLM-оценка: валидных результатов {llm_valid}/{len(llm_files)}, невалидных {llm_invalid}; экспертной оценкой не является.',f'Статусы эталонов: {", ".join(metadata["reference_statuses"]) or "нет"}. Результаты по неутверждённым эталонам не рассчитываются.',f'Суммарно зафиксировано {metadata["llm_calls_all_attempts"]} вызовов, включая неудачные; неудачных вызовов: {failed_calls}; невалидных ответов генерации: {invalid_responses}; входных/выходных токенов: {in_tokens}/{out_tokens}; время генерации: {generation_time}.','','Структурное покрытие рассчитано по явным requirement_ids и не подтверждает корректность сценариев. Выводы об эффективности методов по Pilot не формулируются.','','Компактное сравнение: `publication_comparison.csv`; сводные таблицы и графики находятся рядом.']
 if not df['correctness_pct'].notna().any(): lines.insert(-2,'Содержательные метрики отсутствуют: оценка заблокирована до ручной проверки и утверждения эталонов.')
 (dest/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8');return len(df)

def export_expert(experiment_id='pilot_v2',limit_per_method=3,seed=20261210):
 """Export a compact blind sample; key is private and ignored by Git."""
 selected=[]
 for p in sorted((ROOT/'results/raw'/experiment_id).glob('*.json')):
  try:d=json.loads(p.read_text(encoding='utf-8'))
  except Exception:continue
  if d.get('status')=='completed':
   for c in d.get('result',{}).get('checks',[]):selected.append((d,c))
 rng=random.Random(seed);by_method={}
 for d,c in selected:by_method.setdefault(d['method'],[]).append((d,c))
 rows=[];key={}
 for method,items in sorted(by_method.items()):
  rng.shuffle(items)
  for d,c in items[:limit_per_method]:
   code=uuid.uuid4().hex[:12];key[code]={'run_id':d['run_id'],'method':method,'check_id':c['id']}
   rows.append({'blind_code':code,'dataset_id':d['dataset_id'],'title':c['title'],'type':c['type'],'preconditions':c['preconditions'],'action':c['action'],'expected_result':c['expected_result'],'requirement_ids':';'.join(c['requirement_ids']),'expert_correctness':'','expert_expected_result':'','expert_reference_match':'','expert_duplicate_group':'','expert_notes':''})
 dest=ROOT/'results/experiments'/experiment_id;dest.mkdir(parents=True,exist_ok=True);cols=['blind_code','dataset_id','title','type','preconditions','action','expected_result','requirement_ids','expert_correctness','expert_expected_result','expert_reference_match','expert_duplicate_group','expert_notes'];pd.DataFrame(rows,columns=cols).to_csv(dest/'blinded_expert_sample.csv',index=False)
 private=ROOT/'results/private'/experiment_id;private.mkdir(parents=True,exist_ok=True);(private/'blinding_key.json').write_text(json.dumps(key,indent=2)+'\n',encoding='utf-8');return len(rows)
