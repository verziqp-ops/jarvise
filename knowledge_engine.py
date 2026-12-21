"""Opt-in, bounded public reference lookup. Never sends screenshots or memory."""
import re
import os
import tempfile
import time
import threading
from collections import OrderedDict
from urllib.parse import urlencode,urlsplit
from context_memory import SENSITIVE

TTL=6*3600
MAX_CACHE=64
MAX_LOOKUPS=3
COOLDOWN=20
CACHE=OrderedDict()
LOCK=threading.Lock()
GENERIC=set('how to fix help guide wiki tutorial documentation docs error solution troubleshooting settings menu controls shortcut official what is where find usage windows game app software як що де знайти інструкція допомога налаштування помилка рішення гайд вікі как что где найти инструкция настройки ошибка решение'.split())
HOSTS=('wiki.gg','minecraft.wiki','fandom.com','game8.co','ign.com','support.microsoft.com','learn.microsoft.com','support.google.com','support.mozilla.org','docs.python.org','code.visualstudio.com','help.steampowered.com','docs.blender.org','support.apple.com')
def words(text):
    return set(re.findall(r'[^\W_]+',text.casefold()))

def public_query(query,goal):
    if not isinstance(query,str) or not isinstance(goal,str):return None
    query=' '.join(query.split())
    if not 3<=len(query)<=140 or not query.isprintable() or SENSITIVE.search(query) or SENSITIVE.search(goal):return None
    if re.search(r'[@/\\:]|(?:\d[\s.-]?){7,}|https?|\b(?:localhost|ip address)\b',query,re.I):return None
    q=words(query)
    g=words(goal)
    # Only public topic words supplied in the current user goal plus generic
    # search vocabulary. Reject model inventions and text taken from the screen.
    if not q or not q<=g|GENERIC or not q&g-GENERIC:return None
    return query

def cached(query,now):
    with LOCK:
        key=query.casefold()
        item=CACHE.get(key)
        if not item:return None
        stamp,body=item
        if now-stamp>=(TTL if body else 300):
            del CACHE[key]
            return None
        CACHE.move_to_end(key)
        return body

def remember(query,body,now):
    with LOCK:
        CACHE[query.casefold()]=(now,body)
        CACHE.move_to_end(query.casefold())
        while len(CACHE)>MAX_CACHE:CACHE.popitem(last=False)

def clear_cache():
    with LOCK:CACHE.clear()

def allowed_article(url):
    try:
        u=urlsplit(url)
        return u.scheme=='https' and u.username is None and u.password is None and u.port in (None,443) and any(u.hostname==h or (u.hostname or '').endswith('.'+h) for h in HOSTS)
    except ValueError:return False

def fetch_public(query,cancel):
    from playwright.sync_api import sync_playwright
    from brain import HOME
    if cancel.is_set():raise InterruptedError
    scratch=HOME/'Memory'/'WebScratch'
    scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch,prefix='reference-') as profile,sync_playwright() as api:
        context=api.chromium.launch_persistent_context(profile,channel='msedge',headless=True,accept_downloads=False,service_workers='block',downloads_path=profile,env={**os.environ,'TEMP':profile,'TMP':profile})
        try:
            page=context.pages[0] if context.pages else context.new_page()
            for engine,selector in [('https://www.google.com/search?','#search'),('https://www.bing.com/search?','#b_results')]:
                if cancel.is_set():raise InterruptedError
                try:
                    # No account, no cookies from the user's browser, no remote
                    # automation outside the public reference context.
                    page.goto(engine+urlencode({'q':query}),wait_until='domcontentloaded',timeout=8000)
                    result=page.locator(selector).first
                    if not result.count():continue
                    snippets=result.inner_text(timeout=1500).strip()[:1400]
                    if not snippets:continue
                    hrefs=result.locator('a').evaluate_all('(links) => links.slice(0,35).map(a => a.href)')
                    links=list(dict.fromkeys(h for h in hrefs if allowed_article(h)))[:2]
                    parts=[engine+urlencode({'q':query}),snippets]
                    for href in links:
                        if cancel.is_set():raise InterruptedError
                        article=context.new_page()
                        try:
                            article.route('**/*',lambda r:r.continue_() if allowed_article(r.request.url) and r.request.resource_type=='document' else r.abort())
                            article.goto(href,wait_until='domcontentloaded',timeout=5000)
                            section=article.locator('main,article,#mw-content-text').first
                            if section.count():
                                excerpt=section.inner_text(timeout=1200).strip()
                                if excerpt:parts.extend([href,excerpt[:1000]])
                        except Exception:pass
                        finally:article.close()
                    return '\n'.join(parts)[:3600]
                except InterruptedError:raise
                except Exception:continue
            return ''
        finally:context.close()

class KnowledgeBudget:
    def __init__(self):
        self.attempted=set()
        self.last_network=None
        self.network_count=0

    def lookup(self,query,goal,cancel,fetch=fetch_public,clock=time.monotonic):
        if cancel.is_set():raise InterruptedError
        query=public_query(query,goal)
        if not query:return 'Public reference unavailable: give the public app/game name and topic.'
        key=query.casefold()
        if key in self.attempted or len(self.attempted)>=MAX_LOOKUPS:return 'Reference already checked or task budget exhausted.'
        self.attempted.add(key)
        now=clock()
        hit=cached(query,now)
        if hit is not None:return hit or 'Previously unavailable reference.'
        if self.network_count>=MAX_LOOKUPS or (self.last_network is not None and now-self.last_network<COOLDOWN):
            return 'Reference cooldown: use current evidence or explain the blocker.'
        self.network_count+=1
        self.last_network=now
        try:body=fetch(query,cancel)
        except InterruptedError:raise
        except Exception:body=''
        if cancel.is_set():raise InterruptedError
        remember(query,body[:3600] if body else '',clock())
        return body[:3600] if body else 'Public reference unavailable.'
