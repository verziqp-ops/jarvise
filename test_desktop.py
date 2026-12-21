import os
import unittest
import time
import struct
import control
from freefall.audio.vad import EnergyVAD

class Routing(unittest.TestCase):
    def test_commands(self):
        cases={
          'Відкрий Гугл і знайди краба.':[('web','краба')],
          'открой ютуб и найди игру':[('video','игру')],
          'Відкрий пж Google і зменши звук на 10':[('open','google'),('volume',-10)],
          'знайди файл краб':[('file','краб')],
          'знайди фото банана':[('images','банана')],
          'Відкрий Google і знайди фото банана':[('images','банана')],
          'найди картинку кота':[('images','кота')],
          'прокрути вниз':[('scroll',-3)],
          'прокрути вверх':[('scroll',3)],
          'не натисни тут':[],
          'відкрий гугл і не тисни':[],
          'відкрий гугл і потім невідомо':[],
          'перемісти курсор вліво на 25':[('move',(-25,0))],
          'Що на екрані?':[('screen','Що на екрані?')],
          'объясни ошибку':[('screen','объясни ошибку')],
          'нажми кнопку старт':[('locate','нажми кнопку старт')],
          'Де на екрані кнопка?':[('point','Де на екрані кнопка?')],
        }
        for s,v in cases.items():
            with self.subTest(s=s):self.assertEqual(control.parse(s),v)

    def test_action_request(self):
        self.assertTrue(control.action_request('відкрий калькулятор'))
        self.assertTrue(control.action_request('знайди фото'))
        self.assertFalse(control.action_request('що на екрані?'))
        self.assertFalse(control.action_request('не відкрий сайт'))

    def test_point(self):
        self.assertEqual(control.parse('знайди на екрані слово'),[('point','знайди на екрані слово')])
        self.assertEqual(control.task_step('{"action":"click","point":[714,704]}',800,460),('click',(571,323)))
        with self.assertRaises(ValueError):control.task_step('{"action":"open","point":[0,0]}',800,460)
        self.assertEqual(control.location('{"point":[500,500]}',800,460),(400,230))
        for value in ('null','[1001,0]','[0,-1]','[true,5]'):
            with self.assertRaises(ValueError):control.location('{"point":'+value+'}',800,460)

    def test_endpoint(self):
        vad=EnergyVAD()
        events=[]
        for n in [0]*6+[6200]*20+[0]*22:
            events.extend(e.kind for e in vad.feed(struct.pack('<h',n)*480,emit_speech=False))
        self.assertEqual(events,['start','end'])

    @unittest.skipUnless(os.name=='nt','Win32')
    def test_background(self):
        import win32gui as w
        import win32process
        from background import Bound
        import win32api,win32con as c
        inst=win32api.GetModuleHandle(None)
        clicks=[]
        def receive(hwnd,msg,wparam,lparam):
            if msg in (c.WM_LBUTTONDOWN,c.WM_LBUTTONUP):
                clicks.append((hwnd,msg))
                return 0
            return w.DefWindowProc(hwnd,msg,wparam,lparam)
        wc=w.WNDCLASS()
        wc.lpszClassName='FreefallWindowTest'
        wc.hInstance=inst
        wc.lpfnWndProc=receive
        w.RegisterClass(wc)
        self.addCleanup(w.UnregisterClass,wc.lpszClassName,inst)
        def make(x):
            handle=w.CreateWindow(wc.lpszClassName,'test',c.WS_POPUP|c.WS_VISIBLE,
                                  x,80,180,80,0,0,inst,None)
            self.addCleanup(w.DestroyWindow,handle)
            w.ShowWindow(handle,c.SW_SHOWNORMAL)
            return handle
        h=make(40)
        other=make(350)
        w.PumpWaitingMessages()
        tid,pid=win32process.GetWindowThreadProcessId(h)
        b=Bound((h,pid,tid))
        prev=w.GetCursorPos(),w.GetForegroundWindow()
        b.mouse('click',1)
        for _ in range(8):
            w.PumpWaitingMessages()
            time.sleep(.02)
        self.assertEqual(clicks,[(h,c.WM_LBUTTONDOWN),(h,c.WM_LBUTTONUP)])
        self.assertEqual(prev,(w.GetCursorPos(),w.GetForegroundWindow()))
        w.ShowWindow(h,c.SW_HIDE)
        with self.assertRaises(ValueError): b.mouse('click',1)

class TestAcceleration(unittest.TestCase):
    def test_gpu_selection_and_cpu_fallback(self):
        from acceleration import qwen_candidates,vulkan_devices
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root=Path(temp)
            gpu=root/'llama-vulkan'/'llama-server.exe'
            gpu.parent.mkdir()
            gpu.touch()
            probe=lambda _: 'Available devices:\n  Vulkan0: GPU (8192 MiB, 7000 MiB free)'
            self.assertEqual([x[0] for x in qwen_candidates(root,'auto',probe)],['Vulkan','CPU'])
            self.assertEqual([x[0] for x in qwen_candidates(root,'cpu',probe)],['CPU'])
            self.assertEqual([x[0] for x in qwen_candidates(root,'auto',lambda _: '')],['CPU'])
            self.assertEqual(vulkan_devices('ggml_vulkan: init failed'),[])
    def test_whisper_cpu_without_verified_cuda(self):
        from acceleration import whisper_candidates
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            root=Path(temp)
            self.assertEqual([x[0] for x in whisper_candidates(root,root,'auto',lambda:True)],['CPU'])
            from acceleration import cuda_dir, CUDA_SHA
            folder=cuda_dir(root)
            folder.mkdir(parents=True)
            (folder/'whisper-cli.exe').touch()
            (folder/'verified.txt').write_text(CUDA_SHA,'ascii')
            self.assertEqual([x[0] for x in whisper_candidates(root,root,'auto',lambda:True)],['CUDA','CPU'])
            self.assertEqual([x[0] for x in whisper_candidates(root,root,'cpu',lambda:True)],['CPU'])


class TestVoiceCorrection(unittest.TestCase):
    def test_known_voice_errors(self):
        for s in ('відкрац гугл','відкрай гугл','чуєш, відкрий гугл','давай відкрий Google','можеш відкрити гугл'):
            self.assertEqual(control.parse(s),[('open','google')],s)
        for s in ('не відкрий гугл','гугл','відкрив гугл','чи відкрив гугл?'):
            self.assertEqual(control.parse(s),[],s)
    def test_warm_payload(self):
        from speech_warm import multipart
        body,content=multipart(bytes(960),'uk')
        self.assertIn(b'RIFF',body)
        self.assertIn(b'no_context',body)
        self.assertIn(b'uk',body)
        self.assertIn('multipart/form-data',content)
    def test_virtual_scope_does_not_move_system_cursor(self):
        from unittest.mock import Mock
        from background import ScreenCursor
        d=Mock()
        d.size=(800,600)
        d.os._user32.GetSystemMetrics.side_effect=lambda n:(800,600)[n]
        d.target.return_value=(123,456)
        d.win.IsWindowVisible.return_value=True
        d.win.IsWindowEnabled.return_value=True
        d.win.ScreenToClient.return_value=(20,30)
        cursor=ScreenCursor(d)
        cursor.shift((50,60))
        self.assertEqual(cursor.global_pos(),(50,60))
        with self.assertRaises(ValueError):cursor.mouse('click',1)
        cursor.mouse('click',1,(123,456))
        self.assertEqual(d.win.PostMessage.call_count,2)
        d.move.assert_not_called()
        with self.assertRaises(ValueError):cursor.mouse('click',1,(999,456))


class TestNaturalIntentAndUIA(unittest.TestCase):
    def test_colloquial_fast_path(self):
        for phrase in ('чуєш тіп открой гугл','чуєш, ну тіпа зайди в гугл','можеш відкрити Google?','відкрац гугл'):
            self.assertEqual(control.parse(phrase),[('open','google')],phrase)
        self.assertEqual(control.parse('найди мені там фотку банана'),[('images','банана')])
        self.assertEqual(control.parse('зроби звук трохи тихіше'),[('volume',-2)])
        self.assertEqual(control.parse('не відкрий гугл'),[])
        self.assertEqual(control.parse('ти відкрив гугл?'),[])
    def test_intent_only_classifies(self):
        from natural_intent import validate_intent
        self.assertEqual(validate_intent('{"kind":"task"}'),'task')
        self.assertEqual(validate_intent('{"kind":"answer"}'),'answer')
        for raw in ('{"kind":"task","command":"click"}','{"kind":"approve"}','[]','{"kind":[]}','garbage'):
            self.assertEqual(validate_intent(raw),'clarify')
    def test_uia_unique_name_and_bounds(self):
        from uia_read import sanitize,match_point,context_hint
        rows=sanitize([{'name':'Save','type':'ControlType.Button','rect':[110,220,170,260]},
                       {'name':'Cancel','type':'ControlType.Button','rect':[200,220,260,260]},
                       {'name':'Outside','type':'ControlType.Button','rect':[0,0,5,5]}],(100,200),(300,200))
        self.assertEqual(len(rows),2)
        self.assertEqual(match_point(rows,'натисни кнопку зберегти'),(40,40))
        self.assertIsNone(match_point(rows+rows[:1],'натисни Save'))
        self.assertIsNone(match_point(rows,'натисни невідому'))
        self.assertIn('Save',context_hint(rows,(300,200)))


class TestCloudSettings(unittest.TestCase):
    def test_release_family_and_no_downgrade(self):
        from updates import newest
        assets=[dict(name='Freefall.exe'),dict(name='SHA256.txt')]
        rows=[dict(tag_name='v99.0.0',assets=assets),dict(tag_name='freefall-windows-0.2.1',assets=assets),
              dict(tag_name='freefall-windows-9.0.0',draft=True,assets=assets),
              dict(tag_name='freefall-windows-8.0.0',assets=[])]
        self.assertFalse(newest(rows,'0.2.2')['newer'])
        rows.append(dict(tag_name='freefall-windows-0.2.10',assets=assets))
        info=newest(rows,'0.2.2')
        self.assertTrue(info['newer'])
        self.assertTrue(info['url'].endswith('freefall-windows-0.2.10'))
    def test_key_format_and_redaction(self):
        from key_store import validate,redact
        key='test_dummy_key_0123456789'
        self.assertEqual(validate(key),key)
        self.assertNotIn(key,redact('error '+key,key))
        with self.assertRaises(ValueError):validate('not a key')
    @unittest.skipUnless(os.name=='nt','Windows DPAPI')
    def test_protected_key_roundtrip(self):
        from key_store import save,load
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as td:
            p=Path(td)/'key.dpapi'
            key='test_dummy_key_0123456789'
            save(p,key)
            self.assertNotIn(key.encode(),p.read_bytes())
            self.assertEqual(load(p),key)


class TestVisualTasks(unittest.TestCase):
    def test_open_is_goal_not_direct_launch(self):
        from visual_task import task_kind,path_points
        self.assertEqual(task_kind('відкрий гугл',control.parse('відкрий гугл')),'task')
        self.assertEqual(task_kind('відкрий 2 фото',[]),'task')
        self.assertEqual(task_kind('відсортуй робочий стіл',[]),'task')
        self.assertEqual(task_kind('як відкрити гугл',[]),'answer')
        self.assertEqual(path_points((0,0),(120,60))[-1],(120,60))
    def test_optional_model_files(self):
        import brain
        self.assertEqual(len(brain.model_files('4b')),2)
        self.assertEqual(sum(x[1] for x in brain.model_files('4b')),2951255968)
        self.assertNotEqual(brain.model_files('2b'),brain.model_files('4b'))

    def test_browser_address_only(self):
        from uia_read import address_info
        raw=dict(name='Address and search bar',id=[42,12],rect=[100,20,500,50])
        self.assertEqual(address_info(raw,(800,600)),((42,12),(300,35)))
        self.assertIsNone(address_info(dict(raw,name='Password'),(800,600)))
        self.assertTrue(control.valid_address_text('https://www.google.com/'))
        self.assertTrue(control.valid_address_text('банан'))
        self.assertFalse(control.valid_address_text('javascript:alert(1)'))
        self.assertFalse(control.valid_address_text('file:///C:/'))


class TestWindowTaskRouting(unittest.TestCase):
    def test_colloquial_minimize(self):
        from visual_task import task_kind
        for text in ('зверни вікна всі','згорни всі вікна','сверни окна все'):
            self.assertEqual(task_kind(text,[]),'task')
        self.assertEqual(task_kind('як згорнути всі вікна',[]),'answer')


class TestColloquialWindowIntent(unittest.TestCase):
    def test_word_order_and_scope(self):
        from visual_task import task_kind,whole_desktop_goal
        for text in ('зверни вікна всі','згорни усі вікна','сверни все окна','мінімізуй вікна','minimize all windows'):
            self.assertEqual(task_kind(text,[]),'task',text)
        for text in ('зверни вікна всі','згорни усі вікна','minimize all windows'):
            self.assertTrue(whole_desktop_goal(text),text)
        self.assertFalse(whole_desktop_goal('згорни вікно'))
        self.assertEqual(task_kind('як згорнути всі вікна',[]),'answer')
        self.assertIsNone(task_kind('не згортай вікна',[]))
    def test_scope_warning_does_not_switch_or_act(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(bot=Mock(),secondary=True,bound=object(),say=Mock(),t=lambda a,b:a)
        ui.bot.ready.return_value=True
        Freefall.think(ui,'зверни вікна всі','task')
        self.assertIn('основний курсор',ui.say.call_args.args[0])
        self.assertTrue(ui.secondary)
    def test_explicit_plan_fallback(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(plan_unknown_text='Незнайома фраза',busy=False,agent=None,pending=None,
            realtime_audio=None,retired=[],repeat_action=None,plan_unknown=Mock(),think=Mock())
        Freefall.plan_unrecognized(ui)
        ui.think.assert_called_once_with('Незнайома фраза','task')
        self.assertEqual(ui.plan_unknown_text,'')


class TestNamedGrounding(unittest.TestCase):
    def test_label_not_a_launch_command(self):
        from planner import model_line
        from grounding import unique_center
        self.assertEqual(model_line('{"action":"click","point":[500,500],"target":"Browser"}'),'click 500 500')
        self.assertIsNone(model_line('{"action":"click","point":[500,500],"target":""}'))
        self.assertIsNone(model_line('{"action":"open","point":[500,500],"target":"Browser"}'))
        rows=[dict(name='Browser',point=(900,800)),dict(name='Music',point=(700,800))]
        self.assertEqual(unique_center(rows,'Browser'),(900,800))
        self.assertIsNone(unique_center(rows+[dict(name='Browser',point=(300,400))],'Browser'))


class TestWindowsSearch(unittest.TestCase):
    def test_search_input_and_host_boundaries(self):
        from uia_read import address_info,SEARCH_NAMES
        raw=dict(name='Search box',id=[42,12],rect=[100,20,500,50])
        self.assertEqual(address_info(raw,(800,600),SEARCH_NAMES),((42,12),(300,35)))
        self.assertIsNone(address_info(dict(raw,name='Password'),(800,600),SEARCH_NAMES))
        self.assertIsNone(address_info(raw,(800,600)))
        for query in ('Google Chrome','Блокнот','Visual Studio Code','Calculator'):
            self.assertTrue(control.valid_search_text(query),query)
        for query in ('cmd /c test','powershell -command test','file.ps1','a&b','a\nb','https://example.com'):
            self.assertFalse(control.valid_search_text(query),query)
        root=r'C:\Windows'
        path=root+r'\SystemApps\MicrosoftWindows.Client.CBS_cw5n1h2txyewy\SearchHost.exe'
        self.assertTrue(control.system_search_host(path,root))
        self.assertFalse(control.system_search_host(r'C:\Temp\SearchHost.exe',root))
        self.assertFalse(control.system_search_host(root+r'\SystemApps\Other\SearchHost.exe',root))
    def test_search_cannot_submit_with_enter(self):
        from unittest.mock import Mock
        from types import SimpleNamespace
        ui=SimpleNamespace(focused_edit=Mock(),keys=Mock())
        cancel=Mock()
        cancel.is_set.return_value=False
        with self.assertRaises(ValueError):
            control.Desktop.submit_address(ui,('search',1,2,3,(4,)),cancel)
        ui.keys.assert_not_called()


class TestCorroboratedTarget(unittest.TestCase):
    def test_only_unique_close_actionable_target(self):
        from grounding import corroborated_center
        rows=[dict(name='Save',point=(400,300),type='ControlType.Button')]
        self.assertEqual(corroborated_center(rows,'Save',(401,300),(800,600)),(400,300))
        self.assertIsNone(corroborated_center(rows,'Save',(500,300),(800,600)))
        self.assertIsNone(corroborated_center(rows*2,'Save',(401,300),(800,600)))
        self.assertIsNone(corroborated_center([dict(rows[0],type='ControlType.Edit')],'Save',(401,300),(800,600)))


@unittest.skipUnless(os.name=='nt','Win32')
class TestIndependentWindowInput(unittest.TestCase):
    def test_window_local_text(self):
        import win32gui as w,win32process as proc,win32api,win32con as c,threading
        from background import Bound
        inst=win32api.GetModuleHandle(None)
        wc=w.WNDCLASS()
        wc.lpszClassName='JarvisLocalEditTest'
        wc.hInstance=inst
        wc.lpfnWndProc=w.DefWindowProc
        w.RegisterClass(wc)
        self.addCleanup(w.UnregisterClass,wc.lpszClassName,inst)
        def make(x):
            parent=w.CreateWindow(wc.lpszClassName,'fixture',c.WS_POPUP|c.WS_VISIBLE,x,80,230,120,0,0,inst,None)
            self.addCleanup(w.DestroyWindow,parent)
            edit=w.CreateWindow('Edit','',c.WS_CHILD|c.WS_VISIBLE|c.ES_MULTILINE|c.ES_WANTRETURN,10,10,190,80,parent,0,inst,None)
            return parent,edit
        h,edit=make(40)
        other,other_edit=make(350)
        w.PumpWaitingMessages()
        tid,pid=proc.GetWindowThreadProcessId(h)
        bound=Bound((h,pid,tid))
        bound.shift((40,30))
        self.assertEqual(bound.child(),edit)
        previous=(w.GetCursorPos(),w.GetForegroundWindow())
        bound.mouse('click',1,edit)
        w.PumpWaitingMessages()
        self.assertEqual(previous,(w.GetCursorPos(),w.GetForegroundWindow()))
        self.assertEqual(bound.focused_edit()[0],edit)
        bound.typing('Привіт\nСвіт',threading.Event(),edit)
        w.PumpWaitingMessages()
        self.assertEqual(w.GetWindowText(edit).replace('\r\n','\n'),'Привіт\nСвіт')
        self.assertEqual(w.GetWindowText(other_edit),'')
        self.assertEqual(previous,(w.GetCursorPos(),w.GetForegroundWindow()))
        bound.edit_key('delete',threading.Event(),edit)
        w.PumpWaitingMessages()
        self.assertEqual(w.GetWindowText(edit).replace('\r\n','\n'),'Привіт\nСві')
        with self.assertRaises(ValueError):bound.typing('oops',threading.Event(),other_edit)
        with self.assertRaises(ValueError):bound.drag_target((40,30),(220,110))
        # Native text selection uses the local edit caret, not a focus-
        # stealing mouse-down. The original text and other window stay intact.
        start,end=(12,12),(40,12)
        target=bound.drag_target(start,end)
        bound.drag(start,end,target,threading.Event())
        w.PumpWaitingMessages()
        self.assertEqual(previous,(w.GetCursorPos(),w.GetForegroundWindow()))
        self.assertEqual(w.GetWindowText(edit).replace('\r\n','\n'),'Привіт\nСві')
        self.assertEqual(w.GetWindowText(other_edit),'')
    def test_drag_messages_stay_in_one_control(self):
        import threading
        from unittest.mock import Mock,patch
        from background import Bound
        b=Bound.__new__(Bound)
        b.pos=(10,10)
        b.edit_anchor=None
        b.hwnd=1
        b.pid=3
        b.g=Mock()
        b.u=Mock()
        b.u.GetAsyncKeyState.return_value=0
        b.process=Mock()
        b.process.GetWindowThreadProcessId.return_value=(2,3)
        b.g.IsWindow.return_value=True
        b.g.GetClassName.return_value='FixtureControl'
        b.g.ClientToScreen.side_effect=lambda h,p:p
        b.g.ScreenToClient.side_effect=lambda h,p:p
        b.size=Mock(return_value=(200,200))
        b.child_at=Mock(return_value=11)
        b.drag_target=Mock(return_value=(11,(2,3),(200,200)))
        with patch('background.time.sleep'):
            b.drag((10,10),(50,60),(11,(2,3),(200,200)),threading.Event())
        msgs=[call.args[:3] for call in b.g.PostMessage.call_args_list]
        self.assertEqual(msgs[0],(11,0x201,1))
        self.assertEqual(msgs[-1],(11,0x202,0))
        self.assertTrue(all(h==11 for h,_,_ in msgs))
        self.assertEqual(b.pos,(50,60))
        b.g.SetCursorPos.assert_not_called()


class TestLocalizedSearch(unittest.TestCase):
    def test_ukrainian_search_caption_and_hint_priority(self):
        import json
        from uia_read import SEARCH_NAMES,address_info,sanitize,context_hint
        from grounding import corroborated_center
        name='Пошук програм, налаштувань та документів'
        raw=dict(name=name,id=[42,12],rect=[100,20,500,50])
        self.assertEqual(address_info(raw,(800,600),SEARCH_NAMES),((42,12),(300,35)))
        rows=sanitize([dict(name=name,type='ControlType.Edit',rect=raw['rect']),
                       dict(name='Private editor',type='ControlType.Edit',rect=[10,60,100,90])],(0,0),(800,600))
        self.assertEqual(len(rows),1)
        self.assertEqual(corroborated_center(rows,name,(300,35),(800,600)),(300,35))
        crowded=[dict(name='Other '+str(i),type='ControlType.Button',point=(20,20)) for i in range(25)]
        self.assertEqual(json.loads(context_hint(crowded+rows,(800,600)))[0]['name'],name)
        self.assertIsNone(corroborated_center(rows,name,(700,550),(800,600)))


class TestExplorerControl(unittest.TestCase):
    def test_explorer_identity_and_literal_file_search(self):
        from uia_read import address_info,EXPLORER_SEARCH_NAMES
        root=r'C:\Windows'
        self.assertTrue(control.explorer_host(root+r'\explorer.exe',root))
        self.assertFalse(control.explorer_host(r'C:\Temp\explorer.exe',root))
        raw=dict(name='Search in Pictures',id=[42,12],rect=[100,20,500,50])
        self.assertEqual(address_info(raw,(800,600),EXPLORER_SEARCH_NAMES),((42,12),(300,35)))
        self.assertIsNone(address_info(dict(raw,name='Address bar'),(800,600),EXPLORER_SEARCH_NAMES))
        self.assertIsNone(address_info(dict(raw,name='Password'),(800,600),EXPLORER_SEARCH_NAMES))
        for q in ('photo.png','Мої фото','notes.txt','2026 holiday'):
            self.assertTrue(control.valid_file_query(q),q)
        for q in ('a.exe','test.lnk','test.ps1','cmd /c test','C:\\Pictures','kind:picture','a&b'):
            self.assertFalse(control.valid_file_query(q),q)

    def test_explorer_submit_only_current_verified_search_field(self):
        from unittest.mock import Mock,patch
        from types import SimpleNamespace
        target=('explorer_search',1,2,3,(4,))
        cancel=Mock()
        cancel.is_set.return_value=False
        desktop=SimpleNamespace(focused_edit=Mock(return_value=(target,(20,30))),keys=Mock())
        with patch.dict('sys.modules',win32api=SimpleNamespace(GetAsyncKeyState=lambda key:0)):
            control.Desktop.submit_address(desktop,target,cancel)
            desktop.keys.assert_called_once_with(('return',))
            desktop.keys.reset_mock()
            desktop.focused_edit.return_value=(('search',1,2,3,(4,)),(20,30))
            with self.assertRaises(ValueError):control.Desktop.submit_address(desktop,target,cancel)
            desktop.keys.assert_not_called()


class TestVirtualDesktopEditor(unittest.TestCase):
    def test_anchor_and_text_never_move_system_mouse(self):
        from unittest.mock import Mock,patch
        from background import ScreenCursor
        from threading import Event
        d=Mock()
        d.size=(800,600)
        d.os._user32.GetSystemMetrics.side_effect=lambda n:(800,600)[n]
        d.target.return_value=(123,456)
        d.win.IsWindowVisible.return_value=True
        d.win.IsWindowEnabled.return_value=True
        d.win.GetClassName.return_value='Edit'
        d.win.GetAncestor.return_value=100
        d.win.ScreenToClient.return_value=(20,30)
        b=Mock()
        b.hwnd,b.pid,b.tid=100,456,789
        b.g.ClientToScreen.return_value=(50,60)
        b.child_at.return_value=123
        b.focused_edit.return_value=(123,(20,30))
        cursor=ScreenCursor(d)
        cursor.shift((50,60))
        with patch('background.Bound',return_value=b),patch.dict('sys.modules',win32process=Mock(GetWindowThreadProcessId=Mock(return_value=(789,456)))):
            cursor.mouse('click',1,(123,456))
            b.mouse.assert_called_once_with('click',1,123)
            target,point=cursor.focused_edit()
            self.assertEqual(target,(100,456,789,123))
            self.assertEqual(point,(50,60))
            cursor.typing('hello',Event(),target)
            b.typing.assert_called_once()
            d.target.return_value=(321,456)
            with self.assertRaises(ValueError):cursor.typing('hello',Event(),target)
            self.assertIsNone(cursor.editor)
        d.move.assert_not_called()

    def test_right_click_and_anchor_clear(self):
        from unittest.mock import Mock
        from background import ScreenCursor
        d=Mock()
        d.size=(800,600)
        d.os._user32.GetSystemMetrics.side_effect=lambda n:(800,600)[n]
        d.target.return_value=(123,456)
        d.win.IsWindowVisible.return_value=True
        d.win.IsWindowEnabled.return_value=True
        d.win.GetClassName.return_value='Button'
        d.win.ScreenToClient.return_value=(20,30)
        cursor=ScreenCursor(d)
        cursor.editor=Mock()
        cursor.mouse('right',1,(123,456))
        self.assertIsNone(cursor.editor)
        self.assertEqual([c.args[1] for c in d.win.PostMessage.call_args_list],[0x204,0x205])
        d.move.assert_not_called()


class TestVirtualNavigation(unittest.TestCase):
    def test_modern_input_requires_approved_window_and_verified_value(self):
        from unittest.mock import Mock,patch
        from background import ScreenCursor
        from threading import Event
        d=Mock()
        d.size=(800,600)
        d.os._user32.GetSystemMetrics.side_effect=lambda n:(800,600)[n]
        target=('browser',100,456,789,(1,2))
        d.focused_edit.return_value=(target,(200,40))
        c=ScreenCursor(d)
        with self.assertRaises(ValueError):c.focused_edit()
        c.nav_root=(100,456)
        with patch('uia_read.navigation_value',return_value=True) as write:
            self.assertTrue(c.typing('example.com',Event(),target))
            write.assert_called_once()
            self.assertEqual(c.nav_value,(target,'example.com'))
        with patch('uia_read.navigation_value',return_value=False):
            with self.assertRaises(ValueError):c.typing('other.example',Event(),target)
            self.assertIsNone(c.nav_value)
        d.focused_edit.return_value=(('browser',101,456,789,(1,2)),(200,40))
        with self.assertRaises(ValueError):c.focused_edit()
        d.move.assert_not_called()
        d.keys.assert_not_called()

    def test_drag_requires_same_visible_child(self):
        from unittest.mock import Mock
        from background import ScreenCursor
        d=Mock()
        d.size=(800,600)
        c=ScreenCursor(d)
        b=Mock()
        b.hwnd,b.pid,b.tid=100,456,789
        b.drag_path.return_value=[(10,10),(20,20),(30,30)]
        c.editor_at=Mock(return_value=b)
        d.target.side_effect=lambda p:(999,456) if p==(20,20) else (123,456)
        with self.assertRaises(ValueError):c.drag_target((10,10),(30,30))
        b.drag_target.assert_not_called()
        d.move.assert_not_called()
