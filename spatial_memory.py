"""Verified UI structure hints. No stored screenshots, names, or click coordinates."""
from contextlib import closing
import hashlib
import sqlite3
import unicodedata
from grounding import match_name

TYPES=frozenset(('ControlType.Button','ControlType.MenuItem','ControlType.TabItem',
    'ControlType.CheckBox','ControlType.RadioButton','ControlType.ListItem','ControlType.TreeItem',
    'ControlType.Edit'))
MAX_ROWS=400
MAX_PER_GOAL=12

def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def goal_key(goal):
    return digest(' '.join(unicodedata.normalize('NFKC',goal).casefold().split()))

def identity(row):
    if row.get('type') not in TYPES or not isinstance(row.get('name'),str):return None
    name=match_name(row['name'])
    if not name:return None
    return digest(row['type']+'\0'+name)

def observed_control(rows,label,point):
    """A learning candidate must match one uniquely identified current UIA row."""
    matches=[r for r in rows if match_name(r.get('name',''))==match_name(label)]
    if len(matches)!=1:return None
    row=matches[0]
    if tuple(row.get('point',()))!=tuple(point):return None
    return identity(row)

def prioritize(rows,known):
    """Reorder fresh rows only; never fabricate missing controls."""
    keys=set(known)
    if not keys:return rows
    counts={}
    for row in rows:
        key=identity(row)
        if key:counts[key]=counts.get(key,0)+1
    return sorted(rows,key=lambda r: not (identity(r) in keys and counts.get(identity(r))==1))

class SpatialMemory:
    def __init__(self,path):
        self.path=path

    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=1)
        try:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('CREATE TABLE IF NOT EXISTS controls(goal TEXT NOT NULL,control TEXT NOT NULL,seen INTEGER NOT NULL,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(goal,control))')
            return db
        except BaseException:
            db.close()
            raise

    def prune(self,db):
        db.execute("DELETE FROM controls WHERE updated < datetime('now','-30 days')")
        db.execute('DELETE FROM controls WHERE rowid NOT IN (SELECT rowid FROM controls ORDER BY updated DESC, rowid DESC LIMIT ?)',(MAX_ROWS,))

    def learn(self,goal,keys,verified):
        if not self.path or not verified or not goal:return
        keys=list(dict.fromkeys(k for k in keys if isinstance(k,str) and len(k)==64 and all(c in '0123456789abcdef' for c in k)))[:MAX_PER_GOAL]
        if not keys:return
        with closing(self.connect()) as db,db:
            for key in keys:
                db.execute('INSERT INTO controls(goal,control,seen) VALUES(?,?,1) ON CONFLICT(goal,control) DO UPDATE SET seen=MIN(seen+1,100000),updated=CURRENT_TIMESTAMP',(goal_key(goal),key))
            db.execute('DELETE FROM controls WHERE goal=? AND control NOT IN (SELECT control FROM controls WHERE goal=? ORDER BY seen DESC,updated DESC LIMIT ?)',(goal_key(goal),goal_key(goal),MAX_PER_GOAL))
            self.prune(db)

    def known(self,goal):
        if not self.path or not self.path.exists() or not goal:return []
        with closing(self.connect()) as db,db:
            self.prune(db)
            return [row[0] for row in db.execute('SELECT control FROM controls WHERE goal=? ORDER BY seen DESC,control LIMIT ?',(goal_key(goal),MAX_PER_GOAL))]

    def clear(self):
        if not self.path or not self.path.exists():return
        with closing(self.connect()) as db:
            with db:db.execute('DELETE FROM controls')
            db.execute('VACUUM')
