from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
CheckType=Literal['POSITIVE','NEGATIVE','BOUNDARY','BUSINESS_LOGIC','STATE_TRANSITION','INTEGRATION','ACCESS_CONTROL']
Status=Literal['SUPPORTED','NEEDS_CLARIFICATION','HYPOTHESIS']
class StrictModel(BaseModel):
    model_config=ConfigDict(extra='forbid')
class Check(StrictModel):
    id:str; title:str; type:CheckType; preconditions:str; action:str; expected_result:str
    requirement_ids:list[str]=Field(default_factory=list); rationale:str; evidence:str; status:Status
class GenerationResult(StrictModel):
    dataset_id:str; method:str; checks:list[Check]=Field(default_factory=list)
    clarification_questions:list[str]=Field(default_factory=list); hypotheses:list[str]=Field(default_factory=list)
    uncovered_requirement_ids:list[str]=Field(default_factory=list); errors:list[str]=Field(default_factory=list)
class RequirementSet(StrictModel):
    dataset_id:str; module:str; complexity:str; description:str; requirements:list[dict]
    business_rules:list[str]=Field(default_factory=list); constraints:list[str]=Field(default_factory=list); known_gaps:list[str]=Field(default_factory=list)
