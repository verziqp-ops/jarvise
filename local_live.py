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
        self.revision=0
        self.stamp=0.0
        self.error=None
        self.thread=None

    def sample(self):
        im=self.capture()
        if self.cancel.is_set():return
        with self.lock:
            if self.cancel.is_set():return
            fraction,_=diff_box(self.changed,im)
            if self.changed is None or fraction>=.003:
                self.revision+=1
                self.changed=im.copy()
            self.image=im
            self.stamp=time.monotonic()

    def start(self):
        def run():
            while not self.cancel.is_set():
                try:self.sample()
                except Exception as exc:
                    with self.lock:self.error=str(exc) or type(exc).__name__
                    return
                if self.cancel.wait(self.interval):return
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
