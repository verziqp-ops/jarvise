"""Explicit local project workspaces; project content is historical data."""
import json
import sqlite3
from contextlib import closing

MAX_PROJECTS=32
MAX_EVENTS=100

def name_key(name):
    from context_memory import SENSITIVE
    if not isinstance(name,str):raise ValueError('project name')
    name=' '.join(name.split())
    if not 1<=len(name)<=80 or not name.isprintable() or SENSITIVE.search(name):raise ValueError('project name')
    return name.casefold(),name

class ProjectMemory:
    def __init__(self,path):
        self.path=path

    def connect(self):
        if self.path is None:raise ValueError('project memory unavailable')
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=1)
        try:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('PRAGMA foreign_keys=ON')
            db.execute("CREATE TABLE IF NOT EXISTS workspaces(key TEXT PRIMARY KEY,name TEXT NOT NULL,ideas TEXT NOT NULL DEFAULT '[]',draft TEXT NOT NULL DEFAULT '',updated TEXT DEFAULT CURRENT_TIMESTAMP)")
            db.execute('CREATE TABLE IF NOT EXISTS selection(id INTEGER PRIMARY KEY CHECK(id=1),project TEXT REFERENCES workspaces(key) ON DELETE SET NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,project TEXT NOT NULL REFERENCES workspaces(key) ON DELETE CASCADE,request TEXT NOT NULL,status TEXT NOT NULL,saved TEXT DEFAULT CURRENT_TIMESTAMP)')
            return db
        except BaseException:
            db.close()
            raise

    def names(self):
        if not self.path or not self.path.exists():return []
        with closing(self.connect()) as db:
            return list(db.execute('SELECT key,name FROM workspaces ORDER BY updated DESC,name LIMIT ?',(MAX_PROJECTS,)))

    def current(self):
        if not self.path or not self.path.exists():return None
        with closing(self.connect()) as db:
            row=db.execute('SELECT project FROM selection WHERE id=1').fetchone()
        return row[0] if row else None

    def get(self,key):
        if not self.path or not self.path.exists() or not key:return None
        from idea_session import valid
        from drafts import valid as draft_ok
        from context_memory import SENSITIVE
        with closing(self.connect()) as db:
            row=db.execute('SELECT name,ideas,draft FROM workspaces WHERE key=?',(key,)).fetchone()
        if not row:return None
        name,raw,draft=row
        rows=json.loads(raw)
        if not valid(rows) or (draft and (not draft_ok(draft) or SENSITIVE.search(draft))):raise ValueError('invalid workspace')
        return name,rows,draft

    def activate(self,name,create=False):
        key,label=name_key(name)
        with closing(self.connect()) as db,db:
            exists=db.execute('SELECT 1 FROM workspaces WHERE key=?',(key,)).fetchone()
            if not exists:
                if not create:raise ValueError('unknown project')
                if db.execute('SELECT COUNT(*) FROM workspaces').fetchone()[0]>=MAX_PROJECTS:raise ValueError('project limit')
                db.execute('INSERT INTO workspaces(key,name) VALUES(?,?)',(key,label))
            db.execute('INSERT INTO selection(id,project) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET project=excluded.project',(key,))
        return key

    def leave(self):
        if not self.path or not self.path.exists():return
        with closing(self.connect()) as db,db:db.execute('DELETE FROM selection')

    def save(self,key,rows=None,draft=None):
        from idea_session import valid
        from drafts import valid as draft_ok
        from context_memory import SENSITIVE
        if rows is not None and not valid(rows):raise ValueError('ideas')
        if draft is not None and (not isinstance(draft,str) or (draft and (not draft_ok(draft) or SENSITIVE.search(draft)))):raise ValueError('draft')
        with closing(self.connect()) as db,db:
            if not db.execute('SELECT 1 FROM workspaces WHERE key=?',(key,)).fetchone():raise ValueError('missing project')
            if rows is not None:db.execute('UPDATE workspaces SET ideas=?,updated=CURRENT_TIMESTAMP WHERE key=?',(json.dumps(rows,ensure_ascii=False),key))
            if draft is not None:db.execute('UPDATE workspaces SET draft=?,updated=CURRENT_TIMESTAMP WHERE key=?',(draft,key))

    def prune(self,db):
        db.execute("DELETE FROM tasks WHERE saved < datetime('now','-30 days')")
        db.execute('DELETE FROM tasks WHERE id IN (SELECT id FROM (SELECT id,ROW_NUMBER() OVER (PARTITION BY project ORDER BY id DESC) AS rank FROM tasks) WHERE rank>?)',(MAX_EVENTS,))

    def record(self,key,request,status):
        from context_memory import clean
        request=clean(request,320)
        if not request or status not in ('verified','unverified','stopped','sent'):return
        with closing(self.connect()) as db,db:
            db.execute('INSERT INTO tasks(project,request,status) VALUES(?,?,?)',(key,request,status))
            db.execute("DELETE FROM tasks WHERE saved < datetime('now','-30 days')")
            db.execute('DELETE FROM tasks WHERE project=? AND id NOT IN (SELECT id FROM tasks WHERE project=? ORDER BY id DESC LIMIT ?)',(key,key,MAX_EVENTS))

    def tasks(self,key,limit=MAX_EVENTS):
        if not self.path or not self.path.exists() or not key:return []
        with closing(self.connect()) as db,db:
            db.execute("DELETE FROM tasks WHERE saved < datetime('now','-30 days')")
            return list(db.execute('SELECT id,request,status,saved FROM tasks WHERE project=? ORDER BY id DESC LIMIT ?',(key,max(1,min(MAX_EVENTS,int(limit))))))

    def delete_task(self,key,task_id):
        if not self.path or not self.path.exists():return
        with closing(self.connect()) as db,db:
            db.execute('DELETE FROM tasks WHERE project=? AND id=?',(key,int(task_id)))

    def clear_tasks(self):
        if not self.path or not self.path.exists():return
        with closing(self.connect()) as db,db:db.execute('DELETE FROM tasks')

    def delete(self,key):
        with closing(self.connect()) as db,db:db.execute('DELETE FROM workspaces WHERE key=?',(key,))

class WorkspaceIdeas:
    """Adapter compatible with the existing Ideas API."""
    def __init__(self,store,key,rows):
        self.store,self.key,self.rows=store,key,list(rows)
        self.error=False

    def replace(self,rows):
        self.store.save(self.key,rows=rows)
        self.rows=list(rows)
        self.error=False

    def append(self,text):
        self.replace([*self.rows,text.strip()])

    def text(self):
        return '\n'.join(f'{i+1}. {row}' for i,row in enumerate(self.rows))

def project_key(scope):
    return scope[1] if isinstance(scope,tuple) and len(scope)==2 and scope[0]=='project' and isinstance(scope[1],str) else None
