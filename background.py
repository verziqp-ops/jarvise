"""Private, window-bound input. No SendInput or foreground fallback in this module."""
import ctypes as ct
import io
import os
import time
from ctypes import wintypes as wt
from PIL import ImageGrab

class GuiInfo(ct.Structure):
    _fields_=[('size',wt.DWORD),('flags',wt.DWORD),('active',wt.HWND),('focus',wt.HWND),
              ('capture',wt.HWND),('menu',wt.HWND),('move',wt.HWND),('caret',wt.HWND),('rect',wt.RECT)]

def windows():
    import win32gui as g, win32process as p
    found=[]
    def add(hwnd,_):
        if g.IsWindowVisible(hwnd) and not g.IsIconic(hwnd) and g.GetWindowText(hwnd).strip():
            tid,pid=p.GetWindowThreadProcessId(hwnd)
            if pid!=os.getpid() and g.GetClassName(hwnd) not in ('CASCADIA_HOSTING_WINDOW_CLASS','ConsoleWindowClass','ApplicationFrameWindow'):
                found.append((g.GetWindowText(hwnd)[:65],(hwnd,pid,tid)))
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

    def child(self):
        g=self.g
        pos=self.global_pos()
        h=self.hwnd
        for _ in range(16):
            pt=g.ScreenToClient(h,pos)
            sub=self.u.ChildWindowFromPointEx(h,wt.POINT(*pt),7)
            if not sub or h==sub:
                break
            self.check(sub)
            h=sub
        return h

    def mouse(self,kind,n,expected=None):
        h=self.child()
        if expected and h!=expected:
            raise ValueError('changed')
        x,y=self.global_pos()
        if kind!='scroll':
            x,y=self.g.ScreenToClient(h,(x,y))
        pos=ct.c_long((x&65535)|((y&65535)<<16)).value
        if kind=='scroll':
            self.g.PostMessage(h,0x20a,ct.c_long((120*n)<<16).value,pos)
        else:
            for i in range(n):
                self.check(h)
                self.g.PostMessage(h,0x203 if i else 0x201,1,pos)
                self.g.PostMessage(h,0x202,0,pos)

    def typing(self,text,cancelled):
        info=GuiInfo()
        info.size=ct.sizeof(info)
        if not self.u.GetGUIThreadInfo(self.tid,ct.byref(info)) or not info.focus:
            raise ValueError('select input')
        self.check(info.focus)
        if 'edit' not in self.g.GetClassName(info.focus).lower():
            raise ValueError('unsupported input')
        for unit in memoryview(text.encode('utf-16-le')).cast('H'):
            if cancelled.is_set(): return
            self.check(info.focus)
            self.g.PostMessage(info.focus,0x102,unit,1)
            time.sleep(.007)
