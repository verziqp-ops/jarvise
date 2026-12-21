"""Read public Google search snippets in a separate Edge context."""
from urllib.parse import urlencode
from context_memory import SENSITIVE

def lookup(query,cancel):
    from playwright.sync_api import sync_playwright
    if not isinstance(query,str) or not 3<=len(query)<=140 or SENSITIVE.search(query):
        return 'Search query unavailable.'
    if cancel.is_set():raise InterruptedError
    with sync_playwright() as api:
        browser=api.chromium.launch(channel='msedge',headless=True)
        try:
            page=browser.new_page()
            page.goto('https://www.google.com/search?'+urlencode({'q':query}),wait_until='domcontentloaded',timeout=15000)
            if cancel.is_set():raise InterruptedError
            results=page.locator('#search')
            if not results.count():return 'No accessible search results.'
            return results.inner_text(timeout=3000)[:2200]
        finally:browser.close()
