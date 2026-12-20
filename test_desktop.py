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

    def test_point(self):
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
        from PySide6.QtWidgets import QApplication,QPushButton
        app=QApplication.instance() or QApplication([])
        target=QPushButton('Background')
        other=QPushButton('Foreground')
        clicks=[]
        target.clicked.connect(lambda:clicks.append(1))
        other.clicked.connect(lambda:clicks.append(2))
        for i,button in enumerate([target,other]):
            button.setGeometry(40+i*300,80,180,80)
            button.show()
        other.activateWindow()
        app.processEvents()
        h=int(target.winId())
        tid,pid=win32process.GetWindowThreadProcessId(h)
        b=Bound((h,pid,tid))
        prev=w.GetCursorPos(),w.GetForegroundWindow()
        b.mouse('click',1)
        for _ in range(8):
            app.processEvents()
            time.sleep(.02)
        self.assertEqual(clicks,[1])
        self.assertEqual(prev,(w.GetCursorPos(),w.GetForegroundWindow()))
        target.hide()
        with self.assertRaises(ValueError): b.mouse('click',1)
        other.close()
