"""Private, window-bound input. No SendInput or foreground fallback in this module."""
import ctypes as ct
import io
import os
import time
from ctypes import wintypes as wt
from PIL import ImageGrab
from window_input import text_ok, EDIT_KEYS

class GuiInfo(ct.Structure):
    _fields_=[('size',wt.DWORD),('flags',wt.DWORD),('active',wt.HWND),('focus',wt.HWND),
              ('capture',wt.HWND),('menu',wt.HWND),('move',wt.HWND),('caret',wt.HWND),('rect',wt.RECT)]

def windows():
    import win32gui as g, win32process as p
    found=[]
    def add(hwnd,_):
        if g.IsWindowVisible(hwnd) and g.GetWindowText(hwnd).strip():
            tid,pid=p.GetWindowThreadProcessId(hwnd)
            if pid!=os.getpid():
                suffix=' [minimized]' if g.IsIconic(hwnd) else ''
                found.append((g.GetWindowText(hwnd)[:65]+suffix,(hwnd,pid,tid)))
        return True
    g.EnumWindows(add,None)
    return found

def jpeg(im):
    im.thumbnail((1120,768))
    buf=io.BytesIO()
    im.convert('RGB').save(buf,format='JPEG',quality=90)
    return buf.getvalue()

class Bound:
    def __init__(self, identity):
        import win32gui,win32process
        self.g=win32gui
        self.process=win32process
        self.hwnd,self.pid,self.tid=identity
        self.u=ct.WinDLL('user32',use_last_error=True)
        self.u.ChildWindowFromPointEx.argtypes=[wt.HWND,wt.POINT,wt.UINT]
        self.u.ChildWindowFromPointEx.restype=wt.HWND
        self.check()
        self.pos=tuple(i//2 for i in self.size())
        self.edit_anchor=None

    def check(self,h=None):
        g=self.g
        if not g.IsWindow(self.hwnd):
            raise ValueError('window closed')
        tid,pid=self.process.GetWindowThreadProcessId(self.hwnd)
        if tid!=self.tid or pid!=self.pid:
            raise ValueError('target changed')
        if not g.IsWindowVisible(self.hwnd) or g.IsIconic(self.hwnd):
            raise ValueError('window hidden or minimized')
        if h and h!=self.hwnd and (not g.IsChild(self.hwnd,h) or self.process.GetWindowThreadProcessId(h)[1]!=self.pid):
            raise ValueError('wrong target')

    def size(self):
        self.check()
        return self.g.GetClientRect(self.hwnd)[2:]

    def global_pos(self):
        self.check()
        return self.g.ClientToScreen(self.hwnd,self.pos)

    def shift(self,pos):
        self.pos=tuple(max(0,min(i,n-1)) for i,n in zip(pos,self.size()))
        return self.global_pos()

    def image(self):
        self.check()
        # PrintWindow obtains this window's pixels even when another app covers it.
        im=ImageGrab.grab(window=self.hwnd)
        x,y=self.g.GetWindowRect(self.hwnd)[:2]
        a,b=self.g.ClientToScreen(self.hwnd,(0,0))
        w,h=self.size()
        im=im.crop((a-x,b-y,a-x+w,b-y+h))
        if im.convert('L').getextrema()==(0,0):
            raise ValueError('no image')
        return im

    def child_at(self,local):
        g=self.g
        w,h=self.size()
        if len(local)!=2 or not (0<=local[0]<w and 0<=local[1]<h):raise ValueError('outside client')
        pos=g.ClientToScreen(self.hwnd,tuple(local))
        h=self.hwnd
        for _ in range(16):
            pt=g.ScreenToClient(h,pos)
            sub=self.u.ChildWindowFromPointEx(h,wt.POINT(*pt),7)
            if not sub or h==sub:
                break
            self.check(sub)
            h=sub
        return h

    def child(self):return self.child_at(self.pos)

    def mouse(self,kind,n,expected=None):
        h=self.child()
        if self.u.GetAsyncKeyState(27)&0x8000:raise InterruptedError('Esc')
        if expected and h!=expected:
            raise ValueError('changed')
        if not self.g.IsWindowEnabled(h):raise ValueError('disabled target')
        x,y=self.global_pos()
        if kind!='scroll':
            x,y=self.g.ScreenToClient(h,(x,y))
        pos=ct.c_long((x&65535)|((y&65535)<<16)).value
        if kind=='scroll':
            self.g.PostMessage(h,0x20a,ct.c_long((120*n)<<16).value,pos)
        elif kind=='click' and (self.g.GetClassName(h).lower()=='edit' or self.g.GetClassName(h).lower().startswith('richedit')):
            if not self.select_edit(h,pos,n):raise ValueError('edit is not available for virtual input')
            # Standard Edit handles WM_LBUTTONDOWN by changing foreground
            # focus. The approved field can be selected without that message.
            return
        elif kind in ('click','right'):
            if kind=='right' and n!=1:raise ValueError('right click count')
            self.edit_anchor=None
            for i in range(n):
                self.check(h)
                if self.child()!=h or self.u.GetAsyncKeyState(27)&0x8000:raise InterruptedError('click stopped')
                self.g.PostMessage(h,0x204 if kind=='right' else (0x203 if i else 0x201),2 if kind=='right' else 1,pos)
                self.g.PostMessage(h,0x205 if kind=='right' else 0x202,0,pos)
        else:raise ValueError('unsupported mouse action')

    def edit_message(self,focus,msg,wparam=0,lparam=0):
        self.edit_details(focus)
        # Only system-defined ordinary Edit messages; never arbitrary pointer
        # messages or global input. Bound synchronous wait.
        if msg not in (0x000D,0x00B0,0x000E,0x00D7,0x00B1,0x00C2,0x00D5):raise ValueError('unsupported edit message')
        send=self.u.SendMessageTimeoutW
        send.argtypes=[wt.HWND,wt.UINT,ct.c_size_t,ct.c_ssize_t,wt.UINT,wt.UINT,ct.POINTER(ct.c_size_t)]
        send.restype=ct.c_ssize_t
        result=ct.c_size_t()
        if not send(focus,msg,wparam,lparam,0x2,350,ct.byref(result)):
            raise ValueError('edit message timed out')
        return result.value

    def edit_index(self,focus,packed):
        length=self.edit_message(focus,0x000E)
        if length>65534:raise ValueError('document too large for coordinate selection')
        result=self.edit_message(focus,0x00D7,0,packed)&0xffffffff
        index=result&0xffff
        if result==0xffffffff or index>length:raise ValueError('invalid edit coordinate')
        return index

    def select_edit(self,focus,packed,n):
        try:
            self.edit_details(focus)
        except (OSError,ValueError):
            self.edit_anchor=None
            return False
        self.edit_anchor=None
        if n!=1:raise ValueError('double-click selection in background text is unsupported')
        if self.g.GetClassName(focus).lower()=='edit':
            # The system Edit returns a 16-bit character index. For very
            # large documents keep the existing selection instead of guessing.
            if self.edit_message(focus,0x000E)<=65534:
                index=self.edit_index(focus,packed)
                self.edit_message(focus,0x00B1,index,index)
        # RichEdit uses different coordinate semantics; keep its caret.
        self.edit_anchor=(focus,self.process.GetWindowThreadProcessId(focus))
        return True

    def drag_path(self,start,end):
        return [tuple(round(a+(b-a)*i/12) for a,b in zip(start,end)) for i in range(13)]

    def drag_target(self,start,end):
        if start==end:raise ValueError('identical drag points')
        child=self.child_at(start)
        if not self.g.IsWindowEnabled(child):raise ValueError('disabled target')
        if any(self.child_at(p)!=child for p in self.drag_path(start,end)):
            raise ValueError('drag must remain on one client control')
        return child,self.process.GetWindowThreadProcessId(child),self.size()

    def drag(self,start,end,expected,cancelled,visible_guard=None):
        if cancelled.is_set() or self.drag_target(start,end)!=expected:raise ValueError('drag target changed')
        if visible_guard and not all(visible_guard(p) for p in self.drag_path(start,end)):raise ValueError('drag obstructed')
        child,identity,size=expected
        self.edit_anchor=None
        def packet(p):
            x,y=self.g.ScreenToClient(child,self.g.ClientToScreen(self.hwnd,p))
            if not (-32768<=x<=32767 and -32768<=y<=32767):raise ValueError('point out of range')
            return ct.c_long((x&65535)|((y&65535)<<16)).value
        cls=self.g.GetClassName(child).lower()
        if cls=='edit' or cls.startswith('richedit'):
            # Text selection must not simulate mouse-down on an inactive
            # editor, since the control may focus itself in response.
            if cls!='edit':raise ValueError('RichEdit background drag not supported')
            a,b=self.edit_index(child,packet(start)),self.edit_index(child,packet(end))
            if cancelled.is_set() or self.u.GetAsyncKeyState(27)&0x8000 or self.drag_target(start,end)!=expected or (visible_guard and not all(visible_guard(p) for p in self.drag_path(start,end))):
                raise InterruptedError('edit selection changed or stopped')
            self.edit_message(child,0x00B1,min(a,b),max(a,b))
            self.edit_anchor=(child,identity)
            self.pos=end
            return
        self.pos=start
        last_packet=packet(start)
        self.g.PostMessage(child,0x201,1,last_packet)
        try:
            for p in self.drag_path(start,end)[1:]:
                if cancelled.is_set() or self.u.GetAsyncKeyState(27)&0x8000:raise InterruptedError('drag stopped')
                if self.size()!=size or self.child_at(p)!=child or self.process.GetWindowThreadProcessId(child)!=identity or (visible_guard and not visible_guard(p)):
                    raise ValueError('drag target changed')
                last_packet=packet(p)
                self.g.PostMessage(child,0x200,1,last_packet)
                self.pos=p
                time.sleep(.012)
        finally:
            if self.g.IsWindow(child) and self.process.GetWindowThreadProcessId(child)==identity:
                self.g.PostMessage(child,0x202,0,last_packet)

    def focused_edit(self):
        if self.edit_anchor is not None:
            focus,identity=self.edit_anchor
            if not self.g.IsWindow(focus) or self.process.GetWindowThreadProcessId(focus)!=identity:
                raise ValueError('edit target changed')
            return self.edit_details(focus)[:2]
        info=GuiInfo()
        info.size=ct.sizeof(info)
        if not self.u.GetGUIThreadInfo(self.tid,ct.byref(info)) or not info.focus:
            raise ValueError('select input')
        return self.edit_details(info.focus)[:2]

    def edit_details(self,focus):
        self.check(focus)
        cls=self.g.GetClassName(focus).lower()
        if not (cls=='edit' or cls.startswith('richedit')):
            raise ValueError('unsupported input')
        style=self.g.GetWindowLong(focus,-16)
        if style & (0x20|0x800) or not self.g.IsWindowEnabled(focus) or not self.g.IsWindowVisible(focus):
            raise ValueError('protected or read-only input')
        l,t,r,b=self.g.GetWindowRect(focus)
        pos=self.g.ScreenToClient(self.hwnd,((l+r)//2,(t+b)//2))
        w,h=self.size()
        if not (0<=pos[0]<w and 0<=pos[1]<h):raise ValueError('input outside target')
        if self.child_at(pos)!=focus:raise ValueError('edit obstructed in selected window')
        return focus,pos,style

    def typing(self,text,cancelled,expected=None):
        focus,_=self.focused_edit()
        if expected is not None and focus!=expected:raise ValueError('focus changed')
        from context_memory import SENSITIVE
        if not text_ok(text,True) or SENSITIVE.search(text):raise ValueError('unsupported or sensitive text')
        if '\n' in text and not self.edit_details(focus)[2]&0x4:raise ValueError('newline needs multiline editor')
        if self.edit_anchor is not None and self.g.GetClassName(focus).lower()=='edit':
            if cancelled.is_set() or self.focused_edit()[0]!=focus:raise InterruptedError('typing stopped')
            # EM_REPLACESEL is a system message (< WM_USER), with a UTF-16
            # string. It edits the selected control without focus/clipboard.
            value=text.replace('\n','\r\n')
            length=self.edit_message(focus,0x000E)
            if length>65534:raise ValueError('document too large for verified background input')
            before=ct.create_unicode_buffer(length+1)
            self.edit_message(focus,0x000D,length+1,ct.addressof(before))
            original=before.value.encode('utf-16-le')
            packed=self.edit_message(focus,0x00B0)&0xffffffff
            start,end=packed&0xffff,(packed>>16)&0xffff
            if not 0<=start<=end<=len(original)//2 or len(original)//2!=length:
                raise ValueError('selection unavailable')
            requested=original[:start*2]+value.encode('utf-16-le')+original[end*2:]
            limit=self.edit_message(focus,0x00D5)  # EM_GETLIMITTEXT
            if len(requested)//2>min(65534,limit):
                raise ValueError('would exceed editor text limit; no input sent')
            buffer=ct.create_unicode_buffer(value)
            if self.u.GetAsyncKeyState(27)&0x8000 or cancelled.is_set():raise InterruptedError('typing stopped')
            if self.focused_edit()[0]!=focus or self.edit_message(focus,0x00B0)&0xffffffff!=packed:
                raise ValueError('edit selection changed')
            self.edit_message(focus,0x00C2,1,ct.addressof(buffer))
            length=self.edit_message(focus,0x000E)
            if length>65534:raise ValueError('text verification unavailable')
            result=ct.create_unicode_buffer(length+1)
            self.edit_message(focus,0x000D,length+1,ct.addressof(result))
            if result.value.encode('utf-16-le')!=requested:
                raise ValueError('editor did not retain the requested text')
            return True
        for unit in memoryview(text.replace('\n','\r').encode('utf-16-le')).cast('H'):
            if cancelled.is_set() or self.u.GetAsyncKeyState(27)&0x8000:raise InterruptedError('typing stopped')
            current,_=self.focused_edit()
            if current!=focus:raise ValueError('focus changed')
            self.g.PostMessage(focus,0x102,unit,1)
            if expected is None:time.sleep(.007)

    def edit_key(self,key,cancelled,expected):
        if key not in EDIT_KEYS or cancelled.is_set() or self.focused_edit()[0]!=expected:
            raise ValueError('unsupported or changed edit key target')
        vk=EDIT_KEYS[key]
        if key=='delete':
            self.g.PostMessage(expected,0x102,vk,1)
            return
        identity=self.process.GetWindowThreadProcessId(expected)
        self.g.PostMessage(expected,0x100,vk,1)
        try:self.check(expected)
        finally:
            if self.g.IsWindow(expected) and self.process.GetWindowThreadProcessId(expected)==identity:
                self.g.PostMessage(expected,0x101,vk,ct.c_long(0xc0000001).value)


class ScreenCursor:
    """Virtual pointer on the primary display. No system mouse movement.
    Only the visible window at the approved point receives mouse messages.
    """
    def __init__(self,desktop):
        self.desktop=desktop
        self.g=desktop.win
        self.pos=tuple(n//2 for n in desktop.size)
        self.editor=None
        self.nav_root=None
        self.nav_value=None

    def size(self):return tuple(self.desktop.os._user32.GetSystemMetrics(i) for i in (0,1))
    def global_pos(self):return self.pos
    def shift(self,pos):
        self.pos=tuple(max(0,min(n-1,i)) for i,n in zip(pos,self.size()))
        return self.pos
    def image(self):return ImageGrab.grab()
    def child(self):
        hwnd,pid=self.desktop.target(self.pos)
        if not self.g.IsWindowVisible(hwnd) or not self.g.IsWindowEnabled(hwnd):
            raise ValueError('target unavailable')
        return hwnd,pid
    def mouse(self,kind,n,expected=None):
        target=self.child()
        if expected is None or target!=expected:raise ValueError('screen target needs approval')
        import win32api
        if win32api.GetAsyncKeyState(27)&0x8000:raise InterruptedError('Esc')
        h,pid=target
        cls=self.g.GetClassName(h)
        if kind=='click' and isinstance(cls,str) and (cls.lower()=='edit' or cls.lower().startswith('richedit')):
            self.clear_edit()
            b=self.editor_at(self.pos,target)
            b.mouse('click',n,h)
            self.editor=b
            return
        if kind not in ('click','right','scroll') or (kind=='right' and n!=1):raise ValueError('unsupported virtual input')
        if kind!='scroll':self.clear_edit()
        x,y=self.pos if kind=='scroll' else self.g.ScreenToClient(h,self.pos)
        packed=ct.c_long((x&65535)|((y&65535)<<16)).value
        if kind=='scroll':
            self.g.PostMessage(h,0x20a,ct.c_long((120*n)<<16).value,packed)
        else:
            for i in range(n):
                if win32api.GetAsyncKeyState(27)&0x8000:raise InterruptedError('Esc')
                if self.child()!=target:raise ValueError('target changed')
                self.g.PostMessage(h,0x204 if kind=='right' else (0x203 if i else 0x201),2 if kind=='right' else 1,packed)
                self.g.PostMessage(h,0x205 if kind=='right' else 0x202,0,packed)
            if kind=='click' and n==1:
                root=self.g.GetAncestor(h,2)
                if type(root) is int and root:self.nav_root=(root,pid)
    def clear_edit(self):
        self.editor=None
        self.nav_root=None
        self.nav_value=None

    def editor_at(self,point,target):
        """Bind only the visible child that the virtual cursor approved."""
        import win32process
        h,pid=target
        if self.desktop.target(point)!=target:raise ValueError('target changed')
        root=self.g.GetAncestor(h,2)
        tid,actual_pid=win32process.GetWindowThreadProcessId(root)
        if actual_pid!=pid:raise ValueError('target changed')
        b=Bound((root,pid,tid))
        local=self.g.ScreenToClient(root,point)
        if b.child_at(local)!=h:raise ValueError('target changed')
        b.shift(local)
        return b

    def focused_edit(self):
        if self.editor is None:
            if self.nav_root is None:raise ValueError('click a visible supported editor first')
            target,point=self.desktop.focused_edit()
            if len(target)!=5 or target[0] not in ('browser','search','explorer_search') or tuple(target[1:3])!=self.nav_root:
                raise ValueError('navigation field changed')
            if not all(0<=v<n for v,n in zip(point,self.size())):raise ValueError('outside screen')
            return target,point
        b=self.editor
        focus,local=b.focused_edit()
        point=b.g.ClientToScreen(b.hwnd,local)
        if self.desktop.target(point)!=(focus,b.pid):
            self.clear_edit()
            raise ValueError('editor no longer visible')
        if not all(0<=v<n for v,n in zip(point,self.size())):raise ValueError('outside screen')
        return (b.hwnd,b.pid,b.tid,focus),point

    def typing(self,text,cancelled,expected):
        if cancelled.is_set():raise InterruptedError('cancelled')
        target,point=self.focused_edit()
        if target!=expected:raise ValueError('editor changed')
        self.nav_value=None
        if self.editor is not None:return self.editor.typing(text,cancelled,expected=expected[3])
        from uia_read import navigation_value
        if not navigation_value(target,point,self.size(),text,cancelled):raise ValueError('navigation field does not support verified virtual text; no retry')
        self.nav_value=(target,text)
        return True

    def edit_key(self,key,cancelled,expected):
        if cancelled.is_set() or self.focused_edit()[0]!=expected:raise ValueError('editor changed')
        if self.editor is None:raise ValueError('navigation field editing keys unavailable')
        return self.editor.edit_key(key,cancelled,expected[3])


    def submit_address(self,expected,cancelled):
        # No global keyboard events. Only the approved, currently focused
        # navigation field with verified text from this task.
        if expected[0] not in ('browser','explorer_search') or not self.nav_value or self.nav_value[0]!=expected:
            raise ValueError('navigation not approved')
        target,point=self.focused_edit()
        if target!=expected or cancelled.is_set():raise ValueError('navigation changed')
        from uia_read import navigation_value
        text=self.nav_value[1]
        self.nav_value=None
        if not navigation_value(target,point,self.size(),text,cancelled,verify_only=True):
            raise ValueError('navigation value changed')
        _,root,pid,tid,_=expected
        b=Bound((root,pid,tid))
        info=GuiInfo()
        info.size=ct.sizeof(info)
        if not b.u.GetGUIThreadInfo(tid,ct.byref(info)) or not info.focus:raise ValueError('no keyboard target')
        child=info.focus
        b.check(child)
        if self.focused_edit()[0]!=expected or self.g.GetForegroundWindow()!=root or cancelled.is_set() or b.u.GetAsyncKeyState(27)&0x8000:
            raise ValueError('navigation focus changed')
        # A provider may ignore these messages; never fall back to global
        # keys, repeat a posted Enter, or claim that navigation succeeded.
        self.g.PostMessage(child,0x100,13,1)
        try:b.check(child)
        finally:
            if self.g.IsWindow(child) and b.process.GetWindowThreadProcessId(child)[1]==pid:
                self.g.PostMessage(child,0x101,13,ct.c_long(0xc0000001).value)

    def drag_target(self,start,end):
        if start==end:raise ValueError('same drag point')
        target=self.desktop.target(start)
        b=self.editor_at(start,target)
        local=lambda p:self.g.ScreenToClient(b.hwnd,p)
        # Bind one visible native child for the entire path.
        if any(self.desktop.target(p)!=target for p in b.drag_path(start,end)):
            raise ValueError('drag crosses visible controls')
        proof=b.drag_target(local(start),local(end))
        return (b.hwnd,b.pid,b.tid,target,proof)

    def drag(self,start,end,expected,cancelled):
        if cancelled.is_set() or self.drag_target(start,end)!=expected:raise ValueError('drag target changed')
        root,pid,tid,target,proof=expected
        b=Bound((root,pid,tid))
        local=lambda p:self.g.ScreenToClient(root,p)
        def guard(p):
            return self.desktop.target(b.g.ClientToScreen(root,p))==target
        self.clear_edit()
        b.drag(local(start),local(end),proof,cancelled,visible_guard=guard)
        self.pos=end
        if b.edit_anchor is not None:self.editor=b
