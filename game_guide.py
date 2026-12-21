"""Read public Google search snippets in a separate Edge context."""
from urllib.parse import urlencode, urlsplit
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
            snippets=results.inner_text(timeout=3000)[:1800]
            hrefs=results.locator('a:has(h3)').evaluate_all('(links) => links.slice(0, 8).map(a => a.href)')
            sites=('wiki.gg','minecraft.wiki','fandom.com','game8.co','ign.com')
            def guide_url(url):
                parsed=urlsplit(url)
                name=parsed.hostname or ''
                return parsed.scheme=='https' and any(name==site or name.endswith('.'+site) for site in sites)
            for href in hrefs:
                if cancel.is_set():raise InterruptedError
                if not guide_url(href):continue
                page.route('**/*',lambda route:route.continue_() if guide_url(route.request.url) and route.request.resource_type=='document' else route.abort())
                try:
                    page.goto(href,wait_until='domcontentloaded',timeout=7000)
                    article=page.locator('main,article,#mw-content-text').first
                    if article.count():
                        excerpt=article.inner_text(timeout=1800).strip()
                        if excerpt:return href+'\\n'+excerpt[:2000]+'\\n'+snippets[:500]
                except Exception:pass
                break
            return snippets
        finally:browser.close()
