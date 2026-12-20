"""Turn Freefall's async planner into an interruptible Qt session."""
import asyncio
import json
import queue
import threading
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
        self.checked=False
        self.failure=None

    def stop(self):
        self.cancel.set()
        self.kill.trigger('cancel')
        self.inbox.put(False)

    def frame(self):
        if self.cancel.is_set(): raise InterruptedError
        self.original=self.capture()
        reduced=downscale(self.original,1024)
        data=encode_jpeg(reduced,90)
        old=self.ring.newest()
        return self.ring.push(Frame(data,*reduced.size,self.clock.now(),changed=not old or old.jpeg!=data))

    async def stream(self,messages,*,images=(),max_tokens=320,**kwargs):
        frame=self.ring.newest()
        prompt=self.task+'\nSteps already sent: '+str(self.history)
        if self.history:
            prompt+='\nCheck the new state. Do not repeat a failed step. Finish when the goal is visible.'
        if self.checked is False and self.history:
            prompt+='\nOnly choose actions justified by visible evidence.'
        raw=await asyncio.to_thread(self.model_api.ask,prompt,self.lang,frame.jpeg,'task',self.cancel)
        if self.cancel.is_set():return
        data=json.loads(raw)
        op=data['action']
        if op=='done':
            self.summary=str(data['text']).replace('\n',' ')[:400]
            verification=self.frame()
            verdict=await asyncio.to_thread(self.model_api.ask,self.task+'\nClaim: '+self.summary,
                                             self.lang,verification.jpeg,'verify',self.cancel)
            self.checked=json.loads(verdict).get('complete') is True
            if not self.checked:
                if self.history and isinstance(self.history[-1],str):
                    self.kill.trigger('unverified')
                self.history.append('completion not visible: '+self.summary)
            yield 'done '+quote(self.summary)+'\n'
            return
        if op not in ('click','up','down'):raise ValueError('unsupported action')
        location(raw,1001,1001)
        x,y=map(round,data['point'])
        yield (f'click {x} {y}\n' if op=='click' else f'scroll {x} {y} 0 {360 if op=="down" else -360}\n')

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
        pos=tuple(min(n-1,round((a[k]+.5)*n/d)) for k,n,d in zip(('x','y'),self.original.size,(frame.width,frame.height)))
        step=(op,pos)
        if len(self.history)>=8 or (op=='click' and step in self.history):
            self.kill.trigger('repeat or limit')
            return ExecResult(cmd,error='repeat or limit')
        self.outbox.put(('step',(op,pos,self.original)))
        while not self.cancel.is_set():
            try:
                approved=self.inbox.get_nowait()
                break
            except queue.Empty:
                await asyncio.sleep(.05)
        if self.cancel.is_set() or not approved:
            self.kill.trigger('cancel')
            return ExecResult(cmd,error='cancel')
        self.history.append(step)
        sent=self.clock.now()
        await asyncio.sleep(.6)
        self.frame()
        return ExecResult(cmd,posted_t=sent,injected=True)

    async def run(self):
        self.frame()
        # The Qt bridge additionally requires explicit approval for every mutation.
        engine=Brain(provider=self,decider=self,executor=self,ring=self.ring,
            gate=SafetyGate(self,live=True,platform='windows'),clock=self.clock,killswitch=self.kill,
            config=BrainConfig(max_turns=10,max_seconds=600,dry_run=False,language=self.lang,
                background=self.bound,platform='windows',coordinate_space='norm1000',
                verify_done=True,early_done_threshold=None,replan_check=False,app_response_timeout_s=.6),
            printer=lambda _:None)
        return await engine.run(self.task)

    def start(self):
        def runner():
            try: self.outbox.put(('finished',asyncio.run(self.run())))
            except Exception as e:self.outbox.put(('error',e))
        self.thread=threading.Thread(target=runner,daemon=True)
        self.thread.start()
        return self
