"""Run the pinned upstream Windows client and Hub on a private loopback socket."""
import asyncio, os, secrets, subprocess, json
from contextlib import suppress
import realtime_bridge
from websockets.asyncio.server import ServerConnection
from freefall.config import Config
from freefall.server import Hub, listen
from freefall.providers import get_provider
from freefall.decide import get_decider
import brain

class LocalConfig(Config):
    def base_url_unchecked(self,vendor):
        return self.base_urls.get(vendor,'')
    def api_key(self,vendor):
        if vendor=='openai-compatible':return self.local_key
        if vendor=='gemini':return getattr(self,'live_key',None)
        return None

def config(bot,lang):
    cfg=LocalConfig(provider='openai-compatible:'+getattr(bot,'model_name','Qwen3-VL-2B-Instruct'),decider='local',
        base_urls={'openai-compatible':bot.url+'/v1'},key_envs={},data_dir=str(brain.HOME),
        runs_dir=str(brain.HOME/'Runs'),stt_language=lang,stt='whisper-local',max_seconds=300,
        max_turns=12,coordinate_space='norm1000',max_edge=1024)
    cfg.local_key=bot.token
    return cfg

def executable_path(bound):
    import ctypes as c
    from ctypes import wintypes as wt
    from pathlib import Path
    bound.check()
    kernel=c.WinDLL('kernel32')
    kernel.OpenProcess.restype=wt.HANDLE
    handle=kernel.OpenProcess(0x1000,False,bound.pid)
    if not handle:raise OSError
    try:
        buf=c.create_unicode_buffer(32768)
        n=wt.DWORD(len(buf))
        if not kernel.QueryFullProcessImageNameW(wt.HANDLE(handle),0,buf,c.byref(n)):raise OSError
        return Path(buf.value)
    finally:kernel.CloseHandle(wt.HANDLE(handle))

def executable(bound):
    return executable_path(bound).name

def project(frame,point):
    region=frame.meta.get('region')
    if not region or len(region)!=4:return
    x,y=point['x'],point['y']
    if not (0<=x<frame.width and 0<=y<frame.height):return
    return (round(region[0]+(x+.5)*region[2]/frame.width),
            round(region[1]+(y+.5)*region[3]/frame.height))

async def launch(cfg,mode,cancel,task='',target=None,notify=None,live_audio=None,test=False):
    if mode not in ('guide','background','dry-run') or (mode=='background' and not target):
        raise ValueError('invalid scope')
    key=secrets.token_hex(32)
    hub=Hub(cfg,owner_token=key)
    class DisplayConnection(ServerConnection):
        async def send(self,message,*args,**kwargs):
            await super().send(message,*args,**kwargs)
            if not notify or not isinstance(message,str) or cancel.is_set():return
            event=json.loads(message)
            data=event['data']
            kind=event.get('type')
            if kind=='say':
                notify(data['text'])
            if kind=='live.transcript' and data.get('text'):
                notify(('YOU · ' if data.get('role')=='user' else 'FREEFALL · ')+str(data['text']))
            if kind=='computer.label.updated' and data.get('label'):
                notify('Freefall · '+str(data['label']))
            # Preview only: execution still passes through the upstream gate.
            if kind=='computer.safety.started':
                cmds=[data]
            elif kind=='computer.commands':
                cmds=data.get('cmds',[])
            else:return
            for cmd in cmds:
                if not cmd.get('target'):continue
                for session in hub.sessions:
                    if session.ws is not self:continue
                    for frame in session.ring.latest(cfg.ring_size):
                        if frame.seq==cmd.get('frame_seq'):
                            pos=project(frame,cmd['target'])
                            if pos:notify(pos)
    async with listen(hub.websocket,'127.0.0.1',0,create_connection=DisplayConnection,origins=[None],max_size=8<<20,close_timeout=2) as ws:
        address=f'ws://127.0.0.1:{ws.sockets[0].getsockname()[1]}/v1/session'
        env=dict(os.environ,USERPROFILE=str(brain.HOME),HOME=str(brain.HOME),FREEFALL_OWNER_TOKEN=key,FREEFALL_OWNER_BRAIN=address,
                 FREEFALL_OPENAI_COMPATIBLE_BASE_URL=cfg.base_urls['openai-compatible'])
        args=[str(brain.BIN/'freefall-windows.exe'),'--brain',address,'--mode',mode,'--seconds','300']
        if target:args+=['--private',target]
        if live_audio is not None:
            if not target or not notify:raise ValueError('Live requires private scope')
            env['JARVIS_REALTIME']='1'
            env.pop('GEMINI_API_KEY',None)
            env.pop('GOOGLE_API_KEY',None)
            args+=['--text',realtime_bridge.MARKER,'--yes']
            if test:args+=['--fake']
        elif task:args+=['--text',task,'--yes']
        if cancel.is_set():raise InterruptedError
        proc=await asyncio.create_subprocess_exec(*args,env=env,cwd=brain.HOME,creationflags=brain.HIDDEN,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        result=asyncio.create_task(proc.communicate())
        live_job=asyncio.create_task(realtime_bridge.stream(hub,live_audio,cancel,target,notify,test)) if live_audio is not None else None
        try:
            while not result.done():
                if cancel.is_set():raise InterruptedError
                if live_job and live_job.done():
                    live_job.result()
                    if cancel.is_set():raise InterruptedError
                    raise RuntimeError('Realtime bridge ended unexpectedly')
                await asyncio.sleep(.1)
            output=result.result()[0].decode('utf8','replace').strip()
            if proc.returncode:raise RuntimeError(output[-500:] or f'Freefall client exit {proc.returncode}')
            return output or 'Freefall client finished without a result.'
        finally:
            if live_job:
                live_job.cancel()
                with suppress(asyncio.CancelledError,Exception):await live_job
            if proc.returncode is None:
                proc.kill()
                await proc.wait()

def check():
    import threading
    bot=type('Check',(),dict(url='http://127.0.0.1:8000',token='test'))()
    cfg=config(bot,'uk')
    get_provider(cfg.provider,cfg)
    get_decider(cfg.decider,cfg)
    output=asyncio.run(launch(cfg,'dry-run',threading.Event()))
    if 'brain verified' not in output:raise RuntimeError(output)
    check_realtime()

def check_realtime():
    """Packaged end-to-end test with upstream fake backend and fake desktop."""
    import queue, threading
    bot=type('Check',(),dict(url='http://127.0.0.1:8000',token='test'))()
    cfg=config(bot,'uk')
    cfg.provider='fake:demo'
    cfg.stt='off'
    cfg.live_provider='fake:fixture'
    cfg.grounder=''
    cancel=threading.Event()
    audio=queue.Queue()
    seen=[]
    def notify(value):
        if not isinstance(value,str):return
        if value=='REALTIME · fake:fixture':
            seen.append('ready')
            for _ in range(12):audio.put(b'\x00\x20'*480)
            for _ in range(20):audio.put(b'\x00\x00'*480)
        elif value.startswith('YOU · ') and 'utterance' in value:
            seen.append('transcript')
            cancel.set()
    async def check():
        try:
            await asyncio.wait_for(launch(cfg,'dry-run',cancel,target='FixtureApp',notify=notify,live_audio=audio,test=True),15)
        except InterruptedError:
            if not cancel.is_set():raise
    asyncio.run(check())
    if seen!=['ready','transcript']:raise RuntimeError('Realtime smoke test failed: '+repr(seen))

def run(bot,mode,task,lang,target,cancel,notify):
    bot.start(cancel)
    return asyncio.run(launch(config(bot,lang),mode,cancel,task,target,notify))[-1300:]

def run_realtime(bot,lang,target,cancel,notify,audio,key):
    bot.start(cancel)
    cfg=config(bot,lang)
    cfg.stt='off'  # isolated cloud session only; ordinary mode stays Whisper-local
    cfg.live_provider=realtime_bridge.MODEL
    cfg.live_key=key
    cfg.grounder=cfg.provider
    return asyncio.run(launch(cfg,'background',cancel,target=target,notify=notify,live_audio=audio))
