"""Single-step semantic lookahead, never an executable action or approval."""
from dataclasses import dataclass
import json
from grounding import response_object,label_name,match_name

CONDITIONS=('target_visible','focus_search','focus_explorer_search','focus_editor','focus_browser','screen_changed')
ACTIONS=('click','double','right','up','down','type','drag','enter','edit_key')
CHANGES=('target_region_changed','screen_changed','text_readback_verified')

def prediction_schema():
    return {'type':'object','properties':{
        'target':{'type':'string','minLength':1,'maxLength':96},
        'when':{'type':'string','enum':list(CONDITIONS)}},
        'required':['target','when'],'additionalProperties':False}

@dataclass(frozen=True)
class Prediction:
    target:str
    when:str

def split_prediction(raw):
    """Strip only a valid optional lookahead; the existing action parser
    validates the remaining object. Malformed extra fields fail closed."""
    try:
        d=response_object(raw)
        if not isinstance(d,dict) or 'lookahead' not in d:return raw,None
        p=d['lookahead']
        if d.get('action') not in ACTIONS or not isinstance(p,dict) or set(p)!={'target','when'}:return raw,None
        target=label_name(p['target'])
        from context_memory import SENSITIVE
        if not target or SENSITIVE.search(target) or p['when'] not in CONDITIONS:return raw,None
        return json.dumps({k:v for k,v in d.items() if k!='lookahead'},ensure_ascii=False),Prediction(target,p['when'])
    except (ValueError,TypeError,KeyError):return raw,None

@dataclass(frozen=True)
class PendingPrediction:
    prediction:Prediction
    goal:str
    window:tuple|None
    revision:int
    steps:int

class PredictivePlanner:
    def __init__(self):
        self.pending=None

    def clear(self):
        self.pending=None

    def arm(self,prediction,goal,world,steps):
        self.clear()
        if prediction and world.frame_stable:
            self.pending=PendingPrediction(prediction,goal,world.window.identity if world.window else None,world.revision,steps)

    def take(self,goal,world,steps,observations):
        """One-use hint only after the preceding input was actually posted
        and a fresh observation supports the predicted condition."""
        pending=self.pending
        self.clear()
        if not pending or pending.goal!=goal or steps!=pending.steps+1 or not observations:return ''
        if not world.frame_stable or world.revision!=pending.revision+1 or world.window_changed:return ''
        if (world.window.identity if world.window else None)!=pending.window:return ''
        if world.evidence_revision!=world.revision:return ''
        evidence=observations[-1][2]
        if evidence not in CHANGES:return ''
        p=pending.prediction
        if p.when=='target_visible':
            if sum(match_name(name)==match_name(p.target) for name,_,_ in world.controls)!=1:return ''
        elif p.when.startswith('focus_'):
            if world.focus!=p.when.removeprefix('focus_'):return ''
        elif p.when=='screen_changed':
            if evidence not in ('target_region_changed','screen_changed') or world.change!='changed':return ''
        return json.dumps({'candidate_next_target':p.target,'observed_condition':p.when},ensure_ascii=False,separators=(',',':'))
