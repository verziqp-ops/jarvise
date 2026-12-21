"""Bounded local recovery; never an authorization or an input executor."""
from PIL import ImageChops, ImageStat
from dataclasses import dataclass
from rust_core import rgb_mean_difference

@dataclass(frozen=True)
class ActionReceipt:
    # True only when an editor readback verified the requested insertion.
    # A posted event alone is not a verified result.
    text_verified:bool=False

def observed_change(before,after,pos):
    if before.size!=after.size:return 'geometry_changed'
    a,patch_a=fingerprint(before,pos)
    b,patch_b=fingerprint(after,pos)
    if not similar(patch_a,patch_b,threshold=2):return 'target_region_changed'
    if not similar(a,b,threshold=3):return 'screen_changed'
    return 'no_visible_change'

class StaleTarget(ValueError):
    """The approved screenshot is stale, detected before any input was sent."""

def similar(a,b,threshold=8):
    if a.size!=b.size:return False
    mean=rgb_mean_difference(a,b)
    if mean is None:mean=max(ImageStat.Stat(ImageChops.difference(a,b)).mean)
    return mean<=threshold

def fingerprint(image,pos):
    x,y=pos
    return (image.convert('RGB').resize((160,90)),
            image.crop((x-32,y-24,x+32,y+24)).convert('RGB'))

class Recovery:
    def __init__(self):
        self.attempts=[]
        self.notes=[]
        self.stale_count=0
        self.max_stale=2
        self.max_actions=8

    def note(self,text):
        self.notes=(self.notes+[text[:240]])[-8:]

    def repeated(self,op,pos,image):
        screen,patch=fingerprint(image,pos)
        return any(old_op==op and max(abs(x-y) for x,y in zip(old_pos,pos))<=16
                   and similar(screen,old_screen) and similar(patch,old_patch)
                   for old_op,old_pos,old_screen,old_patch in self.attempts)

    def record(self,op,pos,image):
        screen,patch=fingerprint(image,pos)
        self.attempts.append((op,pos,screen,patch))

    def stale(self):
        self.stale_count+=1
        self.note('Target changed before input. No action was sent. Re-read the fresh screen and choose a new target.')
        return self.stale_count<=self.max_stale


# Closed recovery strategies, never executable commands. A failed observation
# does not authorize another input, nor establish that a posted input failed.
STRATEGIES={
    'focus_missing':'Locate the intended visible editable field or ask the user to focus it; do not retry typing.',
    'target_name_missing':'Read the actual visible label before proposing an input.',
    'target_not_verified':'Use a different visible navigation route, not a guess at the rejected target.',
    'invalid_coordinates':'Use the fresh full frame and supported coordinate range.',
    'repeated_action':'Inspect the result and choose a different route rather than repeating a posted action.',
    'malformed_response':'Return one exact supported action object without prose.',
    'scope_no_text':'Respect the current scope; ask for an appropriate editor if needed.',
    'unsupported_launch':'Use the visible launcher or Windows Search within scope.',
    'invalid_or_unavailable_action':'Select an allowed action for the current capabilities or ask.',
    'no_visible_change':'The previous input was posted. Inspect the result, allow for delayed UI updates, do not blindly resend.',
    'no_progress':'The interface has not changed after repeated waits. Choose another visible route or explain the blocker.',
    'model_unavailable':'A read-only model request failed. No input was sent by that request.',
    'stale_target':'Observe a fresh screen and verify the target again.',
    'completion_unverified':'Check the complete goal against current evidence, do not claim success.',
}

class Healing:
    """Bounded per-task recovery ledger. No disk writes or input posting."""
    def __init__(self):
        self.scene=None
        self.rejections={}
        self.events=[]
        self.waits=0
        self.stagnant=0
        self.model_errors=0
        self.last_steps=None

    def begin(self,world,steps,observations):
        # Use the observed window, dimensions, coarse frame, fresh control
        # list and focus together. Do not reuse a rejected proposal after
        # evidence changes. No screenshots or raw model text are retained.
        import hashlib
        identity=world.window.identity if world.window else None
        digest=hashlib.sha256(world.tiny.tobytes()).digest() if world.tiny is not None else None
        key=(identity,world.size,digest,world.controls,world.focus)
        if key!=self.scene or not world.frame_stable:
            self.scene=key
            self.rejections.clear()
            self.events.clear()
            self.waits=0
            self.stagnant=0
        elif self.last_steps is not None and steps>self.last_steps and observations:
            if observations[-1][2]=='no_visible_change':
                self.stagnant=min(8,self.stagnant+1)
                self.note('no_visible_change')
            else:
                self.stagnant=0
                self.waits=0
        self.last_steps=steps

    @staticmethod
    def key(raw):
        import hashlib,json
        from grounding import response_object
        try:
            parsed=response_object(raw)
            if isinstance(parsed,dict):
                parsed={k:v for k,v in parsed.items() if k not in ('reason','lookahead')}
            raw=json.dumps(parsed,sort_keys=True,ensure_ascii=False,separators=(',',':'))
        except (ValueError,TypeError):raw=str(raw).strip()
        return hashlib.sha256(raw[:4096].encode('utf8','replace')).digest()

    def note(self,code):
        if code in STRATEGIES:self.events=(self.events+[code])[-8:]

    def reject(self,raw,code):
        key=self.key(raw)
        if len(self.rejections)<32 or key in self.rejections:
            self.rejections[key]=min(3,self.rejections.get(key,0)+1)
        self.note(code)

    def repeated_rejection(self,raw):
        # One retry can benefit from a more detailed frame. After two
        # rejections of the same proposal on unchanged evidence, change route.
        return self.rejections.get(self.key(raw),0)>=2

    def allow_wait(self):
        if self.waits>=2:
            self.note('no_progress')
            return False
        self.waits+=1
        return True

    def model_failure(self):
        self.model_errors+=1
        self.note('model_unavailable')
        return self.model_errors<=1

    def model_ok(self):
        self.model_errors=0

    def hint(self):
        codes=list(dict.fromkeys(reversed(self.events)))[:3]
        hints=[STRATEGIES[c] for c in codes]
        if self.stagnant>=2:
            hints.insert(0,'Several posted inputs produced no substantial change on the same observed scene. Reconsider the route; do not assume failure or completion.')
        return ' '.join(hints)[:650]
