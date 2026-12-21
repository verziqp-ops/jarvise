"""Compact visual-location hints. Always reverify against the current screenshot.
Persist only numerical fingerprints, hashed target/goal IDs and normalized points,
not raw pixels, screen text or executable input.
"""
import sqlite3
from contextlib import closing
from PIL import Image,ImageStat
from spatial_memory import digest,goal_key
from grounding import match_name,label_name

MAX_ROWS=384
MAX_READ=96
MAX_GOAL=12

def fingerprint(image):
    im=image.convert('L').resize((9,8),Image.Resampling.BILINEAR)
    values=list(im.getdata())
    value=0
    for y in range(8):
        for x in range(8):
            value=(value<<1)|int(values[y*9+x]>values[y*9+x+1])
    return f'{value:016x}'

def patch(image,point):
    x,y=point
    # Scale with the smaller screen dimension; supports ordinary DPI changes.
    radius=max(12,min(80,round(min(image.size)*.04)))
    return image.crop((max(0,x-radius),max(0,y-radius),min(image.width,x+radius),min(image.height,y+radius)))

def distance(a,b):
    return (int(a,16)^int(b,16)).bit_count()

def observation(image,label,point):
    if not label_name(label) or not all(0<=v<n for v,n in zip(point,image.size)):return None
    if len(point)!=2:return None
    region=patch(image,point)
    if min(region.size)<10 or ImageStat.Stat(region.convert('L')).stddev[0]<10:return None
    w,h=image.size
    return (digest(match_name(label)),round(point[0]*1000/w),round(point[1]*1000/h),round(w*1000/h),fingerprint(image),fingerprint(region))

def valid(row):
    return isinstance(row,(tuple,list)) and len(row)==6 and isinstance(row[0],str) and len(row[0])==64 and all(c in '0123456789abcdef' for c in row[0]) and all(type(n) is int for n in row[1:4]) and 0<=row[1]<1000 and 0<=row[2]<1000 and 100<=row[3]<=10000 and all(isinstance(v,str) and len(v)==16 and all(c in '0123456789abcdef' for c in v) for v in row[4:])

def candidates(image,label,rows):
    if not label_name(label):return []
    target=digest(match_name(label))
    w,h=image.size
    aspect=round(w*1000/h)
    screen=fingerprint(image)
    found=[]
    for row in rows[:MAX_READ+32]:
        if not valid(row) or row[0]!=target:continue
        _,x,y,a,s,p=row
        if abs(a-aspect)>max(50,aspect*.08) or distance(s,screen)>20:continue
        center=(min(w-1,round(x*w/1000)),min(h-1,round(y*h/1000)))
        if distance(p,fingerprint(patch(image,center)))<=10 and center not in found:
            found.append(center)
            if len(found)>=2:break
    return found

class VisualSpatial:
    def __init__(self,path):
        self.path=path

    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=1)
        try:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('CREATE TABLE IF NOT EXISTS positions(goal TEXT NOT NULL,target TEXT NOT NULL,x INTEGER NOT NULL,y INTEGER NOT NULL,aspect INTEGER NOT NULL,screen TEXT NOT NULL,patch TEXT NOT NULL,seen INTEGER NOT NULL,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(goal,target,x,y,aspect,screen,patch))')
            return db
        except BaseException:
            db.close()
            raise

    def prune(self,db):
        db.execute("DELETE FROM positions WHERE updated < datetime('now','-30 days')")
        db.execute('DELETE FROM positions WHERE rowid NOT IN (SELECT rowid FROM positions ORDER BY updated DESC,rowid DESC LIMIT ?)',(MAX_ROWS,))

    def learn(self,goal,rows,verified):
        if not self.path or not verified or not goal:return
        keys=list(dict.fromkeys(tuple(r) for r in rows if valid(r)))[:MAX_GOAL]
        if not keys:return
        with closing(self.connect()) as db,db:
            for row in keys:
                db.execute('INSERT INTO positions(goal,target,x,y,aspect,screen,patch,seen) VALUES(?,?,?,?,?,?,?,1) ON CONFLICT(goal,target,x,y,aspect,screen,patch) DO UPDATE SET seen=MIN(seen+1,100000),updated=CURRENT_TIMESTAMP',(goal_key(goal),*row))
            self.prune(db)

    def known(self,goal):
        if not self.path or not self.path.exists() or not goal:return []
        with closing(self.connect()) as db,db:
            self.prune(db)
            return [tuple(row) for row in db.execute('SELECT target,x,y,aspect,screen,patch FROM positions ORDER BY (goal=?) DESC,updated DESC,seen DESC LIMIT ?',(goal_key(goal),MAX_READ)) if valid(row)]

    def clear(self):
        if not self.path or not self.path.exists():return
        with closing(self.connect()) as db:
            with db:db.execute('DELETE FROM positions')
            db.execute('VACUUM')
