from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, QPropertyAnimation, QEasingCurve, QPoint
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QFont, QGuiApplication
from grounding import physical_to_logical
from PySide6.QtWidgets import QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit, QComboBox, QStackedWidget, QScrollArea, QSlider
import math
import os

STYLE = """
QWidget {color:#302821;font-family:"Segoe UI", "DejaVu Sans";font-size:14px;}
QFrame#shell {background:#fff9ef;border:1px solid #e7dccc;border-radius:26px;}
QLabel#brand {font-size:23px;font-weight:700;letter-spacing:-1px;}
QLabel#head {font-size:25px;font-weight:650;letter-spacing:-.7px;}
QLabel#label {font-size:11px;font-weight:650;color:#846f60;letter-spacing:1px;}
QLabel#info {color:#806f61;font-size:13px;}
QLabel#reply {font-size:16px;}
QLabel#query {background:#f5eadb;border-radius:15px;padding:12px;color:#5d4c40;}
QPushButton {border:0;border-radius:12px;background:#f6ebdd;padding:9px 11px;font-weight:600;}
QPushButton:hover {background:#f0deca;}
QPushButton:pressed {background:#f8cfaf;}
QPushButton#primary {background:#fa6526;color:#201209;font-size:15px;padding:14px;border-radius:17px;}
QPushButton#primary:hover {background:#ff7c43;}
QPushButton#primary:checked {background:#342921;color:#fff7ed;}
QPushButton#mode:checked {background:#ffdcc4;color:#a73b08;border:1px solid #fb995f;}
QPushButton#send {background:#342921;color:#fff9f0;font-size:19px;}
QLineEdit,QComboBox {background:#fffdf8;border:1px solid #e5d7c5;border-radius:12px;padding:10px;selection-background-color:#f58043;}
QLineEdit:focus {border:1px solid #fe7939;}
QComboBox QAbstractItemView {background:#fff9ef;selection-background-color:#ffdcc4;selection-color:#302821;}
QScrollArea,QScrollArea > QWidget > QWidget {background:transparent;border:0;}
QScrollBar:vertical {background:transparent;width:5px;}
QScrollBar::handle:vertical {background:#e6d6c4;border-radius:2px;min-height:25px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
"""

class Pulse(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(92)
        self.phase=0
        self.active=False
        self.level=0
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)

    def tick(self):
        self.phase+=.18
        self.update()

    def live(self,on):
        self.active=on
        if on:
            self.timer.start(55)
        else:
            self.timer.stop()
            self.phase=0
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for i in range(-26,27):
            x=self.width()/2+i*(self.width()-10)/52
            a=math.exp(-i*i/185)
            h=1.4+a*(.4+.6*math.cos(i*.38+self.phase)**2)*(14+10*math.sin(i*.6+self.phase)+min(18,self.level*30) if self.active else 17+9*math.sin(i*.6))
            p.setPen(QPen(QColor('#f86422' if abs(i)<14 else '#f8b184'),3,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(QPointF(x,46-h),QPointF(x,46+h))

class Logo(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(34,34)
    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#fa6526'))
        p.drawRoundedRect(QRectF(0,0,34,34),11,11)
        p.setBrush(QColor('#fff9ef'))
        p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in [(6,8),(28,8),(25,14),(16,14),(23,18),(20,23),(14,19),(10,28)]]))

class Pointer(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(95,57)
        self.slide=QPropertyAnimation(self,b'pos',self)
        self.slide.setEasingCurve(QEasingCurve.InOutCubic)
        self.goal=None
    def place(self,pos):
        screen=self.screen()
        logical=None
        if os.name=='nt':
            try:
                import win32api
                info=win32api.GetMonitorInfo(win32api.MonitorFromPoint(tuple(pos),2))
                device=info['Device'].casefold()
                target=next((s for s in QGuiApplication.screens() if s.name().casefold()==device),None)
                if target is None and len(QGuiApplication.screens())==1:target=QGuiApplication.primaryScreen()
                if target is not None:
                    rect=target.geometry()
                    logical=physical_to_logical(pos,info['Monitor'],(rect.x(),rect.y(),rect.width(),rect.height()))
            except (OSError,ValueError,KeyError,ImportError):pass
            except Exception:pass
        if logical is None:
            scale=screen.devicePixelRatio()
            rect=screen.geometry()
            logical=(round(rect.x()+(pos[0]-rect.x())/scale),round(rect.y()+(pos[1]-rect.y())/scale))
        dest=QPoint(logical[0]-3,logical[1]-3)
        if self.goal==dest and self.isVisible():return
        self.slide.stop()
        if self.goal is None:
            self.move(self.screen().availableGeometry().center())
        self.goal=dest
        self.slide.setStartValue(self.pos())
        self.slide.setEndValue(dest)
        self.slide.setDuration(min(520,130+int((dest-self.pos()).manhattanLength()*.24)))
        self.show()
        self.slide.start()
    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor('#f95c15'))
        p.setPen(QPen(QColor('white'),2))
        p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in [(3,3),(28,16),(17,18),(11,28)]]))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(18,25,70,24),10,10)
        p.setPen(QColor('#ffffff'))
        p.setFont(QFont("Segoe UI",9,QFont.Bold))
        p.drawText(QRectF(18,25,70,24),Qt.AlignCenter,'Freefall')

def row(*items):
    layout=QHBoxLayout()
    layout.setSpacing(8)
    for w in items:
        if w is None: layout.addStretch()
        else: layout.addWidget(w)
    return layout

def label(kind='',text=''):
    w=QLabel(text)
    w.setObjectName(kind)
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(True)
    return w

def button(text='',kind=''):
    w=QPushButton(text)
    w.setObjectName(kind)
    w.setCursor(Qt.PointingHandCursor)
    return w

class Panel(QWidget):
    def __init__(self):
        super().__init__(None,Qt.Window|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.setWindowTitle('Freefall')
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(STYLE)
        self.setFixedWidth(374)
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        shell=QFrame()
        shell.setObjectName('shell')
        outer.addWidget(shell)
        box=QVBoxLayout(shell)
        box.setContentsMargins(22,21,22,21)
        box.setSpacing(14)
        self.logo=Logo()
        self.settings=button('⚙')
        self.mini=button('—')
        self.quit=button('×')
        for b in (self.settings,self.mini,self.quit):
            b.setFixedSize(34,34)
            b.setStyleSheet('font-size:18px;padding:0')
        title=label('brand','Freefall')
        title.setWordWrap(False)
        box.addLayout(row(self.logo,title,None,self.settings,self.mini,self.quit))
        self.status=label('label')
        box.addWidget(self.status)
        self.pages=QStackedWidget()
        box.addWidget(self.pages,1)
        for attr in ['home','prefs']:
            pane=QWidget()
            area=QScrollArea()
            area.setWidgetResizable(True)
            area.setWidget(pane)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.pages.addWidget(area)
            col=QVBoxLayout(pane)
            col.setSpacing(12)
            col.setContentsMargins(0,0,6,0)
            setattr(self,attr,col)
        self.pulse=Pulse()
        self.head=label('head')
        self.query=label('query')
        self.query.hide()
        self.edit=button()
        self.edit.hide()
        self.reply=label('reply')
        self.reply.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.plan_unknown=button('Plan on screen')
        self.plan_unknown.hide()
        self.approve=button()
        self.reject=button()
        self.approve.hide()
        self.reject.hide()
        for w in (self.pulse,self.head,self.query,self.edit,self.reply,self.plan_unknown): self.home.addWidget(w)
        self.home.addLayout(row(self.approve,self.reject))
        self.draft_edit=button('Draft')
        self.draft_copy=button('Copy')
        self.draft_save=button('Save idea')
        self.draft_open=button('Saved ideas')
        for w in (self.draft_edit,self.draft_copy,self.draft_save):w.hide()
        self.home.addLayout(row(self.draft_edit,self.draft_copy,self.draft_save))
        self.home.addStretch()
        self.hint=label('info')
        self.home.addWidget(self.hint)
        self.mode_state=label('info')
        self.voice_time=label('info')
        self.home.addWidget(self.mode_state)
        self.home.addWidget(self.voice_time)
        self.plan_time=label('info')
        self.home.addWidget(self.plan_time)
        self.voice_raw=label('info')
        self.voice_raw.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.home.addWidget(self.voice_raw)
        self.engine=QComboBox()
        self.engine.addItems(['Freefall','Guide','Dry run','Background'])
        self.home.addWidget(self.engine)
        self.visual_tasks=button('AI cursor','mode')
        self.visual_tasks.setCheckable(True)
        self.visual_note=label('info')
        self.home.addWidget(self.visual_tasks)
        self.home.addWidget(self.visual_note)
        self.routine_mode=button('Routine automation','mode')
        self.routine_mode.setCheckable(True)
        self.home.addWidget(self.routine_mode)
        self.risk_note=label('info')
        self.risk_slider=QSlider(Qt.Horizontal)
        self.risk_slider.setRange(0,2)
        self.risk_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.risk_slider.setTickInterval(1)
        self.risk_slider.setAccessibleName('Automation level')
        self.home.addWidget(self.risk_note)
        self.home.addWidget(self.risk_slider)
        self.realtime_mode=button('Realtime Live · Gemini (online)','mode')
        self.home.addWidget(self.realtime_mode)
        self.live_mode=button('LIVE','mode')
        self.screen_mode=button('LIVE screen','mode')
        self.repeat_mode=button('Repeat','mode')
        for b in (self.live_mode,self.screen_mode,self.repeat_mode):
            b.setCheckable(True)
            self.home.addWidget(b)
        self.partial_note=label('info')
        self.screen_note=label('info')
        self.listener_note=label('info')
        self.home.addWidget(self.partial_note)
        self.home.addWidget(self.screen_note)
        self.home.addWidget(self.listener_note)
        self.stop_live=button('СТОП · Esc')
        self.stop_live.setStyleSheet('background:#342921;color:#fff9f0;')
        self.stop_live.hide()
        self.home.addWidget(self.stop_live)
        self.line=QLineEdit()
        self.line.setMaxLength(1200)
        self.send=button('↑','send')
        self.send.setFixedSize(42,42)
        self.composer_title=label('label','ТЕКСТОВА КОМАНДА · ENTER')
        self.idea_toggle=button('Record ideas','mode')
        self.idea_status=label('info')
        self.idea_review=button('Review ideas')
        self.idea_make=button('Make prompt')
        self.idea_share=button('Ideas → ChatGPT')
        self.prompt_share=button('Prompt → ChatGPT')
        box.addLayout(row(self.idea_toggle,self.idea_status))
        self.home.addLayout(row(self.idea_review,self.idea_make))
        self.home.addLayout(row(self.idea_share,self.prompt_share))
        box.addWidget(self.composer_title)
        box.addLayout(row(self.line,self.send))
        self.language=QComboBox()
        self.language.addItems(['Українська','Русский'])
        self.detect=button('','mode')
        self.detect.setCheckable(True)
        self.device=QComboBox()
        self.langtitle=label('label')
        self.mictitle=label('label')
        self.modetitle=label('label')
        self.maintip=label('info')
        self.mainmode=button('','mode')
        self.extra=button('','mode')
        for b in (self.mainmode,self.extra): b.setCheckable(True)
        for w in (self.langtitle,self.language,self.detect,self.mictitle,self.device,self.modetitle): self.prefs.addWidget(w)
        self.setup_help=label('info')
        self.prefs.addWidget(self.setup_help)
        self.prefs.addLayout(row(self.mainmode,self.extra))
        self.target=QComboBox()
        self.refresh=button('↻')
        self.target.setMinimumWidth(225)
        self.target.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.device.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.prefs.addLayout(row(self.target,self.refresh))
        self.prefs.addWidget(self.maintip)
        self.prefs.addWidget(label('label','WHISPER / QWEN3-VL'))
        self.qwen=QComboBox()
        self.qwen.addItem('Qwen3-VL 2B · 2.28 GB','2b')
        self.qwen.addItem('Qwen3-VL 4B · 2.95 GB','4b')
        self.prefs.addWidget(self.qwen)
        self.vision_assist=QComboBox()
        self.vision_assist.addItem('Vision · UIA + Qwen','off')
        self.vision_assist.addItem('Vision Fusion · Auto (local)','fusion')
        self.vision_assist.addItem('Vision · OmniParser (local :8000)','omni')
        self.vision_assist.addItem('Vision · DeskForge (local :8081)','desk')
        self.prefs.addWidget(self.vision_assist)
        self.knowledge_toggle=button('Online reference','mode')
        self.knowledge_toggle.setCheckable(True)
        self.prefs.addWidget(self.knowledge_toggle)
        self.system_toggle=button('System overview','mode')
        self.system_toggle.setCheckable(True)
        self.prefs.addWidget(self.system_toggle)
        self.system_inspect=button('Process inventory')
        self.prefs.addWidget(self.system_inspect)
        self.modelnote=label('info')
        self.download=button()
        self.prefs.addWidget(self.modelnote)
        self.prefs.addWidget(self.download)
        self.turbo=button('','mode')
        self.turbo.setCheckable(True)
        self.prefs.addWidget(self.turbo)
        self.voice_review=button('Voice review','mode')
        self.voice_review.setCheckable(True)
        self.terms_button=button()
        self.prefs.addWidget(self.terms_button)
        self.speech_test=button()
        self.prefs.addWidget(self.speech_test)
        self.voice_review_note=label('info')
        self.prefs.addWidget(self.voice_review)
        self.prefs.addWidget(self.voice_review_note)
        self.gpu=QComboBox()
        self.gpu.addItem('Auto · GPU / CPU','auto')
        self.gpu.addItem('CPU','cpu')
        self.gpu_note=label('info','Qwen: idle · Whisper: CPU')
        self.cuda_download=button('Whisper CUDA')
        self.prefs.addWidget(self.gpu)
        self.prefs.addWidget(self.gpu_note)
        self.prefs.addWidget(self.cuda_download)
        self.memory_toggle=button('Memory','mode')
        self.memory_toggle.setCheckable(True)
        self.memory_edit=button('Notes')
        self.memory_history=button('Task history','mode')
        self.memory_history.setCheckable(True)
        self.memory_inspect=button('Task journal')
        self.memory_auto=button('Learn preferences','mode')
        self.memory_auto.setCheckable(True)
        self.memory_prefs=button('Preferences')
        self.memory_dream=button('Dreaming','mode')
        self.memory_dream.setCheckable(True)
        self.projects_button=button()
        self.prefs.addWidget(self.projects_button)
        self.workspace_button=button()
        self.prefs.addWidget(self.workspace_button)
        self.memory_clear=button('Clear memory')
        self.memory_note=label('info')
        for w in (self.memory_toggle,self.memory_note,self.memory_edit,self.memory_history,self.memory_inspect,self.memory_auto,self.memory_prefs,self.memory_dream,self.memory_clear,self.draft_open):self.prefs.addWidget(w)
        self.prefs.addWidget(label('label','GEMINI · ONLINE'))
        self.key_note=label('info')
        self.key_button=button('Gemini API key')
        self.key_forget=button('Forget key')
        for w in (self.key_note,self.key_button,self.key_forget):self.prefs.addWidget(w)
        self.prefs.addWidget(label('label','JARVIS · UPDATES'))
        self.version_note=label('info')
        self.update_note=label('info')
        self.update_check=button('Check updates')
        self.update_open=button('Open release')
        self.update_open.hide()
        for w in (self.version_note,self.update_note,self.update_check,self.update_open):self.prefs.addWidget(w)
        self.prefs.addWidget(label('info',r'E:\Freefall   ·   Local'))
        self.prefs.addStretch()
        self.toggle=button('','primary')
        self.toggle.setCheckable(True)
        box.addWidget(self.toggle)
        self.foot=label('info')
        self.foot.setAlignment(Qt.AlignCenter)
        box.addWidget(self.foot)
        self.settings.clicked.connect(lambda:self.tab(1-self.pages.currentIndex()))
        self.mini.clicked.connect(self.showMinimized)
        self.quit.clicked.connect(self.close)
        g=self.screen().availableGeometry()
        self.resize(374,min(658,g.height()-30))
        self.move(g.right()-self.width()-16,g.bottom()-self.height()-14)

    def mousePressEvent(self,e):
        if e.position().y()<72 and e.button()==Qt.LeftButton:
            self.windowHandle().startSystemMove()

    def tab(self,n):
        self.pages.setCurrentIndex(n)
        self.settings.setText('‹' if n else '⚙')
