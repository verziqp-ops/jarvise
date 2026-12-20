"""Pure geometry and strict target-verification helpers. No input posting."""
import json
import re

def grid_point(point,size):
    return tuple(min(n-1,int(v*n/1000)) for v,n in zip(point,size))

def to_grid(point,size):
    # Choose the middle of the pixel bin. Upstream Freefall uses floor.
    return tuple(min(999,round((v+.5)*1000/n)) for v,n in zip(point,size))

def label_name(value):
    if not isinstance(value,str) or not value.strip() or not value.isprintable() or len(value)>96:return None
    return value.strip()

def named_target(raw):
    try:
        d=json.loads(raw)
        return label_name(d.get('target')) if isinstance(d,dict) else None
    except (ValueError,TypeError):return None

def unique_center(rows,label):
    if not label:return None
    def norm(s):return ' '.join(re.findall(r'\w+',s.casefold()))
    points={tuple(r['point']) for r in rows if norm(r['name'])==norm(label)}
    return next(iter(points)) if len(points)==1 else None

def crop_box(point,size,width=512,height=384):
    x,y=point;w,h=size
    cw,ch=min(w,width),min(h,height)
    l=max(0,min(w-cw,x-cw//2))
    t=max(0,min(h-ch,y-ch//2))
    return l,t,l+cw,t+ch

def checked_crop(raw,box):
    """Only a positive, exact reply can produce a corrected point."""
    try:
        d=json.loads(raw)
        if not isinstance(d,dict) or set(d)!={'match','point'} or d['match'] is not True:return None
        p=d['point']
        if not isinstance(p,list) or len(p)!=2 or any(type(v) is not int or not 0<=v<=1000 for v in p):return None
        l,t,r,b=box
        x,y=grid_point(p,(r-l,b-t))
        return l+x,t+y
    except (ValueError,TypeError,KeyError):return None

def physical_to_logical(pos,monitor,geometry):
    """Map a physical monitor rect to its Qt logical rect, including origins."""
    x,y=pos;l,t,r,b=monitor;gx,gy,gw,gh=geometry
    if r<=l or b<=t or gw<=0 or gh<=0:raise ValueError('monitor geometry')
    return round(gx+(x-l)*gw/(r-l)),round(gy+(y-t)*gh/(b-t))
