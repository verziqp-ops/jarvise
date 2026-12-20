from pathlib import Path
from tempfile import TemporaryDirectory
import os
import time
import threading
import unittest

class LocalFeatures(unittest.TestCase):
    def test_vocabulary(self):
        from voice_review import parse_terms,corrected
        terms=parse_terms('спотіфай = Spotify\nвс код = VS Code')
        self.assertEqual(corrected('Спотіфай і ВС код 42 «спотіфай» спотіфай.txt',terms),
                         'Spotify і VS Code 42 «спотіфай» спотіфай.txt')
        with self.assertRaises(ValueError):parse_terms('раунд 2 = раунд 3')

    def test_recovery(self):
        from planner import rejection,model_line
        caps=(False,False,False,False)
        for raw,code in [('{"action":"type","text":"hi"}','scope_no_text'),
                         ('{"action":"click","point":[375,485],"target":"visible name"}','target_name_missing'),
                         ('{"action":"click","point":[1200,-1],"target":"Open"}','invalid_coordinates'),
                         ('{"action":"open","text":"Notepad"}','unsupported_launch'),
                         ('bad','malformed_response')]:
            self.assertIsNone(model_line(raw,*caps))
            self.assertEqual(rejection(raw,caps)[0],code)

    def test_pause_and_resume(self):
        from listener import route
        from voice_review import needs_review
        self.assertEqual(route('пауза',True)[0],'pause')
        self.assertEqual(route('продовжуй')[0],'resume')
        self.assertFalse(needs_review('пауза','пауза',True,True))

    def test_project_history(self):
        from projects import Projects,export
        with TemporaryDirectory() as folder:
            root=Path(folder)
            db=Projects(root/'projects.sqlite')
            db.save('test',['відкрий вікно'],'')
            db.save('test',['Друга ідея'],'Чернетка')
            db=Projects(root/'projects.sqlite')
            record,=db.find('ІДЕЯ')
            for md in (True,False):
                self.assertIn('Друга ідея',export(root,record,md).read_text('utf-8-sig'))
            db.delete(record[0])
            self.assertEqual(len(list(db.find('test'))),1)

    def test_long_pause(self):
        import struct
        from voice_review import new_vad
        vad=new_vad()
        frames=[struct.pack('<h',5000+(i%2)*5500)*480 for i in range(120)]
        events=[e.kind for pcm in frames+[bytes(960)]*21 for e in vad.feed(pcm,emit_speech=False)]
        self.assertEqual(events,['start'])

@unittest.skipUnless(os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true','isolated Windows runner')
class WindowsIntegration(unittest.TestCase):
    def test_notepad_background_unicode(self):
        import subprocess
        import win32gui as gui
        import win32process as process
        from background import Bound
        import ctypes
        with TemporaryDirectory() as folder:
            sample=Path(folder)/'Jarvis-Notepad.txt'
            sample.write_text('',encoding='utf8')
            proc=subprocess.Popen([str(Path(os.environ['SystemRoot'])/'System32'/'notepad.exe'),str(sample)])
            try:
                handles=[]
                def collect(hwnd,_):
                    if gui.IsWindowVisible(hwnd) and process.GetWindowThreadProcessId(hwnd)[1]==proc.pid:
                        handles.append(hwnd)
                    return True
                for _ in range(80):
                    gui.EnumWindows(collect,None)
                    if handles:break
                    time.sleep(.1)
                self.assertTrue(handles,'Notepad did not expose a window in its process')
                h=handles[0]
                tid,pid=process.GetWindowThreadProcessId(h)
                target=Bound((h,pid,tid))
                edit=gui.FindWindowEx(h,0,'Edit',None)
                self.assertTrue(edit,'Expected classic Notepad on Windows Server')
                _,point,_=target.edit_details(edit)
                target.shift(point)
                target.mouse('click',1,edit)
                target.typing('Привіт\nWindows',threading.Event(),edit)
                buf=ctypes.create_unicode_buffer(200)
                gui.SendMessage(edit,0x000D,len(buf),ctypes.addressof(buf))
                self.assertEqual(buf.value.replace('\r\n','\n'),'Привіт\nWindows')
            finally:
                if proc.poll() is None:proc.terminate()
                proc.wait(timeout=5)
