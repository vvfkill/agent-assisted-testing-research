import asyncio, time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
@dataclass
class Usage:
    calls:int=0; input_tokens:int|None=None; output_tokens:int|None=None; generation_seconds:float=0.0
    call_records:list[dict]=field(default_factory=list)
class LocalAgent:
    def __init__(self,config,name,instructions):
        c=config['ollama']; self.model=c['model']; self.host=c['host']; self.timeout=c['timeout_seconds']
        self.temperature=c['temperature']; self.max_tokens=c['max_tokens']; self.seed=c.get('seed')
        self.context_tokens=c.get('context_tokens',4096); self.name=name; self.instructions=instructions; self.usage=Usage()
    async def run(self,prompt,schema):
        try:
            from agent_framework import Agent
            from agent_framework.ollama import OllamaChatClient
            from ollama import AsyncClient
        except ImportError as exc:
            raise RuntimeError("Microsoft Agent Framework/Ollama не установлены; выполните pip install -e '.[ollama]'.") from exc
        client=OllamaChatClient(host=self.host,model=self.model,client=AsyncClient(host=self.host,timeout=self.timeout))
        agent=Agent(client=client,name=self.name,instructions=self.instructions)
        opts={'temperature':self.temperature,'max_tokens':self.max_tokens,'num_ctx':self.context_tokens,'think':False,'response_format':schema}
        if self.seed is not None: opts['seed']=self.seed
        started=time.monotonic(); started_at=datetime.now(timezone.utc).isoformat(); self.usage.calls+=1
        measurement={'call_index':self.usage.calls,'started_at':started_at,'generation_seconds':None,'input_tokens':None,'output_tokens':None,'status':'running'}
        self.usage.call_records.append(measurement)
        try:
            response=await asyncio.wait_for(agent.run(prompt,options=opts),timeout=self.timeout)
            measurement['status']='completed'
            usage=getattr(response,'usage_details',None)
            if usage is None:
                for message in getattr(response,'messages',[]):
                    for content in getattr(message,'contents',[]):
                        if getattr(content,'type',None)=='usage': usage=getattr(content,'usage_details',None)
            if isinstance(usage,dict):
                input_count=usage.get('input_token_count');output_count=usage.get('output_token_count')
            else:
                input_count=getattr(usage,'input_token_count',None) if usage else None
                output_count=getattr(usage,'output_token_count',None) if usage else None
            measurement['input_tokens']=input_count;measurement['output_tokens']=output_count
            if input_count is not None:self.usage.input_tokens=(self.usage.input_tokens or 0)+input_count
            if output_count is not None:self.usage.output_tokens=(self.usage.output_tokens or 0)+output_count
            return response.text
        except asyncio.TimeoutError as exc:
            measurement['status']='timeout'
            raise TimeoutError(f'Таймаут модели: {self.timeout} сек.') from exc
        except Exception:
            measurement['status']='failed'
            raise
        finally:
            duration=time.monotonic()-started;measurement['generation_seconds']=duration
            self.usage.generation_seconds+=duration
