"""Local learning from observed recovery events, not executable action traces."""
from collections import Counter
from contextlib import closing
import hashlib
import sqlite3
import unicodedata

LESSONS={
    'focus_missing':'Verify the intended editable field before typing; if unavailable, ask for the correct field.',
    'target_name_missing':'Read the exact visible control name from the current UI; do not invent a target.',
    'target_not_verified':'Re-read UI Automation and the fresh screenshot; choose another verified visible route if evidence disagrees.',
    'invalid_coordinates':'Use the current frame dimensions and validated normalized coordinates only.',
    'repeated_action':'Do not repeat an input at an unchanged target. Inspect its result and reconsider the route.',
    'malformed_response':'Return one well-formed action matching the current schema.',
    'scope_no_text':'Respect the selected cursor scope; ask the user to select an appropriate editor if needed.',
    'unsupported_launch':'Use the visible app launcher or search UI within the current scope, not shell commands.',
    'invalid_or_unavailable_action':'Check supported capabilities before proposing input; ask if blocked.',
    'stale_target':'Re-read the fresh screen and verify the target again before proposing input.',
    'no_visible_change':'Check the result of the previous input rather than blindly resending it.',
    'no_progress':'Do not wait indefinitely on an unchanged interface. Choose another visible route or ask.',
    'model_unavailable':'Retry a failed read-only inference once; never automatically resend an input.',
    'completion_unverified':'Require current evidence that the full goal is complete; report uncertainty when absent.',
}
MAX_GOALS=200
RETENTION_DAYS=30

def signature(goal):
    return hashlib.sha256(' '.join(unicodedata.normalize('NFKC',goal).casefold().split()).encode('utf8')).hexdigest()

def bounded_counts(events):
    return Counter(code for code in list(events)[-256:] if isinstance(code,str) and code in LESSONS)

class Experience:
    def __init__(self,path):
        self.path=path

    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=1)
        try:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('CREATE TABLE IF NOT EXISTS lessons(goal TEXT NOT NULL, code TEXT NOT NULL, seen INTEGER NOT NULL, recovered INTEGER NOT NULL, failed INTEGER NOT NULL, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(goal,code))')
            return db
        except BaseException:
            db.close()
            raise

    def prune(self,db):
        db.execute("DELETE FROM lessons WHERE updated < datetime('now',?)",('-'+str(RETENTION_DAYS)+' days',))
        db.execute('DELETE FROM lessons WHERE goal NOT IN (SELECT goal FROM lessons GROUP BY goal ORDER BY MAX(updated) DESC,goal LIMIT ?)',(MAX_GOALS,))

    def record(self,goal,events,verified=False):
        counts=bounded_counts(events)
        if not self.path or not goal or not counts:return
        with closing(self.connect()) as db,db:
            for code,count in counts.items():
                # One recovered/failed task per code, not one per rejected proposal.
                db.execute('INSERT INTO lessons(goal,code,seen,recovered,failed) VALUES(?,?,?,?,?) ON CONFLICT(goal,code) DO UPDATE SET seen=MIN(100000,seen+excluded.seen), recovered=MIN(100000,recovered+excluded.recovered), failed=MIN(100000,failed+excluded.failed),updated=CURRENT_TIMESTAMP',
                    (signature(goal),code,count,int(verified),int(not verified)))
            self.prune(db)

    def relevant(self,goal,limit=4):
        if not self.path or not self.path.exists() or not goal:return []
        with closing(self.connect()) as db,db:
            self.prune(db)
            rows=list(db.execute('SELECT code,seen,recovered,failed FROM lessons WHERE goal=? ORDER BY seen DESC,code LIMIT ?',(signature(goal),max(1,min(4,limit)))))
        return [dict(code=code,seen=seen,recovered=recovered,failed=failed,guidance=LESSONS[code]) for code,seen,recovered,failed in rows if code in LESSONS]

    def clear(self):
        if not self.path or not self.path.exists():return
        with closing(self.connect()) as db:
            with db:db.execute('DELETE FROM lessons')
            db.execute('VACUUM')
