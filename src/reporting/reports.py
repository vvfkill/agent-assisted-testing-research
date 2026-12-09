import json,uuid,os
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[2]
def report():
 import matplotlib
 os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'results/.matplotlib-cache'));matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 rows=[]
 for p in (ROOT/'results/evaluated').glob('*.json'):
  try:d=json.loads(p.read_text(encoding='utf-8'))
  except Exception:continue
  rows.append({'run_id':d['run_id'],'dataset_id':d['dataset_id'],'method':d['method'],'replicate':d['replicate'],**d['metrics']})
 dest=ROOT/'results';dest.mkdir(exist_ok=True)
 if not rows:
  (dest/'report.md').write_text('# Отчёт эксперимента\n\nЗавершённые фактические запуски отсутствуют.\n',encoding='utf-8');return 0
 df=pd.DataFrame(rows);df.to_csv(dest/'detailed_results.csv',index=False)
 nums=[x for x in df.select_dtypes('number').columns if x!='replicate'];df.groupby('method')[nums].agg(['mean','median','std','min','max']).to_csv(dest/'summary.csv')
 ch=dest/'charts';ch.mkdir(exist_ok=True);spec={'requirements_coverage':('requirement_coverage_pct','Покрытие требований, %'),'scenarios_completeness':('reference_completeness_pct','Полнота по эталону, %'),'correctness':('correctness_pct','Корректность, %'),'duplicates':('exact_duplicates_pct','Дубликаты, %'),'unsupported_checks':('hypothesis_checks_pct','Гипотезы, %'),'clarification_questions':('clarification_recall_pct','Вопросы, %'),'execution_time':('total_seconds','Время, сек.'),'token_consumption':('llm_input_tokens','Входные токены')}
 plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
 for name,(col,label) in spec.items():
  if col not in df:continue
  x=df.dropna(subset=[col]);
  if x.empty:continue
  ax=x.groupby('method')[col].mean().plot(kind='bar',color='#54748c',figsize=(7,4),rot=0);ax.set_ylabel(label);ax.set_xlabel('Метод');ax.set_title(label);ax.grid(axis='y',alpha=.2);plt.tight_layout();plt.savefig(ch/f'{name}.png',dpi=300);plt.close()
 df['complexity']=df.dataset_id.map(lambda x:json.loads((ROOT/'datasets/requirements'/f'{x}.json').read_text(encoding='utf-8'))['complexity']);x=df.dropna(subset=['requirement_coverage_pct'])
 if not x.empty:
  ax=x.pivot_table(index='complexity',columns='method',values='requirement_coverage_pct',aggfunc='mean').plot(kind='bar',figsize=(7,4),rot=0);ax.set_ylabel('Покрытие требований, %');ax.set_xlabel('Сложность');ax.set_title('Покрытие по сложности');plt.tight_layout();plt.savefig(ch/'complexity_comparison.png',dpi=300);plt.close()
 (dest/'report.md').write_text(f'# Отчёт эксперимента\n\nФактических завершённых запусков: {len(df)}. Содержательная полнота и корректность не оценены; черновые эталоны не являются экспертной разметкой.\n',encoding='utf-8');return len(df)
def export_expert():
 rows=[];key={}
 for p in (ROOT/'results/raw').glob('*.json'):
  try:d=json.loads(p.read_text(encoding='utf-8'))
  except Exception:continue
  if d.get('status')!='completed':continue
  code=uuid.uuid4().hex[:12];key[code]=d['run_id']
  for c in d['result'].get('checks',[]):rows.append({'blind_code':code,'check_id':c['id'],'title':c['title'],'type':c['type'],'preconditions':c['preconditions'],'action':c['action'],'expected_result':c['expected_result'],'requirement_ids':';'.join(c['requirement_ids']),'expert_validity':'','expert_duplicate_of':'','expert_notes':''})
 pd.DataFrame(rows).to_csv(ROOT/'results/expert_review.csv',index=False);(ROOT/'results/evaluated/blinding_key.json').write_text(json.dumps(key,indent=2)+'\n',encoding='utf-8');return len(rows)
