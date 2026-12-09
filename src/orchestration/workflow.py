from src.agents.requirements_agent import analyze
from src.agents.functional_agent import generate
from src.agents.negative_agent import generate as negative
from src.agents.coverage_agent import complete
from src.agents.review_agent import review
from src.models.schemas import GenerationResult

def merge(dataset_id,parts):
 checks=[];seen=set();questions=[];hypotheses=[];uncovered=[]
 for p in parts:
  for c in p.checks:
   k=(c.action.casefold().strip(),c.expected_result.casefold().strip())
   if k not in seen: checks.append(c);seen.add(k)
  questions+=p.clarification_questions; hypotheses+=p.hypotheses; uncovered+=p.uncovered_requirement_ids
 for i,check in enumerate(checks,1): check.id=f'MA-{i:03d}'
 return GenerationResult(dataset_id=dataset_id,method='multi-agent',checks=checks,clarification_questions=list(dict.fromkeys(questions)),hypotheses=list(dict.fromkeys(hypotheses)),uncovered_requirement_ids=list(dict.fromkeys(uncovered)))
async def run(c,r,no_review=False):
 raw={};usages={}
 try:
  a,txt,u=await analyze(c,r);raw['requirements_agent']=txt;usages['requirements_agent']=u
  f,txt,u=await generate(c,r,a.model_dump());raw['functional_agent']=txt;usages['functional_agent']=u
  n,txt,u=await negative(c,r,a.model_dump());raw['negative_agent']=txt;usages['negative_agent']=u
  d=merge(r['dataset_id'],[f,n])
  cov,txt,u=await complete(c,r,d.model_dump());raw['coverage_agent']=txt;usages['coverage_agent']=u
  d=merge(r['dataset_id'],[d,cov]);raw['pre_review']=d.model_dump()
  if no_review:return d,raw,usages
  result,txt,u=await review(c,r,d.model_dump());raw['review_agent']=txt;usages['review_agent']=u
  return result,raw,usages
 except Exception as exc:
  raw.update({f'ошибка_{i+1}':v for i,v in enumerate(getattr(exc,'raw_responses',[]))})
  current=getattr(exc,'usage',None)
  if current is not None:usages['ошибочный_этап']=current
  exc.partial_raw_responses=raw;exc.partial_usages=usages
  raise
