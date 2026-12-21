"""Measured admission for speculative speech previews; no extra ASR process."""
from collections import deque
import threading
import statistics

class SpeechBudget:
    def __init__(self):
        self.lock=threading.Lock()
        self.samples=deque(maxlen=5)
        self.config=None
    def reset(self):
        with self.lock:
            self.samples.clear()
            self.config=None
    def observe(self,config,audio_seconds,elapsed):
        if audio_seconds<.4 or elapsed<=0:return
        with self.lock:
            if self.config!=config:
                self.samples.clear()
                self.config=config
            self.samples.append(elapsed/audio_seconds)
    def permits(self,config,audio_seconds):
        # A preview is optional. Until we know this installed engine is fast,
        # never let speculative decoding compete with the final utterance.
        with self.lock:
            if config!=self.config or not self.samples:return False
            rtf=max(self.samples)
        return 1.75<=audio_seconds<=6 and rtf<=.45 and audio_seconds*rtf<=1.8
