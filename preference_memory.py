"""Typed local software preferences; no arbitrary speech or permissions."""
import sqlite3
from contextlib import closing

VALUES={
    'browser':('Chrome','Edge','Firefox','Brave','Opera','Vivaldi'),
    'editor':('Notepad','VS Code','Notepad++','Sublime Text'),
    'answer_language':('Ukrainian','Russian','English'),
    'answer_detail':('concise','balanced','detailed'),
    'theme':('dark','light','system'),
    'units':('metric','imperial'),
    'search_engine':('Google','Bing','DuckDuckGo','Brave Search'),
    'date_format':('DMY','MDY','YMD'),
}
LABELS={
    'browser':('Браузер','Браузер'),
    'editor':('Редактор','Редактор'),
    'answer_language':('Мова відповідей','Язык ответов'),
    'answer_detail':('Детальність відповідей','Подробность ответов'),
    'theme':('Тема','Тема'),
    'units':('Одиниці виміру','Единицы измерения'),
    'search_engine':('Пошуковик','Поисковик'),
    'date_format':('Формат дати','Формат даты'),
}

def parse_set(text):
    if not isinstance(text,str):raise ValueError('preference')
    key,sep,value=text.partition('=')
    if not sep or key not in VALUES or value not in VALUES[key]:raise ValueError('unsupported preference')
    return key,value

class Preferences:
    def __init__(self,path):
        self.path=path
        self.ephemeral={}

    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=1)
        try:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('CREATE TABLE IF NOT EXISTS preferences(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
            return db
        except BaseException:
            db.close()
            raise

    def all(self):
        if self.path is None:return dict(self.ephemeral)
        if not self.path.exists():return {}
        with closing(self.connect()) as db:
            return {key:value for key,value in db.execute('SELECT key,value FROM preferences ORDER BY key')
                    if key in VALUES and value in VALUES[key]}

    def set(self,key,value):
        parse_set(key+'='+value)
        if self.path is None:
            old=self.ephemeral.get(key)
            self.ephemeral[key]=value
            return old!=value
        with closing(self.connect()) as db,db:
            old=db.execute('SELECT value FROM preferences WHERE key=?',(key,)).fetchone()
            if old and old[0]==value:return False
            db.execute('INSERT INTO preferences(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,value))
            return True

    def forget(self,key):
        if key not in VALUES:raise ValueError('unsupported preference')
        if self.path is None:return self.ephemeral.pop(key,None) is not None
        if not self.path.exists():return False
        with closing(self.connect()) as db,db:
            return db.execute('DELETE FROM preferences WHERE key=?',(key,)).rowcount>0

    def clear(self):
        self.ephemeral.clear()
        if self.path is None or not self.path.exists():return
        with closing(self.connect()) as db:
            with db:db.execute('DELETE FROM preferences')
            db.execute('VACUUM')
