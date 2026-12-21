"""Bounded local memory maintenance. No inference, network, or generated facts."""
from contextlib import closing
import sqlite3
import threading
import time

IDLE_SECONDS=60
INTERVAL=600
STATES=frozenset(('verified','unverified','stopped','sent'))

def consolidate(rows):
    """Compress exact repeated requests while preserving mixed outcomes.
    Input newest first. No changes to original journal rows.
    """
    grouped={}
    for _,request,status,stamp in rows:
        if not isinstance(request,str) or status not in STATES:continue
        if request not in grouped:
            grouped[request]={'request':request,'status':status,'saved':stamp,'outcomes':{}}
        counts=grouped[request]['outcomes']
        counts[status]=counts.get(status,0)+1
    return list(grouped.values())

def maintain(stores,cancel):
    """Apply only existing retention policies to existing databases.
    No new stores, preference changes, or edits to project ideas/drafts.
    """
    completed=0
    errors=0
    for store in stores:
        if cancel.is_set():break
        try:
            if store is None or store.path is None or not store.path.exists():continue
            with closing(store.connect()) as db,db:
                db.execute('PRAGMA busy_timeout=150')
                if cancel.is_set():break
                store.prune(db)
                if cancel.is_set():
                    db.rollback()
                    break
            completed+=1
        except (OSError,sqlite3.Error,ValueError):errors+=1
    return completed,errors

class Dreaming:
    """One low-cost maintenance worker, only after continuous idle."""
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.idle_since=None
        self.next_at=0
        self.thread=None
        self.token=None
        self.result=None

    def cancel(self):
        self.idle_since=None
        if self.token:self.token.set()

    def tick(self,enabled,idle,stores):
        now=self.clock()
        if not enabled or not idle:
            self.cancel()
            return
        if self.idle_since is None:self.idle_since=now
        if self.thread and self.thread.is_alive():return
        if now-self.idle_since<IDLE_SECONDS or now<self.next_at:return
        self.next_at=now+INTERVAL
        token=self.token=threading.Event()
        def run():
            result=maintain(stores,token)
            if not token.is_set():self.result=result
        self.thread=threading.Thread(target=run,daemon=True,name='jarvis-memory-maintenance')
        self.thread.start()
