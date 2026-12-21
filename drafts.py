"""User-reviewed local draft notebook. No automatic external posting."""
import json
import os
import tempfile
from context_memory import SENSITIVE

def draft_text(raw):
    try:
        data=json.loads(raw)
        if not isinstance(data,dict) or set(data)!={'action','text'} or data['action']!='draft':return None
        text=data['text']
        if not valid(text):return None
        return text.strip()
    except (TypeError,ValueError,KeyError):return None

def valid(text):
    return isinstance(text,str) and 1<=len(text.strip())<=3000 and all(c.isprintable() or c in '\n\t' for c in text)

def read(path):
    if not path or not path.exists():return []
    with path.open('rb') as f:raw=f.read(250001)
    if len(raw)>250000:raise ValueError('notebook too large')
    rows=json.loads(raw.decode('utf8'))
    if not isinstance(rows,list) or len(rows)>20 or not all(valid(t) for t in rows):raise ValueError('invalid notebook')
    return rows

def save(path,text):
    if not valid(text) or SENSITIVE.search(text):raise ValueError('invalid or sensitive draft')
    rows=read(path)
    if text in rows:return rows
    if len(rows)>=20:raise ValueError('notebook full')
    rows.append(text)
    if path:
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                temp=f.name
                f.write(json.dumps(rows,ensure_ascii=False).encode('utf8'))
            os.replace(temp,path)
        finally:
            if temp and os.path.exists(temp):os.unlink(temp)
    return rows

def classic_editor(bound):
    from native_client import executable_path
    from pathlib import PureWindowsPath
    path=PureWindowsPath(executable_path(bound))
    root=PureWindowsPath(os.environ.get('SystemRoot',r'C:\Windows'))
    return path in (root/'notepad.exe',root/'System32'/'notepad.exe')

def editor_step(op,child,text,bound,cancelled):
    if op not in ('click','double','up','down','type','edit_key') or not classic_editor(bound):return False
    _,_,style=bound.edit_details(child)
    if not style&4:return False
    if cancelled.is_set():return False
    if op=='type':
        return valid(text) and len(text)<=400 and not SENSITIVE.search(text) and bound.focused_edit()[0]==child
    if op=='edit_key':
        return text in ('left','right','up','down','home','end') and bound.focused_edit()[0]==child
    return bound.child()==child

def shell_button_role(target,point,desktop,cancelled,expected=''):
    """Verify native taskbar identity and a real UIA InvokePattern button."""
    if point is None or cancelled.is_set():return None
    try:
        from pathlib import PureWindowsPath
        from background import Bound
        from native_client import executable_path
        from uia_read import shell_button
        import win32process
        g=desktop.win
        hwnd,pid=target
        taskbar=g.FindWindow('Shell_TrayWnd',None)
        if not taskbar or g.GetAncestor(hwnd,2)!=taskbar or desktop.target(point)!=target:return None
        tid,actual_pid=win32process.GetWindowThreadProcessId(taskbar)
        if actual_pid!=pid:return None
        root=PureWindowsPath(os.environ.get('SystemRoot',r'C:\Windows'))
        if PureWindowsPath(executable_path(Bound((taskbar,pid,tid))))!=root/'explorer.exe':return None
        if cancelled.is_set() or desktop.target(point)!=target:return None
        return shell_button(taskbar,pid,point,cancelled,expected)
    except Exception:return None

def search_button(target,point,label,desktop,cancelled):
    # Do not require an exact model-generated caption or center pixel.
    return shell_button_role(target,point,desktop,cancelled) in ('start','search')

def start_search_field(target,point,label,desktop,cancelled):
    """Only the named, visible search box of the real Windows shell."""
    from uia_read import SEARCH_NAMES,normalize_label,inspect_window
    from control import system_search_host
    from native_client import executable_path
    from background import Bound
    import win32process
    if point is None or normalize_label(label) not in SEARCH_NAMES:return False
    g=desktop.win
    child,pid=target
    root=g.GetAncestor(child,2)
    if root!=g.GetForegroundWindow() or desktop.target(point)!=target:return False
    tid,actual_pid=win32process.GetWindowThreadProcessId(root)
    if actual_pid!=pid:return False
    b=Bound((root,pid,tid))
    if not system_search_host(executable_path(b),os.environ.get('SystemRoot',r'C:\Windows')):return False
    rows=inspect_window(root,pid,(0,0),desktop.size,cancelled,timeout=1.5)
    matches=[r for r in rows if r.get('type')=='ControlType.Edit' and normalize_label(r['name'])==normalize_label(label)]
    return (not cancelled.is_set() and len(matches)==1 and
        max(abs(a-b) for a,b in zip(matches[0]['point'],point))<=8 and desktop.target(point)==target and g.GetForegroundWindow()==root)

def ordinary_open_names(goal):
    """Positive, narrow evidence for an explicit ordinary application goal.
    The aliases validate a result; they never determine cursor coordinates."""
    from control import parse,action_request,spoken_question
    from voice_review import read_only_request
    if not isinstance(goal,str) or read_only_request(goal) or spoken_question(goal) or not action_request(goal):return set()
    actions=parse(goal)
    if len(actions)!=1 or actions[0][0]!='open':return set()
    return {
        'калькулятор':{'calculator','калькулятор'},
        'блокнот':{'notepad','блокнот'},
        'провідник':{'file explorer','провідник','проводник'},
        'проводник':{'file explorer','провідник','проводник'},
        'paint':{'paint'},
        'google':{'google','google chrome','chrome','браузер google chrome'},
        'spotify':{'spotify'},
    }.get(actions[0][1],set())

def ordinary_search_result(target,point,label,desktop,cancelled,goal):
    """Only an explicit requested ordinary app, with an app-typed search
    result corroborated by the actual Windows Search host and fresh UIA."""
    from uia_read import normalize_label,inspect_window
    from control import system_search_host
    from native_client import executable_path
    from background import Bound
    import win32process
    names=ordinary_open_names(goal)
    if not names or point is None or cancelled.is_set():return False
    # Require the provider's app suffix, not an arbitrary matching filename,
    # web result, command or settings item. Unsupported layouts stay manual.
    suffixes=('app','application','програма','додаток','приложение')
    app_labels={n+' '+suffix for n in names for suffix in suffixes}
    name=normalize_label(label)
    if name not in names|app_labels:return False
    g=desktop.win
    child,pid=target
    root=g.GetAncestor(child,2)
    if root!=g.GetForegroundWindow() or desktop.target(point)!=target:return False
    tid,actual_pid=win32process.GetWindowThreadProcessId(root)
    if actual_pid!=pid:return False
    if not system_search_host(executable_path(Bound((root,pid,tid))),os.environ.get('SystemRoot',r'C:\Windows')):return False
    rows=inspect_window(root,pid,(0,0),desktop.size,cancelled,timeout=1.5)
    matches=[r for r in rows if r.get('type') in ('ControlType.Button','ControlType.ListItem') and normalize_label(r['name']) in app_labels]
    return (not cancelled.is_set() and len(matches)==1 and
        max(abs(a-b) for a,b in zip(matches[0]['point'],point))<=8 and
        desktop.target(point)==target and g.GetForegroundWindow()==root)

def automation_level(value):
    return value if type(value) is int and value in (0,1,2) else 1

def saved_automation_level(options):
    # New configurations have a single authoritative setting. Migrate the
    # old master switch only when no explicit slider value was ever saved.
    if 'automation_level' in options:return automation_level(options['automation_level'])
    return 2 if options.get('routine_auto',True) else 0

def ordinary_local_launch(goal,scope,level):
    """Small trusted system-app capability, not arbitrary launch or shell."""
    from control import parse,PROGRAMS,SITES
    if automation_level(level)==0 or scope not in (('desktop',),('virtual-desktop',)):
        return None
    from control import action_request,spoken_question
    from voice_review import read_only_request
    if not isinstance(goal,str) or read_only_request(goal) or spoken_question(goal) or not action_request(goal):return None
    actions=parse(goal)
    if len(actions)!=1 or actions[0][0]!='open':return None
    name=actions[0][1]
    if name in PROGRAMS and name in ('калькулятор','блокнот','провідник','проводник','paint'):return name
    # Fixed public destinations only, never a model-generated URL.
    return name if name in SITES and name in ('google','youtube','spotify') else None

def ordinary_file_search(goal,scope,level):
    """Search for an explicitly named file, without opening any result."""
    from control import parse,valid_file_query,action_request,spoken_question
    from voice_review import read_only_request
    if automation_level(level)==0 or scope not in (('desktop',),('virtual-desktop',)):return None
    if not isinstance(goal,str) or read_only_request(goal) or spoken_question(goal) or not action_request(goal):return None
    actions=parse(goal)
    if len(actions)!=1 or actions[0][0]!='file':return None
    value=actions[0][1]
    if not valid_file_query(value) or SENSITIVE.search(value):return None
    return value

def ambiguous_desktop_files(goal):
    """Ask for missing file identities, rather than opening random files."""
    import re
    from control import normalize_voice
    if not isinstance(goal,str):return False
    s=normalize_voice(goal).casefold().strip(' .!?')
    return bool(re.fullmatch(r'(?:відкрий|открой|open)\s+(?:(?:два|дві|две|три|кілька|несколько|two|three|\d{1,2})\s+)?(?:файл(?:а|и|ів|ов)?|фотограф(?:ії|ій|ии|ий)|фото|files?|photos?)(?:\s+(?:з|із|с|from)\s+(?:робочого столу|рабочего стола|(?:the )?desktop))?',s))

def file_reply_constraint(reply):
    """A field answer, not a new desktop command. Keep user scope and count."""
    import re
    from control import action_request,spoken_question
    from voice_review import read_only_request
    if not isinstance(reply,str) or len(reply)>160 or SENSITIVE.search(reply):return None
    if action_request(reply) or spoken_question(reply) or read_only_request(reply):return None
    s=' '.join(reply.casefold().strip().strip('!?').split())
    s=s.rstrip('.').strip()
    if s in ('любі','любий','любой','любые','будь-які','будь які','будь-який','будь який','все одно','any','any files','неважливо'):
        return 'Вибери сам потрібну кількість звичайних текстових файлів або зображень, відповідно до початкового завдання.'
    types={
        '.txt':'.txt','txt':'.txt','тхт':'.txt','текстові':'.txt','текстові файли':'.txt','текстовые':'.txt','text files':'.txt',
        '.png':'.png','png':'.png','.jpg':'.jpg','jpg':'.jpg','.jpeg':'.jpeg','jpeg':'.jpeg',
        '.webp':'.webp','webp':'.webp','.pdf':'.pdf','pdf':'.pdf',
        'фото':'зображення','фотографії':'зображення','картинки':'зображення','зображення':'зображення','images':'зображення'}
    if s in types:return 'Тип файлів: '+types[s]+'.'
    # A filename may be given with or without a known ordinary extension.
    # Reject paths, shell syntax, unsupported extensions, or bare affirmation.
    if s in ('так','да','ок','okay','yes','ні','нет','no','добре','далі','потім'):return None
    if re.fullmatch(r"[\w'-]{1,60}(?:\.(?:txt|png|jpg|jpeg|webp|pdf))?",s) and not s.isdigit():
        return 'Назва для пошуку: '+reply.strip()+'. Якщо назви інших файлів не задані, уточни їх.'
    return None

def clarified_file_goal(original,reply):
    if not ambiguous_desktop_files(original):return None
    constraint=file_reply_constraint(reply)
    if constraint is None:return None
    return original.strip()+'\nУточнення користувача: '+constraint+' Не відкривай виконувані файли, ярлики або скрипти. Не змінюй і не видаляй файли.'

def navigation_goal_text(goal,role,text):
    """Exact destination or literal query from the current explicit goal.
    Never infer permission to submit a page form or an arbitrary URL."""
    from control import parse,SITES,valid_file_query,valid_address_text,action_request,spoken_question
    from voice_review import read_only_request
    if not isinstance(goal,str) or not isinstance(text,str) or read_only_request(goal) or spoken_question(goal) or not action_request(goal):return False
    if SENSITIVE.search(text):return False
    actions=parse(goal)
    if len(actions)!=1:return False
    action,value=actions[0]
    if role=='browser' and action=='open' and value in SITES:
        return valid_address_text(text) and text.strip().casefold().rstrip('/')==SITES[value].casefold().rstrip('/')
    if role=='explorer_search' and action=='file':
        return bool(value and valid_file_query(text) and text.strip().casefold()==value.strip().casefold())
    return False

def routine_step(op,kind,target,text,bound,desktop,cancelled,*,point=None,label='',goal='',navigation_target=None,level=1):
    """Positive allowlist of input capabilities, not task scripts.
    Only verified ordinary editor/search operations and explicit ordinary
    application results qualify. Other launches, external submissions,
    unverified controls, deletion and system changes remain reviewed."""
    level=automation_level(level)
    if level==0 or kind!='task' or cancelled.is_set():return False
    try:
        from background import Bound,ScreenCursor
        from uia_read import normalize_label
        if bound is None or isinstance(bound,ScreenCursor):
            virtual=isinstance(bound,ScreenCursor)
            focus=bound.focused_edit if virtual else desktop.focused_edit
            if virtual and point is not None and op=='click' and bound.child()!=target:return False
            if op=='type' and isinstance(target,tuple) and target[0]=='search':
                from control import valid_search_text
                return valid_search_text(text) and focus()[0]==target and (not virtual or normalize_label(text) in ordinary_open_names(goal))
            if level==2 and op in ('type','enter') and isinstance(target,tuple) and len(target)==5 and target[0] in ('browser','explorer_search'):
                if point is None or focus()!=(target,point):return False
                if op=='type':return navigation_goal_text(goal,target[0],text)
                if target!=navigation_target:return False
                if virtual:
                    stored=bound.nav_value
                    return bool(stored and stored[0]==target and navigation_goal_text(goal,target[0],stored[1]))
                # Primary cursor has no value readback grant; require review.
                return False
            if point is None:return False
            if op=='click' and (search_button(target,point,label,desktop,cancelled) or start_search_field(target,point,label,desktop,cancelled) or ordinary_search_result(target,point,label,desktop,cancelled,goal)):return True
            if virtual:
                if op in ('type','edit_key'):
                    if len(target)!=4 or type(target[0]) is not int or focus()[0]!=target or bound.editor is None:return False
                    return editor_step(op,target[3],text,bound.editor,cancelled)
                if op not in ('click','double','up','down'):return False
                b=bound.editor_at(point,target)
                return editor_step(op,target[0],text,b,cancelled)
            import win32process
            g=desktop.win
            if op=='type':
                if len(target)!=4 or type(target[0]) is not int or desktop.focused_edit()[0]!=target:return False
                h,pid,tid,child=target
                b=Bound((h,pid,tid))
            elif op in ('click','double','up','down'):
                if desktop.target(point)!=target:return False
                child,pid=target
                h=g.GetAncestor(child,2)
                tid,actual_pid=win32process.GetWindowThreadProcessId(h)
                if actual_pid!=pid:return False
                b=Bound((h,pid,tid))
                b.shift(g.ScreenToClient(h,point))
            else:return False
            return editor_step(op,child,text,b,cancelled)
        if not isinstance(bound,Bound):return False
        return editor_step(op,target,text,bound,cancelled)
    except Exception:return False
