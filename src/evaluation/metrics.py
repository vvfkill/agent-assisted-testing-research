from collections import Counter
def pct(a,b):return None if not b else 100*a/b
def structural(result,nreq,valid_ids):
 checks=result.get('checks',[]);n=len(checks);seen={rid for c in checks for rid in c.get('requirement_ids',[])};keys=[(c.get('title','').strip().casefold(),c.get('action','').strip().casefold(),c.get('expected_result','').strip().casefold()) for c in checks]
 dup=sum(v-1 for v in Counter(keys).values() if v>1);hyp=sum(c.get('status')=='HYPOTHESIS' for c in checks)
 return {'requirement_coverage_pct':pct(len(seen&valid_ids),nreq),'covered_requirement_ids':sorted(seen&valid_ids),'uncovered_requirement_ids':sorted(valid_ids-seen),'unknown_requirement_ids':sorted(seen-valid_ids),'check_count':n,'exact_duplicates_pct':pct(dup,n),'hypothesis_checks_pct':pct(hyp,n),'checks_missing_expected_result':sum(not c.get('expected_result','').strip() for c in checks),'reference_completeness_pct':None,'correctness_pct':None,'clarification_recall_pct':None,'metric_status':'Только структурная автоматическая оценка; семантика не проверена'}
