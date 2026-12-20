"""Optional resident Whisper, local only, one serialized inference at a time."""
import io
import json
import secrets
import socket
import subprocess
import threading
import time
import urllib.request
import wave

def prompt(lang):
    if lang=='uk':return 'Українська мова. Google, YouTube, Jarvis, Freefall, Telegram, Discord, калькулятор, налаштування, курсор.'
    if lang=='ru':return 'Русский язык. Google, YouTube, Jarvis, Freefall, Telegram, Discord, калькулятор, настройки, курсор.'
    return ''

def multipart(pcm,lang):
    buf=io.BytesIO()
    with wave.open(buf,'wb') as wav:
        wav.setparams((1,2,16000,0,'NONE',''))
        wav.writeframes(pcm)
    boundary=secrets.token_hex(24)
    out=bytearray()
    for k,v in [('language',lang),('response_format','json'),('no_context','true'),('prompt',prompt(lang))]:
        out.extend(('--'+boundary+'\r\nContent-Disposition: form-data; name="'+k+'"\r\n\r\n'+v+'\r\n').encode())
    out.extend(('--'+boundary+'\r\nContent-Disposition: form-data; name="file"; filename="voice.wav"\r\nContent-Type: audio/wav\r\n\r\n').encode())
    out.extend(buf.getvalue())
    out.extend(('\r\n--'+boundary+'--\r\n').encode())
    return bytes(out),'multipart/form-data; boundary='+boundary

class WarmSpeech:
    def __init__(self):
        self.lock=threading.RLock()
        self.proc=None
        self.session=None
        self.url=None
        self.backend=None
        self.config=None
        self.failed=set()
        self.http=urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def enable(self):
        self.close()
        with self.lock:
            self.session=threading.Event()
            self.failed.clear()
            return self.session

    def close(self):
        with self.lock:
            if self.session:self.session.set()
            self.session=None
            self._stop()

    def _stop(self):
        proc,self.proc=self.proc,None
        self.url=self.backend=self.config=None
        if proc is not None:
            if proc.poll() is None:proc.kill()
            proc.wait(timeout=5)

    def ensure(self,candidates,model,threads,session,cancel):
        if session is None or session.is_set() or cancel.is_set():raise InterruptedError
        candidates=list(candidates)
        with self.lock:
            if self.session is not session:raise InterruptedError
            if self.proc and self.proc.poll() is None and self.url and any(self.config==(str(folder/'whisper-server.exe'),str(model),threads) for _,folder in candidates):return
        for backend,folder in candidates:
            exe=folder/'whisper-server.exe'
            if not exe.is_file():continue
            config=(str(exe),str(model),threads)
            with self.lock:
                if self.session is not session or cancel.is_set():raise InterruptedError
                if config in self.failed:continue
                if self.config==config and self.proc and self.proc.poll() is None and self.url:return
                self._stop()
                with socket.socket() as sock:
                    sock.bind(('127.0.0.1',0))
                    port=sock.getsockname()[1]
                route='/'+secrets.token_hex(32)
                url='http://127.0.0.1:'+str(port)+route
                args=[str(exe),'--host','127.0.0.1','--port',str(port),'--request-path',route,
                      '-m',str(model),'-t',str(threads),'-bs','1','-bo','1','-nf','-nt','-nc']
                if backend=='CPU':args+=['-ng']
                try:proc=self.proc=subprocess.Popen(args,cwd=folder,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                except OSError:
                    self.failed.add(config)
                    continue
            try:
                deadline=time.monotonic()+35
                while time.monotonic()<deadline:
                    if session.is_set() or cancel.is_set():raise InterruptedError
                    if proc.poll() is not None:break
                    try:
                        with self.http.open(url+'/health',timeout=.5) as res:
                            if json.load(res).get('status')=='ok':
                                with self.lock:
                                    if self.session is not session or self.proc is not proc or cancel.is_set():raise InterruptedError
                                    self.url,self.backend,self.config=url,backend,config
                                return
                    except (OSError,ValueError):pass
                    if session.wait(.1):raise InterruptedError
            finally:
                with self.lock:
                    if self.proc is proc and not self.url:
                        self._stop()
                        if self.session is session and not cancel.is_set():self.failed.add(config)
        raise RuntimeError('resident Whisper not available')

    def infer(self,pcm,lang,cancel):
        with self.lock:
            url,backend,session=self.url,self.backend,self.session
        if not url or not session or session.is_set() or cancel.is_set():raise InterruptedError
        body,content_type=multipart(pcm,lang)
        req=urllib.request.Request(url+'/inference',body,{'Content-Type':content_type})
        try:
            with self.http.open(req,timeout=25) as response:
                result=json.load(response)
            if cancel.is_set() or session.is_set():raise InterruptedError
            if not isinstance(result.get('text'),str):raise ValueError('invalid speech response')
            return result['text'].strip(),backend
        except InterruptedError:raise
        except (OSError,ValueError):
            with self.lock:
                if self.session is session:
                    if self.config:self.failed.add(self.config)
                    self._stop()
            raise
