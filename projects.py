"""Local, user-saved snapshots. Raw audio and chat history are never inputs."""
import json
import sqlite3
from contextlib import closing
from context_memory import SENSITIVE
from idea_session import valid
from drafts import valid as draft_ok

class Projects:
    def __init__(self,path):
        self.path=path
        with closing(sqlite3.connect(path)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS revisions(id INTEGER PRIMARY KEY, name TEXT NOT NULL, ideas TEXT NOT NULL, draft TEXT NOT NULL, saved TEXT DEFAULT CURRENT_TIMESTAMP)')

    def save(self,name,rows,draft):
        name=name.strip()
        if not name or len(name)>80 or not name.isprintable() or SENSITIVE.search(name):
            raise ValueError('name')
        if not valid(rows) or not (rows or draft) or draft and (not draft_ok(draft) or SENSITIVE.search(draft)):
            raise ValueError('content')
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('INSERT INTO revisions(name,ideas,draft) VALUES(?,?,?)',(name,json.dumps(rows,ensure_ascii=False),draft))

    def find(self,query):
        term=query.strip().casefold()
        with closing(sqlite3.connect(self.path)) as db:
            for key,name,ideas,draft,stamp in db.execute('SELECT * FROM revisions ORDER BY id DESC'):
                if term in (name+' '+ideas+' '+draft).casefold():
                    rows=json.loads(ideas)
                    if not valid(rows) or draft and not draft_ok(draft):raise ValueError('content')
                    yield key,name,rows,draft,stamp

    def delete(self,key):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('DELETE FROM revisions WHERE id=?',(key,))

def export(root,record,markdown):
    key,name,rows,draft,_=record
    folder=root/'Exports'
    folder.mkdir(exist_ok=True)
    text=('# ' if markdown else '')+name+'\n\n'
    text+='\n'.join(f'{i}. {row}' for i,row in enumerate(rows,1))+'\n\n'+draft
    ext='md' if markdown else 'txt'
    for i in range(10000):
        path=folder/f'Jarvis-{key}-{i}.{ext}'
        try:
            with path.open('x',encoding='utf-8-sig') as file:file.write(text)
            return path
        except FileExistsError:continue
    raise OSError('exports full')

def manage(ui,root):
    from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLineEdit,QListWidget,
        QPushButton,QMessageBox,QInputDialog,QTextEdit,QLabel)
    t=ui.t
    db=Projects(root/'projects.sqlite')
    dialog=QDialog(ui)
    dialog.setWindowTitle(t('Історія проєктів','История проектов'))
    dialog.resize(480,490)
    layout=QVBoxLayout(dialog)
    query=QLineEdit()
    query.setPlaceholderText(t('Пошук за назвою або текстом','Поиск по имени или тексту'))
    versions=QListWidget()
    preview=QTextEdit()
    preview.setReadOnly(True)
    status=QLabel()
    status.setWordWrap(True)
    for widget in (query,versions,preview,status):layout.addWidget(widget)
    records=[]
    def refresh():
        versions.clear()
        records[:]=db.find(query.text())
        for key,name,_,_,stamp in records:versions.addItem(f'{name} · {stamp} UTC · #{key}')
        versions.setCurrentRow(0)
    def show(index):
        if index<0:
            preview.clear()
            return
        _,_,rows,draft,_=records[index]
        preview.setPlainText('\n'.join(rows)+'\n\n'+draft)
    def perform(action):
        index=versions.currentRow()
        record=records[index] if index>=0 else None
        if action=='save':
            name,ok=QInputDialog.getText(dialog,'Jarvis',t('Назва проєкту','Название проекта'))
            if not ok:return
            db.save(name,ui.ideas.rows,ui.local_draft)
            query.clear()
            refresh()
        elif action=='new' or (action=='load' and record):
            if QMessageBox.question(dialog,'Jarvis',t('Замінити поточні ідеї й чернетку?','Заменить текущие идеи и черновик?'),
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
            rows,draft=([], '') if action=='new' else record[2:4]
            ui.ideas.replace(rows)
            ui.idea_prompt=''
            ui.set_draft(draft)
            ui.idea_labels()
            dialog.accept()
        elif action=='delete' and record:
            if QMessageBox.question(dialog,'Jarvis',t('Видалити цю версію?','Удалить эту версию?'),
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
                db.delete(record[0])
                refresh()
        elif record:status.setText(str(export(root,record,action=='md')))
    def guarded(fn,*args):
        try:fn(*args)
        except (ValueError,OSError,sqlite3.Error):
            status.setText(t('Перевір назву, вміст і доступ до диска E.','Проверь название, содержимое и доступ к диску E.'))
    for group in [[('save',t('Зберегти поточне','Сохранить текущее')),('new',t('Нова сесія','Новая сессия')),('load',t('Відкрити','Открыть'))],
                  [('txt','TXT'),('md','Markdown'),('delete',t('Видалити версію','Удалить версию'))]]:
        row=QHBoxLayout()
        for key,label in group:
            button=QPushButton(label)
            button.clicked.connect(lambda checked=False,k=key:guarded(perform,k))
            row.addWidget(button)
        layout.addLayout(row)
    query.textChanged.connect(lambda _:guarded(refresh))
    versions.currentRowChanged.connect(show)
    refresh()
    dialog.exec()
