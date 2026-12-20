"""Exercise the local model against a disposable Qt window. No system input."""
import argparse
import io
import json
import threading
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
import brain

CASES = {
    'Save': ['Збережи документ','Сохрани мой текст','Keep these edits','Запиши зміни','Сохрани пожалуйста','Save the current draft'],
    'Refresh': ['Онови сторінку','Обнови вкладку','Reload this page','Покажи свіжу версію','Перезагрузи страницу','Fetch the page again'],
    'Open': ['Відкрий файл','Открой документ','Open this item','Хочу побачити файл','Открой выбранный файл','Load the selected file'],
    'Switch': ['Перейди в інше вікно','Переключи окно','Switch windows','Покажи інше вікно','Смени активное окно','Change to the other window'],
}

def run():
    parser=argparse.ArgumentParser()
    parser.add_argument('--server',type=Path)
    parser.add_argument('--home',type=Path,default=brain.HOME)
    args=parser.parse_args()
    brain.HOME=args.home.resolve()
    if args.server:
        brain.acceleration.qwen_candidates=lambda *unused:[('CPU',args.server.resolve(),'0')]
    app=QApplication([])
    panel=QWidget()
    panel.resize(456,120)
    buttons=[]
    events=[]
    for label in CASES:
        button=QPushButton(label,panel)
        button.clicked.connect(lambda checked=False, label=label:events.append(label))
        buttons.append(button)
    panel.show()
    model=brain.Brain()
    token=threading.Event()
    try:
        model.start(token)
        for row in range(6):
            for i,(label,phrases) in enumerate(CASES.items()):
                for j,button in enumerate(buttons):
                    button.setGeometry(8+110*((j+row+i)%4),35,106,46)
                app.processEvents()
                pic=panel.grab().toImage().convertToFormat(__import__('PySide6.QtGui',fromlist=['QImage']).QImage.Format.Format_RGB888)
                raw=Image.frombytes('RGB',(pic.width(),pic.height()),bytes(pic.bits()),'raw','RGB',pic.bytesPerLine())
                encoded=io.BytesIO()
                raw.save(encoded,format='JPEG',quality=95)
                started=time.monotonic()
                events.clear()
                reply=model.visual_step(phrases[row],'uk',encoded.getvalue(),(False,False,False,False),'','','',token)
                try:
                    action=json.loads(reply)
                    if action.get('action') in ('click','double'):
                        x,y=action['point']
                        from PySide6.QtCore import QPoint
                        pos=QPoint(round(x*(panel.width()-1)/1000),round(y*(panel.height()-1)/1000))
                        widget=panel.childAt(pos)
                        if isinstance(widget,QPushButton):
                            QTest.mouseClick(widget,Qt.MouseButton.LeftButton,pos=widget.mapFrom(panel,pos))
                except (KeyError,ValueError,TypeError):pass
                print(json.dumps(dict(goal=phrases[row],expected=label,clicked=list(events),success=events==[label],seconds=round(time.monotonic()-started,2)),ensure_ascii=False),flush=True)
    finally:model.stop()

if __name__=='__main__':run()
