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
        ui=SimpleNamespace(pending=object(),approve=Mock(),reject=Mock(),cursor=Mock(),bound=object())
        Freefall.clear_pending(ui)
        self.assertIsNone(ui.pending)
        ui.cursor.hide.assert_not_called()
        Freefall.clear_pending(ui,hide_cursor=True)
        ui.cursor.hide.assert_called_once()
