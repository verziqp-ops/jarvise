"""Freefall instant intents plus Ukrainian and Russian desktop commands."""
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import quote_plus

from freefall import instant, commands
from natural_intent import normalize
from visual_task import path_points
from freefall.act.events import OSEvent
from freefall.act.mapping import Mapping

SITES = {'google':'https://www.google.com/', 'youtube':'https://www.youtube.com/',
         'spotify':'https://open.spotify.com/', 'telegram':'https://web.telegram.org/',
         'discord':'https://discord.com/app'}
PROGRAMS = {'блокнот':'notepad.exe','калькулятор':'calc.exe','провідник':'explorer.exe',
            'проводник':'explorer.exe','paint':'mspaint.exe'}
SHORTCUTS = {
    'копіюй|скопіюй|копировать|скопируй':('control','c'),
    'встав|вставь':('control','v'), 'виділи все|выдели всё|выдели все':('control','a'),
    'наступна вкладка|следующая вкладка':('control','tab'),
    'нова вкладка|новая вкладка':('control','t'),
    'згорни всі вікна|сверни все окна|покажи робочий стіл|покажи рабочий стол':('cmd','m'),
    'згорни вікно|сверни окно':('cmd','down'), 'розгорни вікно|разверни окно':('cmd','up'),
    'перемкни вікно|переключи окно':('option','tab'),
    'пауза|продовж музику|продолжи музыку':('playpause',),
    'вимкни звук|выключи звук|увімкни звук|включи звук':('mute',),
}
ALIASES = {'гугл':'google','ютуб':'youtube','ютюб':'youtube','спотіфай':'spotify',
           'спотифай':'spotify','телеграм':'telegram','діскорд':'discord','дискорд':'discord'}

def normalize_voice(text):
    return normalize(text)

def spoken_question(text):
    s=normalize_voice(text).strip().lower()
    return bool(re.match(r'^(?:що|чому|як|де|скільки|який|яка|яке|поясни|розкажи|скажи|что|почему|как|где|сколько|объясни|расскажи|what|why|how)\b',s))

def action_request(text):
    s=normalize_voice(text).strip().lower()
    return bool(re.match(r'^(?:відкрий|запусти|знайди|пошукай|натисни|перемкни|перетягни|введи|набери|заповни|открой|найди|поищи|нажми|переключи|перетащи|заполни|open|find|search|click|drag|switch|type)\s+\S',s))

def parse(text):
    s = re.sub(r'\s+', ' ', normalize_voice(text)).strip(' .,!?').lower()
    s = re.sub(r'^(?:фріфол|фрифолл?|freefall|фріфолл|будь ласка|пожалуйста|можеш|можешь)[, ]+', '', s)
    if not s or re.match(r'^(?:не|ніколи|никогда|не треба|do not|don.t)\s',s):
        return []
    s = re.sub(r'(?:^|[ ,]+)(?:пж|будь ласка|пожалуйста)(?:[ ,]+|$)', ' ',s).strip()
    s = re.sub(r'(?<!\w)('+'|'.join(ALIASES)+r')(?!\w)',lambda m:ALIASES[m[1]],s)
    if re.match(r'^(?:завдання|задача|виконай завдання|выполни задачу|task)[: ,]+',s):
        return [('task',text)]
    if re.match(r'^(?:напиши|надрукуй|введи|напечатай|type) ',s):
        return [('type',text.strip().split(' ',1)[-1][:400])]
    if re.match(r'^(?:знайди|найди|пошукай|поищи) (?:файл|файли|файлы|папку)(?: |$)',s):
        return [('file',re.sub(r'^\S+ \S+\s*','',s))]
    if re.match(r'^(?:знайди на екрані|найди на экране) ',s):
        return [('point',text)]
    image_search=re.fullmatch(r'(?:(?:відкрий|открой|open) google (?:і|и|and) )?(?:знайди|найди|пошукай|поищи|find|search for) (?:фото|картинку|картинки|зображення|изображение|images? of|photos? of) (.+)',s)
    if image_search:
        return [('images',image_search[1])]
    if re.fullmatch(r'(?:погугли|знайди в google|найди в google|search google for) .+',s):
        return [('web',re.sub(r'^(?:погугли|знайди в google|найди в google|search google for) ','',s))]
    search = re.fullmatch(r'(?:(?:відкрий|открой|open|запусти) (google|youtube)[, ]+(?:(?:і|и|and) )?(?:(?:потім|потом|then) )?)?(?:найди|знайди|погугли|пошукай|поищи|search for|find) (?:(?:на|в|у|on) (youtube|google|гуглі|гугле|ютубі|ютубе) )?(.+)',s)
    if search:
        return [('video' if (search[2] or search[1] or '').startswith(('ют','youtube')) else 'web',search[3])]
    if re.match(r'^(?:покажи де|покажи где|де на екрані|где на экране|знайди на екрані|найди на экране|наведи на|покажи на екрані|point to) ',s):
        return [('point',text)]
    if re.fullmatch(r'(?:натисни|нажми|клікни|кликни|click)(?: тут| здесь| here)?',s):
        return [('click',1)]
    if re.match(r'^(натисни|нажми|клікни|кликни|click) ',s):
        return [('locate',text)]
    if re.search(r'екран|экран|screen|(?:поясни|объясни|розбери|разбери) (?:цю |эту )?(?:помилку|ошибку)|що тут написано|что тут написано',s):
        return [('screen',text)]
    parts = re.split(r'[, ]+(?:(?:і|та|и|and) )?(?:потім|потом|затем|then) |[, ]+(?:і|та|и|and) ',s)
    if len(parts)>8:
        return []
    result=[]
    for part in parts:
        a = simple(part.strip(' .,'))
        if not a:
            return []
        result.append(a)
    return result

def volume_request(text):
    """Recognize a complete relative volume request, not a tutorial or
    compound instruction. No model output is used as a system key."""
    if not isinstance(text,str) or '?' in text:return None
    s=' '.join(normalize_voice(text).casefold().strip(' .,!?').split())
    if not s:return None
    a=simple(s)
    if a and a[0]=='volume' and type(a[1]) is int and 0<abs(a[1])<=100:return a[1]
    return None

def simple(s):
    name=re.sub(r'^(?:відкрий|открой|запусти|open|launch|увімкни|включи) ','',s)
    if name!=s and (name in SITES or name in PROGRAMS):
        return 'open',name
    for names,keys in SHORTCUTS.items():
        if s in names.split('|'):
            return 'keys',keys
    v=re.fullmatch(r'(зменши?|збільши?|убавь|увеличь|прибавь|уменьши|тихіше|гучніше|тише|громче|зроби тихіше|сделай тише)(?: звук| гучність| громкость)?(?: на (\d{1,3}|десять|пʼять|пять)(?: ?%| відсотків| процентов)?)?',s)
    if v:
        n=int(v[2]) if v[2] and v[2].isdigit() else (10 if v[2]=='десять' else 5 if v[2] else 2)
        if 0<n<=100:
            return 'volume', n if v[1].startswith(('збіл','увел','приб','гуч','гром')) else -n
    direction=re.fullmatch(r'(?:перемісти|посунь|перемести|сдвинь|рухай)(?: курсор| мишку| мышь)? (вліво|влево|вправо|праворуч|ліворуч|вгору|вверх|вниз)(?: на (\d{1,4}))?',s)
    if direction:
        d=direction[1]
        n=int(direction[2] or 80)
        return 'move', (-n,0) if d in ('вліво','влево','ліворуч') else (n,0) if d in ('вправо','праворуч') else (0,n if d=='вниз' else -n)
    s=re.sub(r'^(?:гортай|листай|прокрути|скроль|скрол|пролистай|прокручуй)(?: сторінку| страницу)? (вниз|вгору|вверх)$',lambda m:'scroll down' if m[1]=='вниз' else 'scroll up',s)
    s={'збільш масштаб':'zoom in','увеличь масштаб':'zoom in','зменши масштаб':'zoom out','уменьши масштаб':'zoom out','подвійний клік':'double click','двойной клик':'double click'}.get(s,s)
    a=instant.match(s,platform='windows')
    if a and a.kind=='scroll' and a.dy:
        return 'scroll', -3 if a.dy>0 else 3
    if a and a.kind=='click' and a.button=='left':
        return 'click',a.count
    if a and a.kind=='press' and s in ('zoom in','zoom out'):
        return 'keys',a.keys

def location(reply,w,h):
    point=json.loads(reply).get('point')
    if not isinstance(point,list) or len(point)!=2 or not all(type(i) in (float,int) and 0<=i<=1000 for i in point):
        raise ValueError('point')
    return tuple(map(int,Mapping(1001,1001,0,0,w,h).to_global(*point)))

def task_step(reply,w,h):
    data=json.loads(reply)
    op=data['action']
    if op=='done':
        return op,str(data['text'])[:400]
    if op not in ('click','down','up'):
        raise ValueError('unsupported step')
    location(reply,w,h)
    x,y=map(round,data['point'])
    raw=f'click {x} {y}' if op=='click' else f'scroll {x} {y} 0 {360 if op=="down" else -360}'
    parsed=commands.parse_line(raw,width=1001,height=1001)
    if not isinstance(parsed,commands.Command):
        raise ValueError('invalid step')
    cmd=commands.grid_to_frame(parsed,w,h)
    return op,(cmd.args['x'],cmd.args['y'])

def launch(kind,value):
    if kind=='file':
        if not value:
            raise ValueError('name')
        os.startfile('search-ms:query='+quote_plus(value,safe='').replace('+','%20')+'&crumb=location:'+quote_plus(str(Path.home())).replace('+','%20'))
    elif kind in ('web','video','images'):
        prefix={'web':'https://www.google.com/search?q=','images':'https://www.google.com/search?tbm=isch&q=','video':'https://www.youtube.com/results?search_query='}[kind]
        os.startfile(prefix+quote_plus(value))
    elif value in SITES:
        os.startfile(SITES[value])
    else:
        root=Path(os.environ['SystemRoot'])
        os.startfile(str((root if PROGRAMS[value]=='explorer.exe' else root/'System32')/PROGRAMS[value]))

def valid_search_text(text):
    # App/document names and ordinary search terms, not executable syntax.
    if not isinstance(text,str) or not 1<=len(text.strip())<=120 or not text.isprintable():return False
    if not all(c.isalnum() or c in ' ._()-' for c in text):return False
    s=text.strip().casefold()
    if s.startswith(('-', '.', 'cmd ', 'powershell ', 'pwsh ', 'wscript ', 'cscript ', 'mshta ', 'rundll32 ')):return False
    return not s.endswith(('.bat','.cmd','.ps1','.vbs','.js','.scr','.msi'))

def system_search_host(path,root):
    """Accept only expected Windows SystemApps search hosts."""
    from pathlib import PureWindowsPath
    p=PureWindowsPath(path)
    base=PureWindowsPath(root)/'SystemApps'
    try:rel=p.relative_to(base)
    except ValueError:return False
    return len(rel.parts)==2 and rel.name.casefold() in ('searchhost.exe','searchapp.exe','searchui.exe','startmenuexperiencehost.exe') and rel.parts[0].casefold().startswith(('microsoftwindows.client.cbs_','microsoft.windows.search_','microsoft.windows.cortana_','microsoft.windows.startmenuexperiencehost_'))

def explorer_host(path,root):
    from pathlib import PureWindowsPath
    return PureWindowsPath(path)==PureWindowsPath(root)/'explorer.exe'

def valid_file_query(text):
    if not valid_search_text(text):return False
    s=text.strip().casefold()
    return not s.endswith(('.exe','.com','.lnk','.url','.dll','.cpl','.reg','.hta','.jar','.msp'))

def valid_address_text(text):
    if not isinstance(text,str) or not text.isprintable() or not 1<=len(text)<=400:return False
    s=text.strip().casefold()
    # Browser navigation only; exclude non-web schemes and explicit local paths.
    if re.match(r'^[a-z][a-z0-9+.-]*:',s) and not s.startswith(('https://','http://')):return False
    return not s.startswith(('\\\\','/','powershell','cmd.exe'))

class Desktop:
    def __init__(self):
        import win32gui, win32process
        from freefall.act.windows import WindowsBackend, VK_NAMES
        VK_NAMES['playpause']=0xb3
        VK_NAMES['volumeup']=0xaf
        VK_NAMES['volumedown']=0xae
        VK_NAMES['mute']=0xad
        self.os=WindowsBackend()
        self.win=win32gui
        self.pid=lambda hwnd:win32process.GetWindowThreadProcessId(hwnd)[1]
        self.size=tuple(self.os._user32.GetSystemMetrics(i) for i in (0,1))

    def keys(self,keys):
        held=[]
        try:
            for key in keys:
                self.os.post(OSEvent('key_down',key=key))
                held.append(key)
        finally:
            for key in reversed(held):
                self.os.post(OSEvent('key_up',key=key))

    def target(self,pos):
        hwnd=self.win.WindowFromPoint(pos)
        if not hwnd or self.pid(hwnd)==os.getpid():
            raise ValueError('target')
        return hwnd,self.pid(hwnd)

    def move(self,pos):
        pos=tuple(max(0,min(n-1,v)) for n,v in zip(self.size,pos))
        self.os.post(OSEvent('mouse_move',*pos))
        return pos

    def pointer(self):
        return self.win.GetCursorPos()

    def focused_edit(self):
        import win32process
        from background import Bound
        h=self.win.GetForegroundWindow()
        tid,pid=win32process.GetWindowThreadProcessId(h)
        if pid==os.getpid():raise ValueError('focus is Jarvis')
        b=Bound((h,pid,tid))
        # Chromium's address bar is not a Win32 Edit. Read-only UIA focus
        # supplies its stable identity without reading the typed value.
        from native_client import executable_path
        path=executable_path(b)
        if system_search_host(path,os.environ.get('SystemRoot',r'C:\Windows')):
            from uia_read import focused_address,SEARCH_NAMES
            info=focused_address(h,pid,self.size,SEARCH_NAMES)
            if info and self.win.GetForegroundWindow()==h and self.pid(h)==pid:
                ident,pos=info
                child,cpid=self.target(pos)
                if cpid==pid and self.win.GetAncestor(child,2)==h:
                    return ('search',h,pid,tid,ident),pos
            raise ValueError('focus the Windows Search field')
        if explorer_host(path,os.environ.get('SystemRoot',r'C:\Windows')):
            from uia_read import focused_address,EXPLORER_SEARCH_NAMES
            info=focused_address(h,pid,self.size,EXPLORER_SEARCH_NAMES)
            if info and self.win.GetForegroundWindow()==h and self.pid(h)==pid:
                ident,pos=info
                child,cpid=self.target(pos)
                if cpid==pid and self.win.GetAncestor(child,2)==h:
                    return ('explorer_search',h,pid,tid,ident),pos
            raise ValueError('focus the File Explorer search field')
        if path.name.lower() in ('chrome.exe','msedge.exe','firefox.exe','brave.exe','opera.exe','vivaldi.exe'):
            from uia_read import focused_address
            info=focused_address(h,pid,self.size)
            if info and self.win.GetForegroundWindow()==h and self.pid(h)==pid:
                ident,pos=info
                child,cpid=self.target(pos)
                if cpid==pid and self.win.GetAncestor(child,2)==h:
                    return ('browser',h,pid,tid,ident),pos
            raise ValueError('focus the browser address bar')
        focus,pos=b.focused_edit()
        return (h,pid,tid,focus),b.g.ClientToScreen(h,pos)

    def typing(self,text,cancelled,expected):
        from background import Bound
        from context_memory import clean
        if not clean(text,400):raise ValueError('sensitive text')
        if cancelled.is_set() or self.focused_edit()[0]!=expected:raise ValueError('focus changed')
        if expected[0] in ('browser','search','explorer_search'):
            valid=valid_address_text(text) if expected[0]=='browser' else (valid_file_query(text) if expected[0]=='explorer_search' else valid_search_text(text))
            if not valid:raise ValueError('unsupported focused text')
            import win32api
            if cancelled.is_set() or win32api.GetAsyncKeyState(27)&0x8000:raise InterruptedError('Esc')
            self.os.post(OSEvent('unicode',text=text))
            return
        h,pid,tid,focus=expected
        return Bound((h,pid,tid)).typing(text,cancelled,expected=focus)

    def submit_address(self,expected,cancelled):
        if cancelled.is_set() or expected[0] not in ('browser','explorer_search') or self.focused_edit()[0]!=expected:raise ValueError('navigation/search focus changed')
        import win32api
        if cancelled.is_set() or win32api.GetAsyncKeyState(27)&0x8000:raise InterruptedError('Esc')
        self.keys(('return',))

    def drag_target(self,start,end):
        # No cross-window drop or hidden target. The whole path must stay in
        # the same top-level window and process, with both endpoints stable.
        h,pid=self.target(start)
        q,qpid=self.target(end)
        root=self.win.GetAncestor(h,2)
        if not root or qpid!=pid or self.win.GetAncestor(q,2)!=root:raise ValueError('drag crosses window')
        for p in path_points(start,end):
            child,cpid=self.target(p)
            if cpid!=pid or self.win.GetAncestor(child,2)!=root:raise ValueError('drag path crosses window')
        return h,q,root,pid

    def move_visible(self,pos):
        import win32api
        for p in path_points(self.pointer(),pos,6):
            if win32api.GetAsyncKeyState(27)&0x8000:raise InterruptedError('Esc')
            self.move(p)
            time.sleep(.015)

    def drag(self,start,end,expected,cancelled):
        import win32api
        if self.drag_target(start,end)!=expected or cancelled.is_set():raise ValueError('drag target changed')
        if win32api.GetAsyncKeyState(1)&0x8000:raise ValueError('mouse already held')
        self.move_visible(start)
        if self.drag_target(start,end)!=expected or cancelled.is_set() or win32api.GetAsyncKeyState(27)&0x8000:raise ValueError('drag target changed')
        self.os.post(OSEvent('mouse_down',*start))
        try:
            previous=start
            for p in path_points(start,end):
                if cancelled.is_set() or win32api.GetAsyncKeyState(27)&0x8000:raise InterruptedError('Esc')
                if max(abs(x-y) for x,y in zip(self.pointer(),previous))>5:raise InterruptedError('manual mouse movement')
                child,pid=self.target(p)
                if pid!=expected[3] or self.win.GetAncestor(child,2)!=expected[2]:raise ValueError('drag path changed')
                self.os.post(OSEvent('mouse_drag',*p))
                previous=p
                time.sleep(.018)
        finally:self.os.post(OSEvent('mouse_up'))

    def mouse(self,kind,n,pos,target):
        if self.target(pos)!=target:
            raise ValueError('changed')
        import win32api
        self.move_visible(pos)
        if win32api.GetAsyncKeyState(27)&0x8000:raise InterruptedError('Esc')
        if self.target(pos)!=target:raise ValueError('changed after move')
        if kind=='scroll':
            self.os.post(OSEvent('scroll',*pos,dy=n))
        else:
            for _ in range(n):
                if win32api.GetAsyncKeyState(27)&0x8000:raise InterruptedError('Esc')
                if self.target(pos)!=target:raise ValueError('changed before click')
                self.os.post(OSEvent('mouse_down',*pos))
                self.os.post(OSEvent('mouse_up',*pos))
                time.sleep(.05)
