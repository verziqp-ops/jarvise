"""Bounded, local-only observation. No input injection, files or network."""
import threading
import time
from freefall.live.agent import diff_box

class ScreenFeed:
    def __init__(self,capture,interval=.5):
        self.capture=capture
        self.interval=interval
        self.cancel=threading.Event()
        self.lock=threading.Lock()
        self.image=None
        self.changed=None
        self.last_size=None
        self.quiet=0
        self.revision=0
        self.stamp=0.0
        self.error=None
        self.thread=None

    def sample(self):
        im=self.capture()
        if self.cancel.is_set():return
        with self.lock:
            if self.cancel.is_set():return
            # Keep only one full-resolution frame and a tiny grayscale
            # comparison image. Never store a second full screenshot.
            size=im.size
            tiny=im.convert('L').resize((160,max(1,round(size[1]*160/size[0]))))
            fraction,_=diff_box(self.changed,tiny)
            recovered=self.error is not None
            self.error=None
            if recovered or self.changed is None or self.last_size!=size or fraction>=.003:
                self.revision+=1
                self.changed=tiny
                self.last_size=size
                self.quiet=0
            else:self.quiet=min(12,self.quiet+1)
            self.image=im
            self.stamp=time.monotonic()

    def start(self):
        def run():
            while not self.cancel.is_set():
                try:self.sample()
                except Exception as exc:
                    with self.lock:
                        self.error=str(exc) or type(exc).__name__
                        self.image=None
                        self.stamp=0.0
                    if self.cancel.wait(3):return
                    continue
                delay=min(2.0,self.interval*(1+self.quiet//4))
                if self.cancel.wait(delay):return
        self.thread=threading.Thread(target=run,daemon=True)
        self.thread.start()
        return self

    def snapshot(self):
        with self.lock:
            return self.revision,self.image,self.stamp,self.error

    def stop(self):
        self.cancel.set()
        with self.lock:
            self.image=self.changed=None
