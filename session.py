"""Turn Freefall's async planner into an interruptible Qt session."""
import asyncio
import json
import queue
import threading
import time
from recovery import Recovery, similar, ActionReceipt, observed_change
from realtime_intelligence import observe_result
from freefall.brain import Brain, BrainConfig
from freefall.clock import SessionClock
from freefall.safety.gate import SafetyGate
from freefall.safety.killswitch import KillSwitch
from freefall.act.executor import ExecResult
from freefall.act.events import HeldState
from freefall.capture import FrameRing, downscale, encode_jpeg
from freefall.types import Frame
from freefall.decide.local import LocalDecider
from freefall.decide.base import Answer
from freefall.commands import quote
from control import location

class Agent(LocalDecider):
    max_turns=10
    engine_class=Brain
    name='local:Qwen3-VL-2B'
    model='Qwen3-VL-2B'
    supports_images=True
    supports_audio_in=False

    def __init__(self,model,task,language,bound,capture):
        self.model_api=model
        self.task=task
        self.lang=language
        self.bound=bound
        self.capture=capture
        self.kill=KillSwitch()
        self.cancel=threading.Event()
        self.clock=SessionClock()
        self.ring=FrameRing(3)
        self.held=HeldState()
        self.inbox=queue.Queue()
        self.outbox=queue.Queue()
        self.history=[]
        self.observations=[]
        self.checked=False
        self.failure=None
        self.recovery=Recovery()
        self.retry_stale=False
        self.done_checks=0
        self.learning_events=[]
        self.spatial_candidate=None
        self.spatial_observations=[]
        self.visual_candidate=None
        self.visual_observations=[]

    def observe_failure(self,code):
        if len(self.learning_events)<256:self.learning_events.append(code)

    def stop(self):
        self.cancel.set()
        self.kill.trigger('cancel')
        self.inbox.put(False)

    def frame(self,capture=None):
        if self.cancel.is_set(): raise InterruptedError
        self.original=(capture or self.capture)()
        reduced=downscale(self.original,1024)
        data=encode_jpeg(reduced,90)
        old=self.ring.newest()
        return self.ring.push(Frame(data,*reduced.size,self.clock.now(),changed=not old or old.jpeg!=data))

    async def stream(self,messages,*,images=(),max_tokens=320,**kwargs):
        frame=self.ring.newest()
        for _ in range(3):
            if self.cancel.is_set():return
            prompt=self.task+'\nSteps already sent: '+str(self.history)
            if self.recovery.notes:
                prompt+='\nRecovery feedback: '+'; '.join(self.recovery.notes)
            prompt+='\nCheck visible evidence. Use a different safe action when the previous one failed.'
            raw=await asyncio.to_thread(self.model_api.ask,prompt,self.lang,frame.jpeg,'task',self.cancel)
            if self.cancel.is_set():return
            try:
                data=json.loads(raw)
                op=data['action']
                if op=='done':
                    self.summary=str(data['text']).replace('\n',' ')[:400]
                elif op in ('click','up','down'):
                    location(raw,1001,1001)
                    x,y=map(round,data['point'])
                    p=location(raw,*self.original.size)
                else:raise ValueError('unsupported action')
            except (ValueError,KeyError,TypeError):
                self.recovery.note('Invalid model reply. Return exactly one supported action or done in valid JSON.')
                continue
            if op=='done':
                self.done_checks+=1
                if self.done_checks>3:
                    self.kill.trigger('completion not verified after three checks')
                    return
                verification=self.frame()
                verdict=await asyncio.to_thread(self.model_api.ask,self.task+'\nClaim: '+self.summary,
                                                 self.lang,verification.jpeg,'verify',self.cancel)
                if self.cancel.is_set():return
                try:self.checked=json.loads(verdict).get('complete') is True
                except (ValueError,AttributeError):self.checked=False
                if not self.checked:self.recovery.note('Completion not visible. Do not claim success; find another safe route.')
                yield 'done '+quote(self.summary)+'\n'
                return
            if self.recovery.repeated(op,p,self.original):
                self.recovery.note('The same action at this target on an unchanged screen was already sent. Choose a different route.')
                continue
            yield (f'click {x} {y}\n' if op=='click' else f'scroll {x} {y} 0 {360 if op=="down" else -360}\n')
            return
        self.kill.trigger('no safe alternative after three planner attempts')

    async def decide(self,questions,**kwargs):
        if len(questions)==1 and questions[0].name=='step_done':
            return [Answer('step_done','predicate',probability=float(self.checked),backend=self.name)]
        return await super().decide(questions,**kwargs)

    def release_all(self):
        return []

    async def execute(self,cmd,frame):
        if cmd.verb not in ('click','scroll') or not frame or self.cancel.is_set():
            return ExecResult(cmd,error='not supported')
        a=cmd.args
        op='click' if cmd.verb=='click' else ('down' if a['dy']>0 else 'up')
        return await self.execute_step(cmd,op,self.map_pos(cmd,frame))

    def map_pos(self,cmd,frame):
        a=cmd.args
        return tuple(min(n-1,round((a[k]+.5)*n/d)) for k,n,d in zip(('x','y'),self.original.size,(frame.width,frame.height)))

    async def execute_step(self,cmd,op,pos,text=None):
        if self.cancel.is_set():return ExecResult(cmd,error='cancel')
        step=(op,pos)
        if len(self.history)>=self.recovery.max_actions:
            self.kill.trigger('action limit reached')
            return ExecResult(cmd,error='action limit reached')
        if self.recovery.repeated(op,pos,self.original):
            self.kill.trigger('duplicate input prevented')
            return ExecResult(cmd,error='duplicate input prevented')
        payload=(op,pos,self.original) if text is None else (op,pos,self.original,text)
        self.outbox.put(('step',payload))
        while not self.cancel.is_set():
            try:
                approved=self.inbox.get_nowait()
                break
            except queue.Empty:
                await asyncio.sleep(.05)
        if self.cancel.is_set():
            self.kill.trigger('cancel')
            return ExecResult(cmd,error='cancel')
        if approved=='stale_target':
            self.observe_failure('stale_target')
            self.retry_stale=self.recovery.stale()
            self.kill.trigger('target changed before input')
            return ExecResult(cmd,error='stale_target')
        if approved is not True and not isinstance(approved,ActionReceipt):
            self.kill.trigger('cancel')
            return ExecResult(cmd,error='cancel')
        before=self.original
        self.history.append(step)
        self.recovery.record(op,pos,before)
        sent=self.clock.now()
        verified=isinstance(approved,ActionReceipt) and approved.text_verified and op=='type'
        def fresh():
            # Observation needs pixels, not another JPEG encoding/ring entry.
            # Keep the dispatch frame immutable; the next planner turn captures
            # and encodes its own fresh screen.
            return self.capture()
        try:evidence=await observe_result(fresh,observed_change,before,pos,self.cancel,verified)
        except InterruptedError:return ExecResult(cmd,error='cancel')
        if type(self) is Agent:self.frame()
        self.observations.append((op,pos,'text_readback_verified' if verified else evidence))
        self.observations=self.observations[-8:]
        # This is a posted, observed action, not a proof of task completion.
        if op in ('click','double') and self.spatial_candidate and evidence=='target_region_changed' and len(self.spatial_observations)<32:
            self.spatial_observations.append(self.spatial_candidate)
        self.spatial_candidate=None
        if op in ('click','double') and self.visual_candidate and evidence!='no_visible_change' and len(self.visual_observations)<32:
            self.visual_observations.append(self.visual_candidate)
        self.visual_candidate=None
        if evidence=='no_visible_change' and not verified:
            self.observe_failure('no_visible_change')
            self.recovery.note('Last input was posted but no substantial screen change was observed. Check the result, do not blindly resend it.')
        return ExecResult(cmd,posted_t=sent,injected=True)

    async def run(self):
        deadline=time.monotonic()+600
        turns=self.max_turns
        while True:
            if self.cancel.is_set():raise InterruptedError
            self.retry_stale=False
            self.frame()
            # Preserve the upstream gate and per-action approval. Only an
            # explicit pre-input stale-target response permits a new run.
            engine=self.engine_class(provider=self,decider=self,executor=self,ring=self.ring,
                gate=SafetyGate(self,live=True,platform='windows'),clock=self.clock,killswitch=self.kill,
                config=BrainConfig(max_turns=turns,max_seconds=max(.1,deadline-time.monotonic()),dry_run=False,language=self.lang,
                    background=self.bound,platform='windows',coordinate_space='norm1000',
                    verify_done=True,early_done_threshold=None,replan_check=False,app_response_timeout_s=.6),
                printer=lambda _:None)
            result=await engine.run(self.task)
            turns-=max(1,result.turns)
            if (not self.retry_stale or self.cancel.is_set() or turns<=0 or
                    time.monotonic()>=deadline or len(self.history)>=self.recovery.max_actions):
                return result
            self.kill=KillSwitch()
            if self.cancel.is_set():self.kill.trigger('cancel')
            # A new run starts only after the old one's acting lock is released.
            self.ring=FrameRing(3)

    def start(self):
        def runner():
            try: self.outbox.put(('finished',asyncio.run(self.run())))
            except Exception as e:self.outbox.put(('error',e))
        self.thread=threading.Thread(target=runner,daemon=True)
        self.thread.start()
        return self
