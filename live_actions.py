"""Small, explicitly approved repeat controller; no model or Windows imports."""
import re

STOP_WORDS=frozenset(('зупини роботу','останови работу','stop working','стоп','stop','скасувати','отмена','зупинись','зупинися','зупини','остановись','останови','припини','досить','хватит'))

def is_stop(text):
    return text.lower().strip(' .,!?') in STOP_WORDS

def repeat_text(text):
    return re.sub(r'^(натискай|нажимай|тисни|клікай|кликай)(?=\s|$)','натисни',text.strip(),flags=re.I)

class RepeatAction:
    """A single user-approved action at one verified target; no catch-up burst."""
    def __init__(self,op,pos,target,bound,image,now,interval=1.0):
        if op not in ('click','up','down') or interval<1:raise ValueError('repeat')
        self.op,self.pos,self.target,self.bound,self.image=op,pos,target,bound,image
        self.interval=interval
        self.next=now+interval
        self.stopped=False

    def stop(self):
        self.stopped=True

    def tick(self,now,paused,verify,send):
        if self.stopped or paused or now<self.next:return False
        try:
            verify()
            if self.stopped:return False
            send()
        except Exception:
            self.stop()
            raise
        self.next=now+self.interval
        return True
