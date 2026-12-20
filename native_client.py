"""Run the pinned upstream Windows client and Hub on a private loopback socket."""
import asyncio, os, secrets, subprocess
from freefall.config import Config
from freefall.server import Hub, listen
from freefall.providers import get_provider
from freefall.decide import get_decider
import brain

class LocalConfig(Config):
    def base_url_unchecked(self,vendor):
        return self.base_urls.get(vendor,'')
    def api_key(self,vendor):
        return self.local_key if vendor=='openai-compatible' else None

def config(bot,lang):
    cfg=LocalConfig(provider='openai-compatible:Qwen3-VL-2B-Instruct',decider='local',
        base_urls={'openai-compatible':bot.url+'/v1'},key_envs={},data_dir=str(brain.HOME),
        runs_dir=str(brain.HOME/'Runs'),stt_language=lang,stt='whisper-local',max_seconds=300,
        max_turns=12,coordinate_space='norm1000',max_edge=1024)
    cfg.local_key=bot.token
    return cfg

def executable(bound):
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
        return Path(buf.value).name
    finally:kernel.CloseHandle(wt.HANDLE(handle))

async def launch(cfg,mode,cancel,task='',target=None):
    if mode not in ('guide','background','dry-run') or (mode=='background' and not target):
        raise ValueError('invalid scope')
    key=secrets.token_hex(32)
    hub=Hub(cfg,owner_token=key)
    async with listen(hub.websocket,'127.0.0.1',0,origins=[None],max_size=8<<20,close_timeout=2) as ws:
        address=f'ws://127.0.0.1:{ws.sockets[0].getsockname()[1]}/v1/session'
        env=dict(os.environ,FREEFALL_OWNER_TOKEN=key,FREEFALL_OWNER_BRAIN=address,
                 FREEFALL_OPENAI_COMPATIBLE_BASE_URL=cfg.base_urls['openai-compatible'])
        args=[str(brain.BIN/'freefall-windows.exe'),'--brain',address,'--mode',mode,'--seconds','300']
        if target:args+=['--private',target]
        if task:args+=['--text',task,'--yes']
        if cancel.is_set():raise InterruptedError
        proc=await asyncio.create_subprocess_exec(*args,env=env,cwd=brain.HOME,creationflags=brain.HIDDEN,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        result=asyncio.create_task(proc.communicate())
        try:
            while not result.done():
                if cancel.is_set():raise InterruptedError
                await asyncio.sleep(.1)
            output=result.result()[0].decode('utf8','replace').strip()
            if proc.returncode:raise RuntimeError(output[-500:])
            return output
        finally:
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

def run(bot,mode,task,lang,target,cancel):
    bot.start(cancel)
    return asyncio.run(launch(config(bot,lang),mode,cancel,task,target))[-1300:]
