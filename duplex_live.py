"""Read-only concurrent dialogue and bounded follow-up queue.
The planner and dialogue share one model. Never execute a queued command after
the task identity changes, or treat model prose as input authorization.
"""
from collections import deque
from dataclasses import dataclass

MAX_PENDING=6
MAX_TEXT=1200

@dataclass(frozen=True)
class Utterance:
    text:str
    scope:tuple
    agent:object
    goal:object
    repeat:object
    worker:object

class DialogueQueue:
    def __init__(self):
        self.items=deque()

    def add(self,text,scope,agent,goal,repeat,worker):
        if not isinstance(text,str) or not text.strip() or len(text)>MAX_TEXT or len(self.items)>=MAX_PENDING:return False
        self.items.append(Utterance(text,scope,agent,goal,repeat,worker))
        return True

    def take(self,scope,agent,goal,repeat,worker):
        if not self.items:return None
        item=self.items.popleft()
        if (item.scope!=scope or item.agent is not agent or item.goal is not goal or item.repeat is not repeat or item.worker is not worker):
            return False
        return item.text

    def clear(self):
        self.items.clear()

    def __bool__(self):
        return bool(self.items)

def input_interlocked(ui):
    """While listening, decoding, or interpreting, don't post routine input."""
    draft=getattr(ui,'voice_draft','')
    line=getattr(ui,'line',None)
    reviewing=bool(draft and line is not None and line.text().strip())
    return bool(getattr(ui,'voice_speaking',False) or getattr(ui,'voice_token',None) or
                getattr(ui,'semantic_job',None) or getattr(ui,'dialogue_queue',None) or reviewing)

def live_context(agent,active_task,pending):
    """Bounded factual snapshot, not a promise of success or live pixels."""
    state={'goal':str(active_task)[:400],
           'awaiting_approval':bool(pending),
           'phase':'unknown','last_observations':[]}
    if agent is not None:
        phase=getattr(agent,'phase',None)
        if phase:state['phase']=str(phase[0])[:40]
        state['last_observations']=[{'action':str(op)[:30],'evidence':str(ev)[:80]} for op,_,ev in getattr(agent,'observations',[])[-3:]]
        world=getattr(agent,'world',None)
        # World hint belongs to a planning snapshot, not a live screen.
        if world:state['last_planning_snapshot']=world.hint()[:1100]
    return state
