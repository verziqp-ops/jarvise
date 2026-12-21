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
                from notepad_notes import read_notes
                self.assertEqual(read_notes().replace('\r\n','\n'),'Привіт\nWindows')
                gui.SendMessage(edit,0x00C5,1,0)  # EM_LIMITTEXT
                with self.assertRaisesRegex(ValueError,'would exceed editor text limit'):
                    target.typing('additional text',threading.Event(),edit)
                buf=ctypes.create_unicode_buffer(200)
                gui.SendMessage(edit,0x000D,len(buf),ctypes.addressof(buf))
                self.assertEqual(buf.value.replace('\r\n','\n'),'Привіт\nWindows')
            finally:
                if proc.poll() is None:proc.terminate()
                proc.wait(timeout=5)

class Guardrails(unittest.TestCase):
    def test_no_input_for_negation(self):
        from voice_review import read_only_request,information_only
        for request in ['Do not click anything','Не пиши','Пожалуйста, не нажимай']:
            self.assertTrue(read_only_request(request))
        self.assertTrue(information_only('Що таке процесор?'))
        self.assertFalse(information_only('Що таке на екрані?'))

    def test_focus_and_voice_interruption(self):
        from app import Freefall
        from live_runtime import Goal
        from unittest.mock import Mock
        from types import SimpleNamespace
        goal=Goal('write text',('window',42))
        ui=SimpleNamespace(busy=True,observing=False,agent=object(),live_goal=goal,
            listener_note=Mock(),pending=None,abort=Mock(),t=lambda uk,ru:uk)
        Freefall.dispatch_live(ui,'пауза')
        ui.abort.assert_called_once_with(keep_mic=True)
        ui.scope=lambda:('window',93)
        ui.agent=None
        ui.busy=False
        ui.retired=[]
        ui.repeat_action=None
        ui.replacement=None
        Freefall.dispatch_live(ui,'продовжуй')
        self.assertIsNone(ui.replacement)
        ui.scope=lambda:goal.scope
        Freefall.dispatch_live(ui,'продовжуй')
        self.assertEqual(ui.replacement,'write text')

    def test_mic_during_work_switches_to_live(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(realtime_audio=None,stream=None,preview=False,
            busy=True,live_enabled=False,live_mode=Mock())
        Freefall.listen(ui)
        ui.live_mode.setChecked.assert_called_once_with(True)

    def test_local_name_hint_does_not_rewrite_goal(self):
        from program_names import relevant
        from unittest.mock import patch
        with patch('program_names.labels',return_value=('Spotify','Studio2','Notepad')):
            self.assertEqual(relevant('запусти Spotfy'),['Spotify'])
            self.assertEqual(relevant('відкрий studio1 і notepad.txt'),[])

    def test_escape_cancels_even_when_paused_without_mic(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        api=SimpleNamespace(GetAsyncKeyState=lambda k:32768 if k==27 else 0)
        ui=SimpleNamespace(preview=False,status_at=float('inf'),listen=Mock(),abort=Mock(),
            hotkeys=set(),busy=False,stream=None,agent=None,pending=None,repeat_action=None,
            replacement=None,screen_feed=None,paused_goal=object(),authorizing=True,dreaming=Mock())
        ui.poll_hotkeys=Freefall.poll_hotkeys.__get__(ui)
        with patch.dict('sys.modules',win32api=api):
            Freefall.tick(ui)
            Freefall.tick(ui)
        ui.abort.assert_called_once_with()
        self.assertEqual(ui.dreaming.cancel.call_count,2)


class EvidenceAndLatency(unittest.TestCase):
    def test_preview_requires_measured_fast_engine(self):
        from speech_budget import SpeechBudget
        b=SpeechBudget()
        self.assertFalse(b.permits('CPU',2))
        b.observe('CPU',2,3)
        self.assertFalse(b.permits('CPU',2))
        b.observe('GPU',4,.8)
        self.assertTrue(b.permits('GPU',3))
        self.assertFalse(b.permits('GPU',9))
        self.assertFalse(b.permits('CPU',3))
        b.observe('GPU',2,3)
        self.assertFalse(b.permits('GPU',2))
        b.reset()
        self.assertFalse(b.permits('GPU',2))

    def test_tiny_target_change_is_distinct_from_no_change(self):
        from PIL import Image,ImageDraw
        from recovery import observed_change,ActionReceipt
        a=Image.new('RGB',(1920,1080),'white')
        b=a.copy()
        ImageDraw.Draw(b).rectangle((950,535,975,545),fill='black')
        self.assertEqual(observed_change(a,b,(960,540)),'target_region_changed')
        self.assertEqual(observed_change(a,a,(960,540)),'no_visible_change')
        self.assertEqual(observed_change(a,b.resize((800,600)),(960,540)),'geometry_changed')
        self.assertFalse(ActionReceipt().text_verified)
        self.assertTrue(ActionReceipt(text_verified=True).text_verified)


    def test_voice_benchmark_scores_aggregate_without_text(self):
        import sys
        from pathlib import Path
        from unittest.mock import patch
        root=str(Path(__file__).resolve().parent/'training')
        with patch.object(sys,'path',[root,*sys.path]):
            from voice_benchmark import summarize
        self.assertEqual(summarize([dict(errors=1,words=4,seconds=2,rtf=.5,failed=False),
                                    dict(errors=2,words=6,seconds=4,rtf=1,failed=True)]),
            dict(cases=2,WER=.3,failures=1,p50_seconds=3,p95_seconds=4,mean_rtf=.75))


class TestVisionAssist(unittest.TestCase):
    def test_omni_unique_candidate(self):
        from vision_backends import omni_center
        row=dict(content='Search',bbox=[.2,.3,.4,.5])
        self.assertEqual(omni_center({'parsed_content_list':[row]},(1000,800),'search'),(300,320))
        self.assertIsNone(omni_center({'parsed_content_list':[row,dict(content='Search',bbox=[.6,.3,.8,.5])]},(1000,800),'search'))
        self.assertIsNone(omni_center({'parsed_content_list':[dict(content='Search',bbox=[-1,0,.4,.5])]},(1000,800),'search'))

    def test_desk_click_only(self):
        from vision_backends import desk_point
        self.assertEqual(desk_point('pyautogui.click(x=0.2500, y=0.5000)',(800,600)),(200,300))
        self.assertIsNone(desk_point('pyautogui.click(x=1.1000, y=0.5000)',(800,600)))
        self.assertIsNone(desk_point('pyautogui.click(x=0.2500, y=0.5000); evil()', (800,600)))
        self.assertIsNone(desk_point("pyautogui.write(message='hello')",(800,600)))

    def test_disabled_and_unavailable(self):
        from unittest.mock import patch
        from threading import Event
        from PIL import Image
        from vision_backends import VisionAssist
        im=Image.new('RGB',(100,100))
        with patch('vision_backends.post',side_effect=OSError('not running')) as post:
            self.assertIsNone(VisionAssist().candidate(im,'Search',Event()))
            post.assert_not_called()
            v=VisionAssist('omni')
            self.assertIsNone(v.candidate(im,'Search',Event()))
            self.assertEqual(v.status,'unavailable')


class TestFusion(unittest.TestCase):
    def test_symbols_are_distinct(self):
        from grounding import unique_center,corroborated_center
        from vision_backends import omni_center
        rows=[dict(name=s,point=(20+i*20,20),type='ControlType.Button') for i,s in enumerate(('+','-','='))]
        self.assertEqual(unique_center(rows,'='),(60,20))
        self.assertIsNone(unique_center(rows,'×'))
        self.assertEqual(corroborated_center(rows,'+',(20,20),(100,100)),(20,20))
        data={'parsed_content_list':[dict(content=s,bbox=[i*.2,0,i*.2+.1,.1]) for i,s in enumerate(('+','-','='))]}
        self.assertEqual(omni_center(data,(100,100),'='),(45,5))

    def test_fusion_sequence_cache_and_fallback(self):
        from unittest.mock import patch
        from threading import Event
        from PIL import Image
        from vision_backends import VisionAssist
        im=Image.new('RGB',(100,100))
        token=Event()
        calls=[]
        def fake(stage,*args):
            calls.append(stage)
            if stage=='omni':return {'parsed_content_list':[dict(content='Other',bbox=[.1,.1,.2,.2])]}
            return {'choices':[{'message':{'content':'pyautogui.click(x=0.2500, y=0.5000)'}}]}
        v=VisionAssist('fusion')
        with patch('vision_backends.post',side_effect=fake):
            self.assertEqual(v.candidate(im,'Search',token),(25,50))
            self.assertEqual(v.candidate(im,'Search',token),(25,50))
            self.assertEqual(calls,['omni','desk'])
            self.assertEqual(v.candidate(im,'Other',token),(15,15))
            self.assertEqual(calls,['omni','desk'])
            self.assertEqual(v.candidate(Image.new('RGB',(100,100),'white'),'Search',token),(25,50))
            self.assertEqual(calls,['omni','desk','omni','desk'])

    def test_missing_backend_cooldown(self):
        from unittest.mock import patch
        from threading import Event
        from PIL import Image
        from vision_backends import VisionAssist
        v=VisionAssist('fusion')
        im=Image.new('RGB',(100,100))
        with patch('vision_backends.post',side_effect=OSError('not available')) as post:
            self.assertIsNone(v.candidate(im,'Search',Event()))
            self.assertIsNone(v.candidate(im,'Search',Event()))
            self.assertEqual(post.call_count,2)

@unittest.skipUnless(os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true','Windows Edge integration')
class ChatDraftIntegration(unittest.TestCase):
    def test_fill_existing_chat_then_send_separately(self):
        from chat_window import ChatWindow
        html="""<a href="/c/abc-123">Coins</a>
        <div id="prompt-textarea" contenteditable="true"></div>
        <button data-testid="send-button" onclick="document.querySelector('div').innerText='SENT'">Send</button>"""
        class Fixture(ChatWindow):
            def open_context(self,browser):
                context=super().open_context(browser)
                context.route("https://chatgpt.com/**",lambda route:route.fulfill(content_type='text/html',body=html))
                return context
        with TemporaryDirectory() as folder:
            window=Fixture(folder)
            cancel=threading.Event()
            try:
                window.call('open','',cancel)
                window.call('select','Coins',cancel)
                window.call('fill','Жовті монети',cancel)
                window.call('fill','Сині кристали',cancel)
                previous=window.call('read','',cancel)
                self.assertEqual(previous[1],'Сині кристали')
                window.call('rewrite',(previous,'Підготуй гру із синіми кристалами'),cancel)
                with self.assertRaises(ValueError):window.call('rewrite',(previous,'застаріла правка'),cancel)
                window.call('send','',cancel)
                with self.assertRaises(ValueError):window.call('send','',cancel)
            finally:
                window.jobs.put(('close','',None,None))
                window.thread.join(15)

class ConversationalNotebook(unittest.TestCase):
    def test_retract_and_replace_keeps_older_ideas(self):
        from app import Freefall
        from idea_session import Ideas
        from types import SimpleNamespace
        from unittest.mock import Mock
        ideas=Ideas(None)
        ideas.replace(['Зробити карту','Жовті монети'])
        ui=SimpleNamespace(ideas=ideas,idea_recording=True,bot=SimpleNamespace(ready=lambda:True),
                           idea_idle=lambda:True,idea_labels=Mock(),say=Mock(),idea_prompt='old')
        self.assertTrue(Freefall.handle_ideas(ui,'а нє забудь останнє, краще зроби сині кристали'))
        self.assertEqual(ideas.rows,['Зробити карту','зроби сині кристали'])
        self.assertEqual(ui.idea_prompt,'')
