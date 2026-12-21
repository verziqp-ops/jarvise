import unittest
from PIL import Image
from session import Agent

class TestSession(unittest.TestCase):
    def agent(self,*answers):
        replies=iter(answers)
        class Model:
            def ask(self,*args):return next(replies)
        agent=Agent(Model(),'Натисни Start','uk',True,lambda:Image.new('RGB',(800,600),self.color))
        self.color='white'
        self.addCleanup(agent.stop)
        return agent.start()

    def test_step_and_verification(self):
        a=self.agent('{"action":"click","point":[500,500]}','{"action":"done","text":"OK"}','{"complete":true}')
        name,step=a.outbox.get(timeout=12)
        self.assertEqual(name,'step',repr(step))
        self.assertEqual(step[:2],('click',(400,300)))
        self.color='blue'
        a.inbox.put(True)
        name,r=a.outbox.get(timeout=12)
        self.assertEqual(name,'finished',repr(r))
        self.assertEqual(r.status,'done')
        self.assertGreaterEqual(r.verified_p,.5)
        self.assertEqual(a.observations,[('click',(400,300),'target_region_changed')])

    def test_replan_and_stop(self):
        a=self.agent('{"action":"done","text":"OK"}','{"complete":false}','{"action":"down","point":[500,500]}')
        name,step=a.outbox.get(timeout=12)
        self.assertEqual(name,'step',repr(step))
        self.assertEqual(step[0],'down')
        a.stop()
        a.outbox.get(timeout=12)
        self.assertNotIn(('down',(400,300)),a.history)

    def test_native_mapping(self):
        from native_client import project
        from types import SimpleNamespace
        frame=SimpleNamespace(meta={'region':[-400,75,800,600]},width=400,height=300)
        self.assertEqual(project(frame,dict(x=250,y=125)),(101,326))
        self.assertIsNone(project(frame,dict(x=400,y=0)))

    def test_pointer(self):
        from PySide6.QtWidgets import QApplication
        from view import Pointer
        app=QApplication.instance() or QApplication([])
        p=Pointer()
        p.place((85,95))
        start=p.slide.startValue()
        p.slide.setCurrentTime(p.slide.duration()//2)
        self.assertNotIn(p.pos(),(start,p.goal))
        p.slide.setCurrentTime(p.slide.duration())
        self.assertEqual(p.pos(),p.goal)
        p.close()

class TestLiveActions(unittest.TestCase):
    def test_repeat_cadence_pause_stop(self):
        from live_actions import RepeatAction
        actions=[]
        a=RepeatAction('click',(10,20),123,None,None,10)
        verify=lambda:actions.append('verified')
        send=lambda:actions.append('clicked')
        self.assertFalse(a.tick(10.9,False,verify,send))
        self.assertFalse(a.tick(11,True,verify,send))
        self.assertTrue(a.tick(50,False,verify,send))
        self.assertFalse(a.tick(50.1,False,verify,send))
        a.stop()
        self.assertFalse(a.tick(99,False,verify,send))
        self.assertEqual(actions,['verified','clicked'])

    def test_target_failure_stops_before_action(self):
        from live_actions import RepeatAction
        a=RepeatAction('down',(3,4),1,None,None,0)
        def fail():raise ValueError('target')
        with self.assertRaises(ValueError):
            a.tick(1,False,fail,lambda:self.fail('sent after failed verification'))
        self.assertTrue(a.stopped)
        self.assertFalse(a.tick(2,False,lambda:None,lambda:self.fail('sent after stop')))

    def test_voice_stop_and_repeat(self):
        from live_actions import is_stop,repeat_text
        for s in ('Стоп!','зупинися','остановись','stop'):
            self.assertTrue(is_stop(s))
        self.assertFalse(is_stop('не стоп'))
        self.assertEqual(repeat_text('Натискай кнопку x2'),'натисни кнопку x2')

class TestCursorLifecycle(unittest.TestCase):
    def test_clear_pending_keeps_bound_cursor(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(pending=object(),pending_text=None,approve=Mock(),reject=Mock(),cursor=Mock(),bound=object())
        Freefall.clear_pending(ui)
        self.assertIsNone(ui.pending)
        ui.cursor.hide.assert_not_called()
        Freefall.clear_pending(ui,hide_cursor=True)
        ui.cursor.hide.assert_called_once()

class TestRealtimeBridge(unittest.IsolatedAsyncioTestCase):
    async def test_private_stream_and_cancel(self):
        import asyncio, queue, threading
        from types import SimpleNamespace
        from unittest.mock import AsyncMock,Mock
        from realtime_bridge import stream
        stop=threading.Event()
        audio=queue.Queue()
        agent=SimpleNamespace(backend=SimpleNamespace(name='fake:fixture'),feed_audio=Mock())
        frame=SimpleNamespace(meta={'region':[0,0,100,100]})
        s=SimpleNamespace(owner=True,private_capture=True,mode='background',target_app='notepad.exe',ring=SimpleNamespace(newest=lambda:frame),live=None)
        s.live_start=AsyncMock(side_effect=lambda **kw:setattr(s,'live',agent))
        s.live_stop=AsyncMock()
        s.stop=AsyncMock()
        hub=SimpleNamespace(sessions=[s])
        def ready(msg):audio.put(bytes(960))
        job=asyncio.create_task(stream(hub,audio,stop,'notepad.exe',ready))
        await asyncio.sleep(.1)
        stop.set()
        await asyncio.wait_for(job,2)
        s.live_start.assert_awaited_once_with(speak=False)
        self.assertEqual(len(agent.feed_audio.call_args.args[0]),1440)
        s.live_stop.assert_awaited_once()
        s.stop.assert_awaited_once()

class TestLocalScreenFeed(unittest.TestCase):
    def test_change_gate_and_stop(self):
        from PIL import Image
        from local_live import ScreenFeed
        images=iter([Image.new('RGB',(160,120),'white'),Image.new('RGB',(160,120),'white'),Image.new('RGB',(160,120),'black')])
        feed=ScreenFeed(lambda:next(images))
        feed.sample()
        self.assertEqual(feed.snapshot()[0],1)
        feed.sample()
        self.assertEqual(feed.snapshot()[0],1)
        feed.sample()
        self.assertEqual(feed.snapshot()[0],2)
        feed.stop()
        self.assertIsNone(feed.snapshot()[1])

    def test_partial_never_runs_action(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        import threading
        token=threading.Event()
        ui=SimpleNamespace(partial_token=token,voice_speaking=True,partial_note=Mock(),abort=Mock(),command=Mock())
        Freefall.finish_partial(ui,token,'відкрий браузер')
        ui.command.assert_not_called()
        ui.abort.assert_not_called()
        ui.partial_note.setText.assert_called_once()
        ui.partial_token=token
        Freefall.finish_partial(ui,token,'стоп')
        ui.abort.assert_called_once()

class TestRecovery(unittest.TestCase):
    def test_repeat_on_same_state_and_new_state(self):
        from recovery import Recovery
        r=Recovery()
        old=Image.new('RGB',(800,600),'white')
        changed=Image.new('RGB',(800,600),'black')
        r.record('click',(400,300),old)
        self.assertTrue(r.repeated('click',(405,302),old))
        self.assertFalse(r.repeated('click',(600,300),old))
        self.assertFalse(r.repeated('click',(400,300),changed))
        self.assertTrue(r.stale())
        self.assertTrue(r.stale())
        self.assertFalse(r.stale())

    def test_stale_replan_requires_new_approval(self):
        helper=TestSession()
        self.addCleanup(helper.doCleanups)
        a=helper.agent('{"action":"click","point":[500,500]}',
                       '{"action":"click","point":[700,500]}',
                       '{"action":"done","text":"OK"}','{"complete":true}')
        name,step=a.outbox.get(timeout=15)
        self.assertEqual(name,'step',repr(step))
        a.inbox.put('stale_target')
        name,step=a.outbox.get(timeout=15)
        self.assertEqual(name,'step',repr(step))
        self.assertEqual(step[:2],('click',(560,300)))
        self.assertEqual(a.history,[])
        helper.color='blue'
        a.inbox.put(True)
        name,result=a.outbox.get(timeout=15)
        self.assertEqual(name,'finished',repr(result))
        self.assertEqual(result.status,'done')
        self.assertEqual(a.history,[('click',(560,300))])

    def test_refused_action_does_not_restart(self):
        helper=TestSession()
        self.addCleanup(helper.doCleanups)
        a=helper.agent('{"action":"click","point":[500,500]}')
        name,step=a.outbox.get(timeout=15)
        self.assertEqual(name,'step',repr(step))
        a.inbox.put(False)
        name,result=a.outbox.get(timeout=15)
        self.assertEqual(name,'finished',repr(result))
        self.assertEqual(a.history,[])
        self.assertEqual(result.status,'stopped')

class TestFullPlanner(unittest.TestCase):
    def test_command_allowlist(self):
        from planner import allowed_line
        self.assertEqual(allowed_line('click 10 20 left x2'),'double 10 20')
        self.assertEqual(allowed_line('scroll 10 20 0 900'),'scroll 10 20 0 360')
        self.assertEqual(allowed_line('wait 9000'),'wait 3000')
        self.assertEqual(allowed_line('inspect 10 20 30 40'),'inspect 10 20 30 40')
        self.assertIsNone(allowed_line('type "hello"'))
        self.assertEqual(allowed_line('type "hello"',True),'type "hello"')
        for line in ('open "cmd"','press win+r','hold mouse left','click 20 20 right','click 2000 20','scroll 10 20 1 2','type ""','task add "other"'):
            self.assertIsNone(allowed_line(line,True),line)

    def test_upstream_context_and_one_action_per_turn(self):
        from planner import FullPlanner
        calls=[]
        answers=iter(['click 500 500\nclick 700 500\n','done "OK"\n'])
        class Model:
            async def planner_stream(self,messages,images,cancel):
                calls.append((messages,images))
                yield next(answers)
            def ask(self,*args):return '{"complete":true}'
        state=['white']
        agent=FullPlanner(Model(),'Open settings','uk',True,lambda:Image.new('RGB',(800,600),state[0]))
        self.addCleanup(agent.stop)
        agent.start()
        kind,step=agent.outbox.get(timeout=15)
        self.assertEqual(kind,'step',repr(step))
        self.assertEqual(step[:2],('click',(400,300)))
        self.assertEqual(len(agent.history),0)
        state[0]='blue'
        agent.inbox.put(True)
        kind,result=agent.outbox.get(timeout=15)
        self.assertEqual(kind,'finished',repr(result))
        self.assertEqual(result.status,'done')
        self.assertEqual(len(agent.history),1)
        self.assertEqual(len(calls),2)
        self.assertIn('JARVIS CLIENT CAPABILITIES',calls[0][0][0].content)
        self.assertTrue(calls[0][1])
        self.assertNotEqual(calls[0][1][0].jpeg,calls[1][1][0].jpeg)

    def test_invalid_reply_recovers_without_input(self):
        from planner import FullPlanner
        replies=iter(['open "cmd"\n','click 500 500\n'])
        class Model:
            async def planner_stream(self,messages,images,cancel):yield next(replies)
        agent=FullPlanner(Model(),'Find settings','uk',True,lambda:Image.new('RGB',(800,600),'white'))
        self.addCleanup(agent.stop)
        agent.start()
        kind,step=agent.outbox.get(timeout=15)
        self.assertEqual(kind,'step',repr(step))
        self.assertEqual(agent.history,[])
        agent.stop()
        agent.outbox.get(timeout=15)
        self.assertEqual(agent.history,[])

class TestListener(unittest.TestCase):
    def test_routing_does_not_replace_on_small_talk(self):
        from listener import route
        self.assertEqual(route('що робиш?',True),('status',''))
        self.assertEqual(route('привіт',True),('greeting','привіт'))
        self.assertEqual(route('відкрий Google',True)[0],'busy')
        self.assertEqual(route('зміни завдання: відкрий Google',True),('replace','відкрий Google'))
        self.assertEqual(route('стоп',True),('stop',''))
        self.assertEqual(route('підтверджую',True,True),('approve',''))
        self.assertEqual(route('підтверджую',True,False),('no_pending',''))
    def test_idle_release(self):
        from listener import release_idle
        self.assertFalse(release_idle(100,0,True,[]))
        self.assertFalse(release_idle(100,0,False,[object()]))
        self.assertFalse(release_idle(89,0,False,[]))
        self.assertTrue(release_idle(90,0,False,[]))
    def test_single_speech_process(self):
        import brain,threading,time
        from unittest.mock import patch
        entered=threading.Event()
        release=threading.Event()
        token=threading.Event()
        calls=[]
        def fake(*args):
            calls.append(1)
            entered.set()
            release.wait(2)
            return 'ok'
        def second():
            try:brain.transcribe(b'', 'uk',cancelled=token)
            except InterruptedError:pass
        with patch.object(brain,'_transcribe',side_effect=fake):
            a=threading.Thread(target=lambda:brain.transcribe(b'','uk'))
            a.start()
            self.assertTrue(entered.wait(2))
            b=threading.Thread(target=second)
            b.start()
            time.sleep(.1)
            token.set()
            b.join(2)
            release.set()
            a.join(2)
        self.assertFalse(b.is_alive())
        self.assertEqual(calls,[1])
    def test_screen_comparison_is_small(self):
        from local_live import ScreenFeed
        feed=ScreenFeed(lambda:Image.new('RGB',(1920,1080),'white'))
        feed.sample()
        self.assertEqual(feed.changed.size,(160,90))
        self.assertEqual(feed.snapshot()[1].size,(1920,1080))
        for _ in range(5):feed.sample()
        self.assertEqual(feed.revision,1)
        self.assertEqual(feed.quiet,5)
        feed.stop()
        self.assertIsNone(feed.changed)

    def test_status_during_active_task_does_not_interrupt(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(busy=True,observing=False,agent=object(),pending=object(),
            repeat_action=None,replacement=None,retired=[],active_task='Open settings',
            query=Mock(),last_task_status='',listener_note=Mock(),abort=Mock(),
            confirm=Mock(),command=Mock(),t=lambda uk,ru:uk)
        Freefall.dispatch_live(ui,'що робиш?',spoken=True)
        self.assertIn('Open settings',ui.listener_note.setText.call_args.args[0])
        self.assertIn('підтвердження',ui.listener_note.setText.call_args.args[0])
        Freefall.dispatch_live(ui,'відкрий Google',spoken=True)
        ui.abort.assert_not_called()
        ui.command.assert_not_called()
        Freefall.dispatch_live(ui,'підтверджую',spoken=True)
        ui.confirm.assert_called_once()
        Freefall.dispatch_live(ui,'стоп',spoken=True)
        ui.abort.assert_called_once()

class TestContextMemory(unittest.TestCase):
    def test_notes_only_persist_and_scope(self):
        from context_memory import ContextMemory
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as td:
            path=Path(td)/'notes.json'
            m=ContextMemory(path)
            m.save_notes(['Use Ukrainian','Use Ukrainian'])
            m.record(('window',1),'task','Open settings','Screen completion verified','verified')
            m.record(('window',2),'answer','Other question','Other answer','answer')
            self.assertIn('Open settings',m.prompt(('window',1)))
            self.assertNotIn('Other answer',m.prompt(('window',1)))
            self.assertEqual(m.recent_task(('window',1)),'Open settings')
            self.assertIsNone(m.recent_task(('window',2)))
            self.assertNotIn('Open settings',path.read_text('utf8'))
            self.assertEqual(ContextMemory(path).notes,['Use Ukrainian'])
            self.assertIsNone(ContextMemory(path).recent_task(('window',1)))
            m.set_enabled(False)
            self.assertEqual(m.prompt(('window',1)),'')
            self.assertTrue(path.exists())
            m.clear()
            self.assertFalse(path.exists())
    def test_limits_and_sensitive_notes(self):
        from context_memory import ContextMemory,MAX_PROMPT,MAX_RECORDS
        m=ContextMemory(None)
        with self.assertRaises(ValueError):m.save_notes(['password: abc'])
        with self.assertRaises(ValueError):m.save_notes(['a'*161])
        m.save_notes(['Short note'])
        for i in range(50):m.record('desktop','answer','question '+str(i),'a'*350,'answer')
        m.record('desktop','task','API key example','example','sent')
        self.assertEqual(len(m.records),MAX_RECORDS)
        self.assertLessEqual(len(m.prompt('desktop')),MAX_PROMPT)
        self.assertNotIn('API key',m.prompt('desktop'))
    def test_disabled_does_not_record(self):
        from context_memory import ContextMemory
        m=ContextMemory(None,False)
        m.record('desktop','task','Open settings','verified','verified')
        self.assertEqual(len(m.records),0)
        self.assertEqual(m.prompt('desktop'),'')
    def test_listener_recall_is_read_only(self):
        from listener import route
        self.assertEqual(route('попереднє завдання'),('recall',''))


class TestScreenRetry(unittest.TestCase):
    def test_recovers_after_capture_error(self):
        from local_live import ScreenFeed
        from PIL import Image
        f=ScreenFeed(lambda:Image.new('RGB',(100,100),'white'))
        f.sample()
        old=f.revision
        f.error='temporary'
        f.image=None
        f.sample()
        self.assertIsNone(f.snapshot()[3])
        self.assertEqual(f.revision,old+1)
        f.stop()


class TestVoiceReview(unittest.TestCase):
    def test_pause_between_words_is_not_an_endpoint(self):
        import struct
        from voice_review import new_vad
        v=new_vad()
        speech=struct.pack('<h',6200)*480
        silence=bytes(960)
        events=[]
        for chunk in [silence]*6+[speech]*15+[silence]*12+[speech]*15:
            events.extend(e.kind for e in v.feed(chunk,emit_speech=False))
        self.assertEqual(events,['start'])
        for _ in range(20):events.extend(e.kind for e in v.feed(silence,emit_speech=False))
        self.assertEqual(events,['start','end'])
    def test_review_and_explicit_stop(self):
        from voice_review import needs_review
        self.assertTrue(needs_review('відкрий гугл','відкрий гугл',True))
        self.assertFalse(needs_review('відкрий гугл','відкрий гугл',False))
        self.assertTrue(needs_review('відкрий на','відкрий на',False))
        self.assertFalse(needs_review('стоп','стоп',True,True))
        self.assertFalse(needs_review('статус','статус',True,True))
    def test_review_fills_draft_without_dispatch(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(busy=False,observing=False,agent=None,pending=None,
            repeat_action=None,replacement=None,retired=[],last_voice_text='',voice_draft='',
            voice_raw=Mock(),edit=Mock(),line=Mock(),listener_note=Mock(),tab=Mock(),
            voice_review=Mock(),visual_tasks=Mock(),dispatch_live=Mock(),t=lambda uk,ru:uk)
        ui.visual_tasks.isChecked.return_value=False
        ui.voice_review.isChecked.return_value=True
        ui.line.text.return_value=''
        Freefall.accept_transcript(ui,'відкрац гугл')
        ui.line.setText.assert_called_once_with('відкрий гугл')
        ui.dispatch_live.assert_not_called()
        self.assertEqual(ui.last_voice_text,'відкрац гугл')
        ui.line.text.return_value='my typed draft'
        ui.line.setText.reset_mock()
        Freefall.accept_transcript(ui,'відкрий YouTube')
        ui.line.setText.assert_not_called()


class TestVisualPlannerDrag(unittest.TestCase):
    def test_drag_requires_primary_permission(self):
        from planner import allowed_line
        self.assertIsNone(allowed_line('drag 10 20 90 100'))
        self.assertEqual(allowed_line('drag 10 20 90 100',can_drag=True),'drag 10 20 90 100')
        self.assertIsNone(allowed_line('drag 10 20 1001 100',can_drag=True))
        self.assertIsNone(allowed_line('drag 10 20 10 20',can_drag=True))
    def test_drag_proposal_has_both_points(self):
        from planner import FullPlanner
        class Model:
            async def planner_stream(self,*args):yield 'drag 200 300 700 800\n'
        agent=FullPlanner(Model(),'Arrange icons','uk',False,lambda:Image.new('RGB',(800,600),'white'),can_drag=True)
        self.addCleanup(agent.stop)
        agent.start()
        kind,step=agent.outbox.get(timeout=15)
        self.assertEqual(kind,'step',repr(step))
        self.assertEqual(step[0],'drag')
        self.assertEqual(step[1],(160,180))
        self.assertEqual(step[3],(560,480))
        self.assertEqual(agent.history,[])
        agent.stop()
        agent.outbox.get(timeout=15)

    def test_enter_is_restricted_to_address_mode(self):
        from planner import allowed_line
        self.assertIsNone(allowed_line('press return'))
        self.assertEqual(allowed_line('press return',can_enter=True),'press return')
        self.assertIsNone(allowed_line('press win+r',can_enter=True))
        self.assertIsNone(allowed_line('press control+return',can_enter=True))


class TestPlannerFallback(unittest.TestCase):
    def test_exact_structured_action(self):
        from planner import model_line
        self.assertEqual(model_line('{"action":"click","point":[500,500]}'),'click 500 500')
        self.assertEqual(model_line(chr(96)*3+'text\nclick 10 20\n'+chr(96)*3),'click 10 20')
        self.assertIsNone(model_line('{"action":"click","point":[true,10]}'))
        self.assertIsNone(model_line('{"action":"click","point":[500,1001]}'))
        self.assertIsNone(model_line('{"action":"open","text":"google"}'))
        self.assertIsNone(model_line('{"action":"click","point":[1,2],"extra":1}'))
        self.assertIsNone(model_line('{"action":"enter"}'))
        self.assertIsNone(model_line('{"action":"drag","from":[1,2],"to":[3,4]}'))
        self.assertIsNone(model_line('I will click 10 20'))
    def test_invalid_stream_recovers_via_json(self):
        from planner import FullPlanner
        calls=[]
        class Model:
            async def planner_stream(self,*args):yield 'open "google"\n'
            def visual_step(self,*args):
                calls.append(args)
                return '{"action":"click","point":[500,500]}'
        agent=FullPlanner(Model(),'відкрий гугл','uk',True,lambda:Image.new('RGB',(800,600),'white'))
        self.addCleanup(agent.stop)
        agent.start()
        kind,step=agent.outbox.get(timeout=20)
        self.assertEqual(kind,'step',repr(step))
        self.assertEqual(step[:2],('click',(400,300)))
        self.assertEqual(len(calls),1)
        self.assertEqual(agent.history,[])
        agent.stop()
        agent.outbox.get(timeout=15)


class TestUnifiedVisualGoal(unittest.TestCase):
    def test_original_goal_bypasses_shortcut_parser(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        ui=SimpleNamespace(pending=None,agent=None,bound=None,repeat_requested=False,
            plan_unknown=Mock(),listener_note=Mock(),query=Mock(),tab=Mock(),
            clear_pending=Mock(),repeat_mode=Mock(),engine=Mock(),visual_tasks=Mock(),
            scope=Mock(return_value=('desktop',)),think=Mock(),fault=Mock())
        ui.repeat_mode.isChecked.return_value=False
        ui.engine.currentIndex.return_value=0
        ui.visual_tasks.isChecked.return_value=True
        goals=['чуєш тіп мені б ті дві картинки поруч',
               'було б добре бачити нотатник зліва',
               'а шо значить ця помилка?']
        with patch('control.parse',side_effect=AssertionError('shortcut parser called')), \
             patch('control.normalize_voice',side_effect=AssertionError('normalizer called')):
            for goal in goals:
                Freefall.command(ui,goal)
                ui.think.assert_called_with(goal,'visual')
            ui.say=Mock()
            ui.t=lambda uk,ru:uk
            ui.think.reset_mock()
            Freefall.command(ui,'не рухай ті файли')
            ui.think.assert_not_called()
            ui.say.assert_called_once()
        ui.fault.assert_not_called()

    def test_model_gets_goal_context_and_chooses_without_dictionary(self):
        from planner import FullPlanner
        calls=[]
        class Model:
            def visual_step(self,*args):
                calls.append(args)
                return '{"action":"click","point":[250,750]}'
            async def planner_stream(self,*args):
                raise AssertionError('unified path must not use legacy prompt')
                yield ''
        goal='Було б зручно, якби ця штука зліва була відкрита'
        agent=FullPlanner(Model(),goal,'uk',True,lambda:Image.new('RGB',(800,600),'white'),
                          memory='Earlier: file manager',unified=True)
        self.addCleanup(agent.stop)
        agent.start()
        name,step=agent.outbox.get(timeout=20)
        self.assertEqual(name,'step',repr(step))
        self.assertEqual(step[:2],('click',(200,450)))
        self.assertEqual(calls[0][0],goal)
        self.assertIn('Earlier: file manager',calls[0][4])
        self.assertEqual(agent.history,[])
        agent.stop()
        agent.outbox.get(timeout=15)

    def test_model_can_answer_without_input(self):
        from planner import FullPlanner
        class Model:
            def visual_step(self,*args):return '{"action":"say","text":"Це попередження Windows."}'
        agent=FullPlanner(Model(),'Що це за напис?','uk',True,
                          lambda:Image.new('RGB',(800,600),'white'),unified=True)
        self.addCleanup(agent.stop)
        agent.start()
        events=[]
        for _ in range(3):
            kind,result=agent.outbox.get(timeout=20)
            events.append(kind)
            if kind=='finished':break
        self.assertIn('finished',events)
        self.assertNotIn('step',events)
        self.assertEqual(result.status,'asked')
        self.assertEqual(agent.history,[])


class TestGrounding(unittest.TestCase):
    def test_crop_coordinates_edges_and_dpi(self):
        from grounding import crop_box,checked_crop,physical_to_logical
        box=crop_box((990,590),(1000,600))
        self.assertEqual(box,(488,216,1000,600))
        self.assertEqual(checked_crop('{"match":true,"point":[500,500]}',box),(744,408))
        for value in ('{"match":false,"point":[500,500]}','{"match":true,"point":[-1,500]}','{"match":true,"point":[true,500]}','{"match":true,"point":[500,500],"extra":1}'):
            self.assertIsNone(checked_crop(value,box))
        self.assertEqual(physical_to_logical((900,600),(0,0,1920,1080),(0,0,1280,720)),(600,400))
        self.assertEqual(physical_to_logical((-900,600),(-1920,0,0,1080),(-1920,0,1280,720)),(-1240,400))
    def test_named_ui_candidate_and_crop_refinement(self):
        from planner import FullPlanner
        from PIL import Image
        import io
        calls=[]
        class Model:
            def visual_step(self,*args):return '{"action":"click","point":[430,950],"target":"Browser"}'
            def refine_target(self,*args):
                calls.append(args)
                self_size=Image.open(io.BytesIO(args[4])).size
                if self_size!=(512,384):raise AssertionError(self_size)
                return '{"match":true,"point":[500,950]}'
        agent=FullPlanner(Model(),'Open browser','uk',True,lambda:Image.new('RGB',(1600,900),'white'),
            ui_read=lambda *args:[dict(name='Browser',point=(900,875),type='Button')],unified=True)
        self.addCleanup(agent.stop)
        agent.start()
        kind,step=agent.outbox.get(timeout=20)
        self.assertEqual(kind,'step',repr(step))
        self.assertEqual(step[0],'click')
        self.assertAlmostEqual(step[1][0],900,delta=3)
        self.assertAlmostEqual(step[1][1],880,delta=3)
        self.assertEqual(agent.target_label,'Browser')
        self.assertEqual(len(calls),1)
        self.assertEqual(agent.history,[])
        agent.stop()
        agent.outbox.get(timeout=15)
    def test_unverified_target_never_posts_step(self):
        from planner import FullPlanner
        class Model:
            def visual_step(self,*args):return '{"action":"click","point":[500,500],"target":"Missing icon"}'
            def refine_target(self,*args):return '{"match":false,"point":null}'
        agent=FullPlanner(Model(),'Open browser','uk',True,lambda:Image.new('RGB',(800,600),'white'),unified=True)
        self.addCleanup(agent.stop)
        agent.start()
        kind,result=agent.outbox.get(timeout=20)
        self.assertEqual(kind,'finished',repr(result))
        self.assertEqual(agent.history,[])


class TestFastVisualPlanning(unittest.TestCase):
    def test_uia_agreement_avoids_second_model_call(self):
        from planner import FullPlanner
        class Model:
            def visual_step(self,*args):return '{"action":"click","point":[500,500],"target":"Browser"}'
            def refine_target(self,*args):raise AssertionError('unnecessary crop request')
        agent=FullPlanner(Model(),'Open browser','uk',True,lambda:Image.new('RGB',(800,600),'white'),
            ui_read=lambda *args:[dict(name='Browser',point=(400,300),type='ControlType.Button')],unified=True)
        self.addCleanup(agent.stop)
        agent.start()
        kind,step=agent.outbox.get(timeout=20)
        self.assertEqual(kind,'step',repr(step))
        self.assertEqual(step[:2],('click',(400,300)))
        self.assertEqual(agent.planning_calls,1)
        self.assertGreaterEqual(agent.planning_seconds,0)
        self.assertEqual(agent.history,[])
        agent.stop()
        agent.outbox.get(timeout=15)
    def test_fenced_named_target_and_safe_alternate_shape(self):
        from planner import model_line
        from grounding import named_target
        raw=chr(96)*3+'json\n{"action":"click","x":500,"y":400,"target":"Browser","reason":"visible"}\n'+chr(96)*3
        self.assertEqual(model_line(raw),'click 500 400')
        self.assertEqual(named_target(raw),'Browser')
        self.assertIsNone(model_line('{"action":"click","x":500,"y":400,"target":"Browser","extra":"press return"}'))
        self.assertIsNone(model_line('{"action":"click","x":1500,"y":400,"target":"Browser"}'))
    def test_explicit_correction(self):
        from listener import route
        self.assertEqual(route('ні, замість цього відкрий блокнот',True),('replace','відкрий блокнот'))
        self.assertEqual(route('не це, а калькулятор',True),('replace','калькулятор'))
        self.assertEqual(route('мені не подобається',True)[0],'busy')


class TestIndependentPlanner(unittest.TestCase):
    def test_multiline_window_only(self):
        from planner import model_line
        raw='{"action":"type","text":"one\\ntwo"}'
        self.assertIsNone(model_line(raw,can_type=True))
        self.assertEqual(model_line(raw,can_type=True,window_input=True),'type "one\\ntwo"')
        self.assertIsNone(model_line('{"action":"type","text":"one\\ttwo"}',can_type=True,window_input=True))
    def test_window_drag_proposal(self):
        from planner import FullPlanner
        class Model:
            async def planner_stream(self,*args):yield 'drag 200 300 700 800\n'
        agent=FullPlanner(Model(),'Move visible item','uk',True,lambda:Image.new('RGB',(800,600),'white'),can_drag=True,window_input=True)
        self.addCleanup(agent.stop)
        agent.start()
        kind,step=agent.outbox.get(timeout=15)
        self.assertEqual(kind,'step',repr(step))
        self.assertEqual(step[0],'drag')
        self.assertEqual(step[1],(160,180))
        self.assertEqual(step[3],(560,480))
        agent.stop()
        agent.outbox.get(timeout=15)

    def test_right_click_and_edit_key_scoped(self):
        from planner import model_line
        raw='{"action":"right","point":[50,60],"target":"Text"}'
        self.assertIsNone(model_line(raw))
        self.assertEqual(model_line(raw,window_input=True),'click 50 60 right')
        self.assertIsNone(model_line('{"action":"edit_key","key":"left"}',can_type=True))
        self.assertEqual(model_line('{"action":"edit_key","key":"left"}',can_type=True,window_input=True),'press left')
        self.assertEqual(model_line('{"action":"edit_key","key":"backspace"}',can_type=True,window_input=True),'press backspace')
        self.assertIsNone(model_line('press control+v',can_type=True,window_input=True))
        self.assertIsNone(model_line('press return',can_type=True,window_input=True))


class TestLocalDrafts(unittest.TestCase):
    def test_draft_schema_and_persistence(self):
        import json
        import drafts
        from tempfile import TemporaryDirectory
        from pathlib import Path
        text='Ідея:\nЗробити локальний редактор.'
        self.assertEqual(drafts.draft_text(json.dumps({'action':'draft','text':text})),text)
        self.assertIsNone(drafts.draft_text('{"action":"draft","text":"x","send":true}'))
        with TemporaryDirectory() as d:
            path=Path(d)/'ideas.json'
            self.assertEqual(drafts.save(path,text),[text])
            self.assertEqual(drafts.read(path),[text])
            self.assertEqual(drafts.save(path,text),[text])
            with self.assertRaises(ValueError):drafts.save(path,'password: abc')
    def test_routine_no_arbitrary_mutation(self):
        import drafts
        from unittest.mock import Mock
        token=Mock()
        token.is_set.return_value=False
        desktop=Mock()
        target=('search',1,2,3,(4,))
        desktop.focused_edit.return_value=(target,(10,10))
        self.assertTrue(drafts.routine_step('type','task',target,'Calculator',None,desktop,token))
        self.assertFalse(drafts.routine_step('click','task',target,None,None,desktop,token))
        self.assertFalse(drafts.routine_step('type','task',target,'cmd /c test',None,desktop,token))
        self.assertFalse(drafts.routine_step('type','repeat',target,'Calculator',None,desktop,token))
        token.is_set.return_value=True
        self.assertFalse(drafts.routine_step('type','task',target,'Calculator',None,desktop,token))
    def test_model_draft_does_not_emit_input(self):
        from planner import FullPlanner
        class Model:
            def visual_step(self,*args):return '{"action":"draft","text":"Нова ідея"}'
        agent=FullPlanner(Model(),'Запиши ідею','uk',True,lambda:Image.new('RGB',(800,600),'white'),unified=True)
        self.addCleanup(agent.stop)
        agent.start()
        kind,result=agent.outbox.get(timeout=20)
        self.assertEqual((kind,result),('draft','Нова ідея'))
        for _ in range(3):
            kind,result=agent.outbox.get(timeout=20)
            self.assertNotEqual(kind,'step')
            if kind=='finished':break
        self.assertEqual(kind,'finished')


class TestWhisperOutputRecovery(unittest.TestCase):
    def test_zero_exit_without_transcript_does_not_crash(self):
        import brain
        from unittest.mock import Mock,patch
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import threading
        with TemporaryDirectory() as d:
            home=Path(d)
            (home/'Temp').mkdir()
            proc=Mock()
            proc.poll.return_value=0
            proc.returncode=0
            with patch.object(brain,'HOME',home),patch.object(brain.acceleration,'whisper_candidates',return_value=[('CPU',home)]),patch.object(brain.subprocess,'Popen',return_value=proc) as pop:
                self.assertEqual(brain._transcribe(bytes(960),'uk',cancelled=threading.Event()),'')
                args=pop.call_args.args[0]
                self.assertEqual(Path(args[args.index('-of')+1]).name,'transcript')
    def test_explicit_transcript_prefix_is_read(self):
        import brain
        from unittest.mock import Mock,patch
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import threading
        with TemporaryDirectory() as d:
            home=Path(d)
            (home/'Temp').mkdir()
            def run(args,**kwargs):
                Path(args[args.index('-of')+1]+'.txt').write_text('відкрий калькулятор','utf8')
                proc=Mock()
                proc.poll.return_value=0
                proc.returncode=0
                return proc
            with patch.object(brain,'HOME',home),patch.object(brain.acceleration,'whisper_candidates',return_value=[('CPU',home)]),patch.object(brain.subprocess,'Popen',side_effect=run):
                self.assertEqual(brain._transcribe(bytes(960),'uk',cancelled=threading.Event()),'відкрий калькулятор')


class TestIdeaSession(unittest.TestCase):
    def test_persistent_multiple_ideas_and_corrections(self):
        from idea_session import Ideas,action
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            p=Path(d)/'idea-session.json'
            s=Ideas(p)
            s.append('Додати темну тему')
            s.append('Ні, зробити перемикач теми')
            s.append('Відкрити блокнот')  # recorded, not a GUI action
            self.assertEqual(Ideas(p).rows,s.rows)
            self.assertIn('Ні, зробити перемикач теми',s.text())
            self.assertEqual(action("чуєш запам'ятовуй ідеї"),'start')
            self.assertEqual(action('зроби з усіх ідей промпт'),'prompt')
            self.assertEqual(action('відкрий ChatGPT і напиши всі ідеї'),'share_ideas')
            self.assertIsNone(action('Відкрити блокнот'))
            with self.assertRaises(ValueError):s.append('password: private')
            self.assertEqual(len(Ideas(p).rows),3)
    def test_capture_bypasses_gui_command(self):
        from app import Freefall
        from idea_session import Ideas
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(idea_recording=True,ideas=Ideas(None),idea_prompt='old',
            bot=SimpleNamespace(ready=lambda:False),busy=False,agent=None,
            idea_labels=Mock(),listener_note=Mock(),t=lambda uk,ru:uk,command=Mock())
        self.assertTrue(Freefall.handle_ideas(ui,'відкрити браузер у новому вікні'))
        self.assertEqual(ui.ideas.rows,['відкрити браузер у новому вікні'])
        self.assertEqual(ui.idea_prompt,'')
        ui.command.assert_not_called()


class TestAutomaticVoiceDispatch(unittest.TestCase):
    def test_recognized_voice_dispatches_without_enter(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(busy=False,observing=False,agent=None,pending=None,
            repeat_action=None,replacement=None,retired=[],last_voice_text='',voice_draft='',
            voice_raw=Mock(),edit=Mock(),line=Mock(),listener_note=Mock(),tab=Mock(),
            voice_review=Mock(),visual_tasks=Mock(),dispatch_live=Mock(),t=lambda uk,ru:uk)
        ui.voice_review.isChecked.return_value=False
        ui.visual_tasks.isChecked.return_value=True
        text='Відкрай блокнот і запиши там привіт.'
        Freefall.accept_transcript(ui,text)
        ui.dispatch_live.assert_called_once_with(text,spoken=True)
        ui.line.setText.assert_not_called()
        self.assertEqual(ui.last_voice_text,text)


class TestRoutineEditorPolicy(unittest.TestCase):
    def test_editor_auto_is_scoped_and_never_submits(self):
        from drafts import editor_step
        from unittest.mock import Mock,patch
        token=Mock()
        token.is_set.return_value=False
        bound=Mock()
        bound.edit_details.return_value=(12,(20,30),4)
        bound.child.return_value=12
        bound.focused_edit.return_value=(12,(20,30))
        with patch('drafts.classic_editor',return_value=True):
            self.assertTrue(editor_step('click',12,None,bound,token))
            self.assertTrue(editor_step('double',12,None,bound,token))
            self.assertTrue(editor_step('type',12,'Привіт',bound,token))
            self.assertTrue(editor_step('down',12,None,bound,token))
            self.assertFalse(editor_step('enter',12,None,bound,token))
            self.assertFalse(editor_step('edit_key',12,'backspace',bound,token))
            self.assertFalse(editor_step('click',13,None,bound,token))
            token.is_set.return_value=True
            self.assertFalse(editor_step('type',12,'Привіт',bound,token))
        token.is_set.return_value=False
        with patch('drafts.classic_editor',return_value=False):
            self.assertFalse(editor_step('click',12,None,bound,token))


class TestReadOnlyModelRecovery(unittest.TestCase):
    def test_transient_model_failure_then_proposal(self):
        from planner import FullPlanner
        calls=[]
        class Model:
            def visual_step(self,*args):
                calls.append(args)
                if len(calls)==1:raise OSError('temporary model error')
                return '{"action":"click","point":[500,500],"target":"Open"}'
        agent=FullPlanner(Model(),'Find app','uk',True,lambda:Image.new('RGB',(800,600),'white'),unified=True)
        self.addCleanup(agent.stop)
        agent.start()
        kind,step=agent.outbox.get(timeout=15)
        self.assertEqual(kind,'step',repr(step))
        self.assertEqual(len(calls),2)
        self.assertEqual(agent.history,[])
        self.assertIn('model_unavailable',agent.learning_events)
        agent.stop()
        agent.outbox.get(timeout=15)


class TestVirtualRoutineApproval(unittest.TestCase):
    def test_virtual_search_and_editor_keep_positive_checks(self):
        from unittest.mock import Mock,patch
        from background import ScreenCursor
        from threading import Event
        import drafts
        d=Mock()
        d.size=(800,600)
        c=ScreenCursor(d)
        target=('search',1,2,3,(4,))
        c.focused_edit=Mock(return_value=(target,(10,10)))
        def allow(text,goal,kind='task'):
            return drafts.routine_step('type',kind,target,text,c,d,Event(),point=(10,10),goal=goal)
        self.assertTrue(allow('Calculator','відкрий калькулятор'))
        self.assertFalse(allow('cmd /c test','відкрий калькулятор'))
        self.assertFalse(allow('Calculator','як відкрити калькулятор?'))
        self.assertFalse(allow('Calculator','відкрий калькулятор','repeat'))
        self.assertFalse(allow('Spotify','відкрий калькулятор'))
        self.assertFalse(drafts.routine_step('enter','task',target,None,c,d,Event(),goal='відкрий калькулятор'))
        c.focused_edit.return_value=(('search',1,2,3,(9,)),(10,10))
        self.assertFalse(allow('Calculator','відкрий калькулятор'))

    def test_virtual_click_only_verified_routine_targets(self):
        from unittest.mock import Mock,patch
        from background import ScreenCursor
        from threading import Event
        import drafts
        d=Mock()
        d.size=(800,600)
        c=ScreenCursor(d)
        target=(123,456)
        c.child=Mock(return_value=target)
        c.editor_at=Mock(side_effect=ValueError('not an editor'))
        with patch('drafts.search_button',return_value=True),patch('drafts.start_search_field',return_value=False),patch('drafts.ordinary_search_result',return_value=False):
            self.assertTrue(drafts.routine_step('click','task',target,None,c,d,Event(),point=(10,10),label='Search',goal='відкрий калькулятор'))
        with patch('drafts.search_button',return_value=False),patch('drafts.start_search_field',return_value=False),patch('drafts.ordinary_search_result',return_value=False):
            self.assertFalse(drafts.routine_step('click','task',target,None,c,d,Event(),point=(10,10),label='Delete',goal='відкрий калькулятор'))
        self.assertFalse(drafts.routine_step('drag','task',target,None,c,d,Event(),point=(10,10),goal='відкрий калькулятор'))

    def test_known_app_goal_not_question_or_negation(self):
        import drafts
        self.assertIn('calculator',drafts.ordinary_open_names('відкрий калькулятор'))
        for text in ('Як відкрити калькулятор?', 'не відкрий калькулятор','відкрий щось','відкрий калькулятор і видали файл'):
            self.assertFalse(drafts.ordinary_open_names(text))


class TestAutomationLevels(unittest.TestCase):
    def test_levels_and_navigation_grant(self):
        from unittest.mock import Mock
        from threading import Event
        from background import ScreenCursor
        import drafts
        d=Mock()
        d.size=(800,600)
        c=ScreenCursor(d)
        target=('browser',1,2,3,(4,))
        point=(10,10)
        c.focused_edit=Mock(return_value=(target,point))
        def allowed(op,text,level,goal='відкрий Google',grant=None):
            return drafts.routine_step(op,'task',target,text,c,d,Event(),point=point,goal=goal,level=level,navigation_target=grant)
        self.assertFalse(allowed('type','https://www.google.com/',0))
        self.assertFalse(allowed('type','https://www.google.com/',1))
        self.assertTrue(allowed('type','https://www.google.com/',2))
        self.assertFalse(allowed('type','https://example.com/',2))
        self.assertFalse(allowed('type','javascript:alert(1)',2))
        self.assertFalse(allowed('type','https://www.google.com/',2,'як відкрити Google?'))
        c.nav_value=(target,'https://www.google.com/')
        self.assertFalse(allowed('enter',None,2))
        self.assertTrue(allowed('enter',None,2,grant=target))
        c.nav_value=(target,'https://example.com/')
        self.assertFalse(allowed('enter',None,2,grant=target))
        self.assertFalse(allowed('drag',(100,100),2))

    def test_manual_level_and_literal_file_search(self):
        from unittest.mock import Mock
        from threading import Event
        import drafts
        d=Mock()
        target=('search',1,2,3,(4,))
        d.focused_edit.return_value=(target,(10,10))
        self.assertFalse(drafts.routine_step('type','task',target,'Calculator',None,d,Event(),level=0))
        self.assertTrue(drafts.navigation_goal_text('знайди файл photo.png','explorer_search','photo.png'))
        self.assertFalse(drafts.navigation_goal_text('знайди файл photo.png','explorer_search','other.png'))
        self.assertFalse(drafts.navigation_goal_text('знайди файл script.ps1','explorer_search','script.ps1'))
        self.assertEqual(drafts.automation_level(99),1)


class TestShellAutomation(unittest.TestCase):
    def test_start_button_uses_actual_provider_not_model_caption(self):
        import drafts
        from unittest.mock import Mock,patch
        from threading import Event
        target=(10,20)
        with patch('drafts.shell_button_role',return_value='start') as probe:
            self.assertTrue(drafts.search_button(target,(50,60),'Windows logo',Mock(),Event()))
            probe.assert_called_once()
        with patch('drafts.shell_button_role',return_value=None):
            self.assertFalse(drafts.search_button(target,(50,60),'Start',Mock(),Event()))

    def test_shell_requires_real_taskbar_identity(self):
        import drafts
        from unittest.mock import Mock,patch
        from threading import Event
        desktop=Mock()
        desktop.win.FindWindow.return_value=100
        desktop.win.GetAncestor.return_value=999
        desktop.target.return_value=(10,20)
        with patch.dict('sys.modules',win32process=Mock()),patch('uia_read.shell_button') as invoke:
            self.assertIsNone(drafts.shell_button_role((10,20),(50,60),desktop,Event(),expected='start'))
            invoke.assert_not_called()


class TestSingleAutomationControl(unittest.TestCase):
    def test_slider_is_authoritative(self):
        import drafts
        self.assertEqual(drafts.saved_automation_level({'routine_auto':False,'automation_level':2}),2)
        self.assertEqual(drafts.saved_automation_level({'routine_auto':True,'automation_level':0}),0)
        self.assertEqual(drafts.saved_automation_level({'routine_auto':False}),0)
        self.assertEqual(drafts.saved_automation_level({}),2)

    def test_explicit_builtin_launch_has_narrow_scope(self):
        import drafts
        for scope in (('desktop',),('virtual-desktop',)):
            self.assertEqual(drafts.ordinary_local_launch('відкрий калькулятор',scope,2),'калькулятор')
            self.assertEqual(drafts.ordinary_local_launch('відкрий блокнот',scope,1),'блокнот')
            for goal in ('відкрий калькулятор і видали файл','не відкрий калькулятор','як відкрити калькулятор?','відкрий cmd'):
                self.assertIsNone(drafts.ordinary_local_launch(goal,scope,2),goal)
        self.assertIsNone(drafts.ordinary_local_launch('відкрий калькулятор',('window',1,2,3),2))
        self.assertIsNone(drafts.ordinary_local_launch('відкрий калькулятор',('desktop',),0))


class TestOrdinaryNavigationWithoutPrompts(unittest.TestCase):
    def test_public_destination_uses_fixed_launch(self):
        import drafts
        for scope in (('desktop',),('virtual-desktop',)):
            self.assertEqual(drafts.ordinary_local_launch('Відкрий Google',scope,2),'google')
            self.assertIsNone(drafts.ordinary_local_launch('як відкрити Google?',scope,2))
            self.assertIsNone(drafts.ordinary_local_launch('відкрий https://example.com',scope,2))
        self.assertIsNone(drafts.ordinary_local_launch('Відкрий Google',('desktop',),0))

    def test_named_search_not_arbitrary_open(self):
        import drafts
        self.assertEqual(drafts.ordinary_file_search('знайди файл photo.png',('virtual-desktop',),2),'photo.png')
        self.assertIsNone(drafts.ordinary_file_search('знайди файл script.ps1',('virtual-desktop',),2))
        self.assertIsNone(drafts.ordinary_file_search('знайди файл photo.png',('window',1,2,3),2))
        self.assertTrue(drafts.ambiguous_desktop_files('Відкрий два файла з робочого столу'))
        self.assertFalse(drafts.ambiguous_desktop_files('Відкрий файл photo.png'))


class TestApprovalHotkey(unittest.TestCase):
    def test_f9_requires_pending_and_new_press(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(hotkeys=set(),pending=None,authorizing=False,realtime_audio=None,
                           confirm=Mock(),listen=Mock(),abort=Mock())
        def keys(*down):Freefall.poll_hotkeys(ui,lambda key:0x8000 if key in down else 0)
        keys(120)
        ui.confirm.assert_not_called()
        ui.pending=object()
        keys(120)
        ui.confirm.assert_not_called()
        keys()
        keys(120)
        ui.confirm.assert_called_once_with()
        ui.pending=object()
        keys(120)
        ui.confirm.assert_called_once_with()
        keys()
        keys(120)
        self.assertEqual(ui.confirm.call_count,2)

    def test_escape_priority_and_modal_block(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(hotkeys=set(),pending=object(),authorizing=True,realtime_audio=None,
                           confirm=Mock(),listen=Mock(),abort=Mock())
        def keys(*down):Freefall.poll_hotkeys(ui,lambda key:0x8000 if key in down else 0)
        keys(120)
        ui.confirm.assert_not_called()
        ui.authorizing=False
        keys()
        keys(27,120)
        ui.abort.assert_called_once_with()
        ui.confirm.assert_not_called()
        keys(120)
        ui.confirm.assert_not_called()
        keys()
        keys(119)
        ui.listen.assert_called_once_with()


class TestFileClarification(unittest.TestCase):
    def test_reply_preserves_original_goal_and_count(self):
        import drafts
        goal='Відкрий два файла з робочого столу'
        for reply in ('.txt','текстові','любі','будь-які','локал.txt','локал'):
            result=drafts.clarified_file_goal(goal,reply)
            self.assertTrue(result.startswith(goal),reply)
            self.assertIn('Уточнення користувача:',result)
        self.assertIn('.txt',drafts.clarified_file_goal(goal,'.txt'))
        for reply in ('відкрий Google','як відкрити калькулятор?','не відкривай','script.ps1','C:\\Windows\\a.txt','так'):
            self.assertIsNone(drafts.clarified_file_goal(goal,reply),reply)

    def test_text_and_voice_use_same_continuation(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        import time
        goal='Відкрий два файла з робочого столу'
        for spoken,reply in ((False,'.txt'),(True,'любі')):
            ui=SimpleNamespace(file_question=(goal,('virtual-desktop',),time.monotonic()+30),
                scope=lambda:('virtual-desktop',),busy=False,observing=False,agent=None,pending=None,
                repeat_action=None,replacement=None,retired=[],idea_recording=False,semantic_job=None,
                semantic_waiting=None,command=Mock(),listener_note=Mock(),t=lambda uk,ru:uk)
            Freefall.dispatch_live(ui,reply,spoken=spoken)
            ui.command.assert_called_once()
            self.assertTrue(ui.command.call_args.args[0].startswith(goal))
            self.assertEqual(ui.command.call_args.kwargs['semantic'],'visual_review')
            self.assertIsNone(ui.file_question)

    def test_old_context_cannot_resume_in_another_scope(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        import time
        goal='Відкрий два файла з робочого столу'
        for scope,deadline in ((('window',1,2,3),time.monotonic()+30),(('virtual-desktop',),time.monotonic()-1)):
            ui=SimpleNamespace(file_question=(goal,('virtual-desktop',),deadline),
                scope=lambda:scope,command=Mock())
            self.assertFalse(Freefall.continue_file_question(ui,'.txt',False))
            self.assertIsNone(ui.file_question)
            ui.command.assert_not_called()


class TestVolumeAndDeferredApproval(unittest.TestCase):
    def test_direct_relative_volume_only(self):
        import control
        for phrase,value in [('зменши звук на 10%',-10),('збільши гучність на 5%',5),('уменьши громкость на 10%',-10)]:
            self.assertEqual(control.volume_request(phrase),value,phrase)
        for phrase in ('як зменшити звук?','не зменши звук','зменши звук на 101%','зменши звук і відкрий Google'):
            self.assertIsNone(control.volume_request(phrase),phrase)

    def test_volume_dispatch_bypasses_visual_model(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        ui=SimpleNamespace(busy=False,observing=False,agent=None,pending=None,repeat_action=None,replacement=None,retired=[],
            idea_recording=False,risk_slider=Mock(),scope=lambda:('virtual-desktop',),repeat_mode=Mock(),engine=Mock(),command=Mock())
        ui.risk_slider.value.return_value=2
        ui.repeat_mode.isChecked.return_value=False
        ui.engine.currentIndex.return_value=0
        Freefall.dispatch_live(ui,'зменши звук на 10%')
        ui.command.assert_called_once_with('зменши звук на 10%',semantic='volume')

    def test_deferred_confirmation_is_bound_to_pending_step(self):
        from app import Freefall
        from types import SimpleNamespace
        from unittest.mock import Mock
        import time
        p=(time.monotonic()+25,(1,2),(3,4),'task','click')
        ui=SimpleNamespace(pending=p,voice_speaking=True,approve=Mock(),listener_note=Mock(),
            t=lambda uk,ru:uk,authorizing=False,realtime_audio=None,confirm=Mock())
        Freefall.confirm(ui)
        self.assertIs(ui.deferred_approval,p)
        Freefall.tick_deferred_approval(ui)
        ui.confirm.assert_not_called()
        ui.voice_speaking=False
        Freefall.tick_deferred_approval(ui)
        ui.confirm.assert_called_once_with()
        self.assertIsNone(ui.deferred_approval)
        ui.confirm.reset_mock()
        ui.deferred_approval=p
        ui.pending=(time.monotonic()+25,(2,2),(3,4),'task','click')
        Freefall.tick_deferred_approval(ui)
        ui.confirm.assert_not_called()
