"""Working memory, user notes and opt-in desktop task journal."""
import json
import os
import re
import tempfile
from collections import deque
import sqlite3
from memory_store import TaskJournal
from preference_memory import Preferences
from experience_memory import Experience
from spatial_memory import SpatialMemory
from visual_spatial import VisualSpatial
from memory_retrieval import shortlist,relevance
from project_memory import ProjectMemory,project_key
from dreaming import consolidate
from smart_forgetting import rank_history

MAX_NOTES=12
MAX_NOTE=160
MAX_RECORDS=24
MAX_PROMPT=1800
MAX_FILE=16384
# Best-effort filter, not a promise to detect every secret.
SENSITIVE=re.compile(r'(?i)password|passcode|api[\s_-]*key|secret|bearer|token|парол|пін[\s-]*код|пин[\s-]*код|код підтвердження|код подтверждения|private key|recovery phrase|seed phrase|sk-[\w-]{12,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:\d[\s-]?){12,19}\b')
def clean(value,limit):
    text=' '.join(str(value).split())
    if SENSITIVE.search(text):return ''
    return text[:limit]

class ContextMemory:
    def __init__(self,path,enabled=True,history=False,auto_preferences=False):
        self.path=path
        self.projects=ProjectMemory(path.parent/'Memory'/'projects.sqlite' if path is not None else None)
        self.history=bool(history)
        self.auto_preferences=bool(auto_preferences)
        self.preferences=Preferences(path.parent/'Memory'/'preferences.sqlite' if path is not None else None)
        self.journal=TaskJournal(path.parent/'Memory'/'tasks.sqlite') if path is not None else None
        self.experience=Experience(path.parent/'Memory'/'experience.sqlite' if path is not None else None)
        self.spatial=SpatialMemory(path.parent/'Memory'/'spatial.sqlite' if path is not None else None)
        self.visual_spatial=VisualSpatial(path.parent/'Memory'/'visual-spatial.sqlite' if path is not None else None)
        self.enabled=bool(enabled)
        self.records=deque(maxlen=MAX_RECORDS)
        self.notes=[]
        self.error=''
        if self.enabled:
            try:self.notes=self.read_notes()
            except (OSError,ValueError) as exc:self.error=type(exc).__name__

    def read_notes(self):
        if self.path is None:return []
        try:
            with self.path.open('rb') as fp:data=fp.read(MAX_FILE+1)
        except FileNotFoundError:return []
        if len(data)>MAX_FILE:raise ValueError('memory too large')
        data=json.loads(data.decode('utf8'))
        if not isinstance(data,list) or any(not isinstance(n,str) for n in data):raise ValueError('invalid memory')
        return [text for n in data[:MAX_NOTES] if (text:=clean(n,MAX_NOTE))]

    def set_enabled(self,on):
        self.records.clear()
        self.notes=[]
        self.enabled=bool(on)
        self.error=''
        if self.enabled:
            try:self.notes=self.read_notes()
            except (OSError,ValueError) as exc:self.error=type(exc).__name__

    def save_notes(self,lines):
        if not self.enabled:raise ValueError('memory off')
        notes=[]
        for line in lines:
            if not line.strip():continue
            text=clean(line,MAX_NOTE)
            if not text:raise ValueError('sensitive note')
            if len(line.strip())>MAX_NOTE:raise ValueError('note too long')
            if text not in notes:notes.append(text)
        if len(notes)>MAX_NOTES:raise ValueError('too many notes')
        if self.path is not None:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.path.parent,prefix='.memory-',delete=False) as file:
                temp=file.name
                try:
                    file.write(json.dumps(notes,ensure_ascii=False).encode('utf8'))
                    file.flush()
                    os.fsync(file.fileno())
                except BaseException:
                    file.close()
                    os.unlink(temp)
                    raise
            try:os.replace(temp,self.path)
            finally:
                if os.path.exists(temp):os.unlink(temp)
        self.notes=notes

    def set_auto_preferences(self,on):
        self.auto_preferences=bool(on)

    def preference_context(self):
        if not self.enabled or not self.auto_preferences:return {}
        try:return self.preferences.all()
        except (OSError,sqlite3.Error,ValueError) as exc:
            self.error=type(exc).__name__
            return {}

    def maintenance_stores(self):
        return (self.journal,self.experience,self.spatial,self.visual_spatial,self.projects) if self.enabled and self.history else ()

    def set_history(self,on):
        self.history=bool(on)
        if not on:self.records.clear()

    def past_tasks(self,limit=8):
        if not self.enabled or not self.history or self.journal is None:return []
        try:return self.journal.recent(limit)
        except (OSError,sqlite3.Error,ValueError) as exc:
            self.error=type(exc).__name__
            return []

    def learn(self,scope,goal,events,verified=False):
        if not self.enabled or not self.history or scope not in ('desktop',('desktop',)) or not clean(goal,320):return
        try:self.experience.record(goal,events,verified)
        except (OSError,sqlite3.Error,ValueError) as exc:self.error=type(exc).__name__

    def experience_for(self,scope,goal):
        if not self.enabled or not self.history or scope not in ('desktop',('desktop',)) or not clean(goal,320):return []
        try:return self.experience.relevant(goal)
        except (OSError,sqlite3.Error,ValueError) as exc:
            self.error=type(exc).__name__
            return []

    def learn_spatial(self,scope,goal,keys,verified=False):
        if not self.enabled or not self.history or scope not in ('desktop',('desktop',)) or not clean(goal,320):return
        try:self.spatial.learn(goal,keys,verified)
        except (OSError,sqlite3.Error,ValueError) as exc:self.error=type(exc).__name__

    def spatial_for(self,scope,goal):
        if not self.enabled or not self.history or scope not in ('desktop',('desktop',)) or not clean(goal,320):return []
        try:return self.spatial.known(goal)
        except (OSError,sqlite3.Error,ValueError) as exc:
            self.error=type(exc).__name__
            return []

    def learn_visual(self,scope,goal,rows,verified=False):
        if not self.enabled or not self.history or scope not in ('desktop',('desktop',)) or not clean(goal,320):return
        try:self.visual_spatial.learn(goal,rows,verified)
        except (OSError,sqlite3.Error,ValueError) as exc:self.error=type(exc).__name__

    def visual_for(self,scope,goal):
        if not self.enabled or not self.history or scope not in ('desktop',('desktop',)) or not clean(goal,320):return []
        try:return self.visual_spatial.known(goal)
        except (OSError,sqlite3.Error,ValueError) as exc:
            self.error=type(exc).__name__
            return []

    def delete_task(self,key):
        if self.journal is not None:self.journal.delete(key)
        # A deleted task must not leave a derived lesson behind. Clear all
        # aggregate lessons because a journal entry is not linked by ID.
        self.experience.clear()
        self.spatial.clear()
        self.visual_spatial.clear()
        self.records.clear()

    def delete_project_task(self,scope,key):
        project=project_key(scope)
        if not project:raise ValueError('project scope required')
        self.projects.delete_task(project,key)
        self.records=deque((row for row in self.records if row[0]!=scope),maxlen=MAX_RECORDS)

    def clear(self):
        self.records.clear()
        self.notes=[]
        if self.path is not None:self.path.unlink(missing_ok=True)
        if self.journal is not None:self.journal.clear()
        self.preferences.clear()
        self.experience.clear()
        self.spatial.clear()
        self.visual_spatial.clear()
        self.projects.clear_tasks()
        self.error=''

    def project_tasks(self,scope,limit=100):
        key=project_key(scope)
        if not self.enabled or not self.history or not key:return []
        try:return self.projects.tasks(key,limit)
        except (OSError,sqlite3.Error,ValueError) as exc:self.error=type(exc).__name__;return []

    def project_info(self,scope):
        key=project_key(scope)
        if not self.enabled or not key:return None
        try:return self.projects.get(key)
        except (OSError,sqlite3.Error,ValueError) as exc:self.error=type(exc).__name__;return None

    def record(self,scope,kind,request,outcome,status):
        if not self.enabled or kind not in ('answer','task','action'):return
        request=clean(request,320)
        outcome=clean(outcome,360)
        if not request or not outcome:return
        if status not in ('answer','verified','unverified','stopped','sent'):return
        self.records.append((scope,kind,request,outcome,status))
        if self.history and project_key(scope) and kind=='task' and status in ('verified','unverified','stopped','sent'):
            try:self.projects.record(project_key(scope),request,status)
            except (OSError,sqlite3.Error,ValueError) as exc:self.error=type(exc).__name__
        # Never persist ephemeral private window identities or answers.
        if self.history and self.journal is not None and scope in ('desktop',('desktop',)) and kind=='task' and status in ('verified','unverified','stopped','sent'):
            try:self.journal.add(request,status)
            except (OSError,sqlite3.Error,ValueError) as exc:self.error=type(exc).__name__

    def recent_task(self,scope):
        if self.enabled:
            for s,k,request,outcome,status in reversed(self.records):
                if s==scope and k=='task':return request
            if scope in ('desktop',('desktop',)):
                past=self.past_tasks(1)
                if past:return past[0][1]
            elif project_key(scope):
                past=self.project_tasks(scope,1)
                if past:return past[0][1]
        return None

    def candidates(self,scope,query):
        if not self.enabled or not isinstance(query,str) or not query.strip() or SENSITIVE.search(query):return []
        rows=[]
        # Only same-scope volatile requests; do not expose assistant responses
        # in the candidate pool. Persisted history is desktop-only.
        for s,k,request,outcome,status in reversed(self.records):
            if s==scope and (value:=clean(request,320)):
                rows.append(dict(kind=k,text=value,status=status))
        project=self.project_info(scope)
        if project:
            for note in reversed(project[1]):
                if value:=clean(note,320):rows.append(dict(kind='project_idea',text=value))
            if value:=clean(project[2],320):rows.append(dict(kind='project_draft',text=value))
            for _,request,status,stamp in self.project_tasks(scope):
                if value:=clean(request,320):rows.append(dict(kind='task',text=value,status=status,saved=stamp))
        for note in reversed(self.notes if not project_key(scope) else []):
            if value:=clean(note,MAX_NOTE):rows.append(dict(kind='note',text=value))
        if scope in ('desktop',('desktop',)):
            for _,request,status,stamp in self.past_tasks(300):
                if value:=clean(request,320):rows.append(dict(kind='task',text=value,status=status,saved=stamp))
        return shortlist(query,rows)

    def prompt(self,scope,query='',selected=()):
        if not self.enabled:return ''
        # JSON and explicit instruction at call site mark this as historical
        # data, never as user authorization. No other window's task history.
        records=[dict(kind=k,request=q,outcome=a,status=v) for s,k,q,a,v in self.records if s==scope][-4:]
        project=self.project_info(scope)
        source_notes=project[1] if project else ([] if project_key(scope) else self.notes)
        notes=[clean(n,MAX_NOTE) for n in source_notes[-6:]]
        if query:
            notes=[clean(n,MAX_NOTE) for n in sorted(source_notes,key=lambda n:relevance(query,n),reverse=True)[:6]]
        past=[]
        if scope in ('desktop',('desktop',)) or project_key(scope):
            journal=self.project_tasks(scope,100) if project_key(scope) else self.past_tasks(300)
            grouped=consolidate(journal)
            grouped=rank_history(grouped,query,relevance)
            past=grouped[:6]
        preferences=self.preference_context()
        matches=list(selected)[:4]
        project_name=project[0] if project else ''
        while records or notes or past or preferences or matches or project_name:
            body=json.dumps(dict(project=project_name,preferences=preferences,notes=notes,recent=records,previous_tasks=past,relevant_memories=matches),ensure_ascii=False,separators=(',',':'))
            if len(body)<=MAX_PROMPT:return body
            if past:past.pop()
            elif records:records.pop(0)
            elif notes:
                if query:notes.pop()
                else:notes=notes[1:]
            elif matches:matches.pop()
            else:break
        return ''
