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
    if value.strip().casefold() in ('visible name','visible target','target name','<target>','<label>'):return None
    return value.strip()

def response_object(raw):
    if not isinstance(raw,str) or len(raw)>4096:raise ValueError('invalid response')
    s=raw.strip()
    m=re.fullmatch(r'\x60{3}(?:json|text|plaintext)?\s*\n(.*?)\n\x60{3}',s,re.S|re.I)
    return json.loads(m[1].strip() if m else s)

def named_target(raw):
    try:
        d=response_object(raw)
        return label_name(d.get('target')) if isinstance(d,dict) else None
    except (ValueError,TypeError):return None

def match_name(s):
    # Preserve operator-only labels: +, -, =, ×, ÷ are distinct targets.
    # Text labels keep the existing punctuation-insensitive comparison.
    import unicodedata
    s=unicodedata.normalize('NFKC',str(s)).casefold().strip()
    words=' '.join(re.findall(r'\w+',s))
    return words or s

def unique_center(rows,label):
    if not label:return None
    norm=match_name
    points={tuple(r['point']) for r in rows if norm(r['name'])==norm(label)}
    return next(iter(points)) if len(points)==1 else None

def corroborated_center(rows,label,point,size):
    """Only a unique visible actionable control near the proposed position.
    This saves a second model call, not target validation or user approval.
    """
    if not label:return None
    norm=match_name
    matched=[r for r in rows if norm(r['name'])==norm(label)]
    if len(matched)!=1:return None
    row=matched[0]
    if row.get('type')=='ControlType.Edit':
        from uia_read import SEARCH_NAMES,normalize_label,explorer_search_name
        if normalize_label(row['name']) not in SEARCH_NAMES and not explorer_search_name(row['name']):return None
    elif row.get('type') not in ('ControlType.Button','ControlType.MenuItem','ControlType.TabItem','ControlType.Hyperlink','ControlType.CheckBox','ControlType.RadioButton','ControlType.ListItem','ControlType.TreeItem'):return None
    center=tuple(row['point'])
    if not all(0<=v<n for v,n in zip(center,size)):return None
    tolerance=min(24,max(8,round(min(size)*.02)))
    if max(abs(a-b) for a,b in zip(point,center))>tolerance:return None
    return center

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
