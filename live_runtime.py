"""Small bounded live-session coordinator; no input posting or hidden scope change."""
from dataclasses import dataclass, field
import time
import threading

@dataclass
class Goal:
    text: str
    scope: tuple
    notes: list=field(default_factory=list)
    def amend(self,text):
        text=text.strip()
        if not text or len(text)>600:raise ValueError('empty or oversized amendment')
        if len(self.notes)>=6:raise ValueError('too many amendments; replace the task')
        self.notes.append(text)
        return self.render()
    def render(self):
        return self.text[:1200]+''.join('\nUser clarification: '+n for n in self.notes)

class Warmup:
    def __init__(self):
        self.token=None
        self.thread=None
    def start(self,bot):
        if self.thread and self.thread.is_alive():return
        token=self.token=threading.Event()
        def run():
            try:bot.start(token)
            except (OSError,RuntimeError,InterruptedError):pass
        self.thread=threading.Thread(target=run,daemon=True)
        self.thread.start()
    def cancel(self):
        if self.token:self.token.set()

def cached_frame(feed,capture,max_age=.18):
    # A new verified capture is still required before posting any input.
    if feed is not None:
        _,im,stamp,error=feed.snapshot()
        if im is not None and not error and time.monotonic()-stamp<=max_age:
            return im.copy()
    return capture()

def action_schema(capabilities):
    # llama.cpp b12948 supports response_format json_object + schema.
    # Client-side parser remains authoritative, even if server ignores it.
    point={'type':'array','items':{'type':'integer','minimum':0,'maximum':1000},'minItems':2,'maxItems':2}
    string={'type':'string','minLength':1,'maxLength':400}
    def obj(op,fields):
        props={'action':{'const':op},**fields}
        return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
    choices=[obj(op,{'point':point,'target':{'type':'string','minLength':1,'maxLength':96}}) for op in ('click','double')]
    choices += [obj(op,{'point':point}) for op in ('up','down')]
    choices += [obj('wait',{'ms':{'type':'integer','minimum':0,'maximum':3000}})]
    choices += [obj(op,{'text':string}) for op in ('say','done')]
    choices.append(obj('knowledge_lookup',{'query':{'type':'string','minLength':3,'maxLength':140},'reason':{'type':'string','enum':['unfamiliar','blocked','current_information']}}))
    choices.append(obj('draft',{'text':{'type':'string','minLength':1,'maxLength':3000}}))
    if capabilities[0]:choices.append(obj('type',{'text':string}))
    if capabilities[1]:choices.append(obj('drag',{'from':point,'to':point}))
    if capabilities[2]:choices.append(obj('enter',{}))
    if len(capabilities)>3 and capabilities[3]:
        choices.append(obj('right',{'point':point,'target':{'type':'string','minLength':1,'maxLength':96}}))
        if capabilities[0]:choices.append(obj('edit_key',{'key':{'enum':['left','right','up','down','home','end','backspace'],'type':'string'}}))
    from predictive_planner import ACTIONS,prediction_schema
    for choice in choices:
        if choice['properties']['action']['const'] in ACTIONS:
            choice['properties']['lookahead']=prediction_schema()
    return {'oneOf':choices}
