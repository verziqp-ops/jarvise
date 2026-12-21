"""Opt-in, bounded local desktop task journal."""
import sqlite3
from contextlib import closing
MAX_EVENTS=300
DAYS=30
STATES=('verified','unverified','stopped','sent')

class TaskJournal:
    def __init__(self,path):
        self.path=path

    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=1)
        try:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, request TEXT NOT NULL, status TEXT NOT NULL, saved TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
            return db
        except BaseException:
            db.close()
            raise

    def prune(self,db):
        db.execute("DELETE FROM events WHERE saved < datetime('now',?)",('-'+str(DAYS)+' days',))
        db.execute('DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT ?)',(MAX_EVENTS,))

    def add(self,request,status):
        if not isinstance(request,str) or not request or len(request)>320 or status not in STATES:
            raise ValueError('invalid task journal entry')
        with closing(self.connect()) as db,db:
            db.execute('INSERT INTO events(request,status) VALUES (?,?)',(request,status))
            self.prune(db)

    def recent(self,limit=8):
        if not self.path.exists():return []
        with closing(self.connect()) as db,db:
            self.prune(db)
            return list(db.execute('SELECT id,request,status,saved FROM events ORDER BY id DESC LIMIT ?',(max(1,min(MAX_EVENTS,int(limit))),)))

    def delete(self,key):
        if not self.path.exists():return
        with closing(self.connect()) as db,db:
            db.execute('DELETE FROM events WHERE id=?',(int(key),))

    def clear(self):
        if not self.path.exists():return
        with closing(self.connect()) as db:
            with db:db.execute('DELETE FROM events')
            db.execute('VACUUM')
