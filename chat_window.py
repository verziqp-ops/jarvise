"""One visible Edge profile for reviewed ChatGPT drafts."""
import threading
import queue
from urllib.parse import urlsplit

class ChatWindow:
    def __init__(self, folder):
        self.folder=folder
        self.jobs=queue.Queue()
        self.thread=threading.Thread(target=self._run,daemon=True)
        self.thread.start()

    def call(self,command,text,cancel):
        result=queue.Queue(1)
        self.jobs.put((command,text,cancel,result))
        while not cancel.is_set():
            if not self.thread.is_alive():raise RuntimeError('Browser controller unavailable. Restart Freefall.')
            try:
                ok,value=result.get(timeout=.1)
                if ok:return value
                raise ValueError(value)
            except queue.Empty:pass
        raise InterruptedError

    def open_context(self,browser):
        return browser.chromium.launch_persistent_context(str(self.folder),channel='msedge',headless=False)

    def _run(self):
        from playwright.sync_api import sync_playwright
        context=None
        page=None
        pending=None
        with sync_playwright() as browser:
            while True:
                command,text,cancel,result=self.jobs.get()
                if command=='close':break
                try:
                    if cancel.is_set():raise InterruptedError
                    if page is None or page.is_closed():
                        if command=='send':raise ValueError('Open the draft again.')
                        if context:context.close()
                        context=self.open_context(browser)
                        page=context.pages[0]
                        page.goto('https://chatgpt.com/',wait_until='domcontentloaded',timeout=30000)
                        pending=None
                    page.bring_to_front()
                    url=page.url
                    if urlsplit(url).scheme!='https' or urlsplit(url).netloc!='chatgpt.com':
                        raise ValueError('Select the conversation on chatgpt.com.')
                    if command=='open':
                        result.put((True,'ChatGPT · вибери потрібний чат'))
                        continue
                    if command=='select':
                        link=page.get_by_role('link',name=text,exact=True)
                        if link.count()!=1 or not link.is_visible():raise ValueError('Select one visible conversation by its full title.')
                        href=link.get_attribute('href') or ''
                        import re
                        if not re.fullmatch(r'/c/[a-zA-Z0-9-]+',href):raise ValueError('Not a conversation link.')
                        link.click(timeout=2500)
                        page.wait_for_url('https://chatgpt.com'+href,timeout=5000)
                        pending=None
                        result.put((True,'ChatGPT · '+text))
                        continue
                    editor=page.locator('#prompt-textarea:visible')
                    if editor.count()!=1:raise ValueError('Select a chat and finish signing in.')
                    existing=editor.inner_text().strip()
                    if cancel.is_set():raise InterruptedError
                    if command=='read':
                        if not existing or pending!=(url,existing):raise ValueError('Select the unchanged prepared draft.')
                        result.put((True,(url,existing)))
                        continue
                    if command=='rewrite':
                        previous,text=text
                        if previous!=(url,existing) or previous!=pending:raise ValueError('Draft or chat changed.')
                    if command in ('fill','rewrite'):
                        if existing and pending!=(url,existing):raise ValueError('There is another draft in this chat.')
                        editor.fill(text,timeout=2500)
                        actual=editor.inner_text().strip()
                        if page.url!=url or actual!=text.strip():raise ValueError('Draft verification failed.')
                        pending=(url,actual)
                        status='Чернетка в чаті. Перевір текст.'
                    elif command=='send':
                        if pending!=(url,existing) or not existing:raise ValueError('Draft or chat changed.')
                        button=page.locator('button[data-testid="send-button"]:visible')
                        if button.count()!=1 or not button.is_enabled():raise ValueError('Send unavailable.')
                        if cancel.is_set():raise InterruptedError
                        pending=None
                        clicked=button.evaluate("""(button, [url, text]) => {
                            const field = document.querySelector('#prompt-textarea');
                            if(location.href !== url || !field || field.innerText.trim() !== text ||
                               button.disabled || !button.getClientRects().length) return false;
                            button.click();
                            return true;
                        }""",[url,existing])
                        if not clicked:raise ValueError('Chat or draft changed.')
                        status='Натиснуто кнопку надсилання.'
                    else:raise ValueError('Unknown request')
                    result.put((True,status))
                except Exception as exc:result.put((False,str(exc)[:200]))
            if context:context.close()
