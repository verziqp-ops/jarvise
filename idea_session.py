"""Explicit local dictation session. Captured utterances are data, not GUI commands."""
import json
import os
import re
import tempfile
from context_memory import SENSITIVE
MAX_CHARS=6000
MAX_ITEMS=40

def action(text):
    s=' '.join(text.casefold().replace('’',"'").replace('ʼ',"'").strip(' .,!?').split())
    s=re.sub(r'^(?:(?:джарвіс|jarvis|чуєш|слухай|ну|давай)[, ]+)+','',s)
    if s in ("запам'ятовуй ідеї","запам'ятай ідеї","запамятовуй ідеї","запамятай ідеї","записуй ідеї","почни запис ідей","починай записувати ідеї","запоминай идеи","начни запись идей"):return 'start'
    if s in ("стоп запис ідей","заверши запис ідей","закінчи запис ідей","припини запис ідей","досить записувати","закончи запись идей"):return 'pause'
    if s in ("зроби з усіх ідей нормальний промпт","зроби промпт","зроби з цього промпт","зроби з усіх ідей промпт","перероби всі ідеї в промпт","перероби ідеї в промпт","зроби нормальний промпт","сделай промпт из всех идей","сделай промпт"):return 'prompt'
    if s in ("відкрий chatgpt і напиши всі ідеї","відкрий чат гпт і напиши всі ідеї","напиши всі ідеї в chatgpt","напиши всі ідеї в чат гпт","передай всі ідеї в chatgpt","открой chatgpt и напиши все идеи"):return 'share_ideas'
    if s in ("надішли промпт в chatgpt","надішли промпт у chatgpt","надішли промпт в чат гпт","передай промпт в chatgpt","відкрий chatgpt з промптом","отправь промпт в chatgpt"):return 'share_prompt'
    return None

def valid(rows):
    return isinstance(rows,list) and len(rows)<=MAX_ITEMS and all(isinstance(x,str) and 1<=len(x.strip())<=1200 and all(c.isprintable() or c in '\n\t' for c in x) and not SENSITIVE.search(x) for x in rows) and sum(len(x) for x in rows)<=MAX_CHARS

class Ideas:
    def __init__(self,path):
        self.path=path
        self.rows=[]
        self.error=False
        try:
            if path and path.exists():
                with path.open('rb') as fp:data=fp.read(100001)
                if len(data)>100000:raise ValueError('ideas too large')
                rows=json.loads(data.decode('utf8'))
                if not valid(rows):raise ValueError('invalid ideas')
                self.rows=rows
        except (OSError,ValueError):self.error=True
    def replace(self,rows):
        if not valid(rows):raise ValueError('ideas full, invalid or sensitive')
        if self.path:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            temp=None
            try:
                with tempfile.NamedTemporaryFile(dir=self.path.parent,delete=False) as fp:
                    temp=fp.name
                    fp.write(json.dumps(rows,ensure_ascii=False).encode('utf8'))
                os.replace(temp,self.path)
            finally:
                if temp and os.path.exists(temp):os.unlink(temp)
        self.rows=list(rows)
        self.error=False
    def append(self,text):
        if self.error:raise ValueError('unreadable previous session')
        self.replace([*self.rows,text.strip()])
    def text(self):
        return '\n'.join(f'{i+1}. {row}' for i,row in enumerate(self.rows))
