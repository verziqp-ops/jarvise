"""Low-cost, bounded perception helpers for a single real-time GUI agent."""
import asyncio
import time

async def read_perception(ui_read,focus,size,cancel):
    """Read independent read-only UI evidence in parallel.
    Neither result authorizes input; actual target is revalidated before posting.
    """
    async def ui():
        if not ui_read or cancel.is_set():return []
        try:return await asyncio.to_thread(ui_read,size,cancel)
        except Exception:return []
    async def focused():
        if not focus or cancel.is_set():return ''
        try:
            target,_=await asyncio.to_thread(focus)
            role=target[0] if isinstance(target,tuple) and target[0] in ('browser','search','explorer_search') else 'editor'
            return '\nVerified focus: '+role
        except Exception:return '\nNo verified text field. Focus a visible field before typing.'
    rows,hint=await asyncio.gather(ui(),focused())
    if cancel.is_set():raise InterruptedError
    return rows or [],hint

async def observe_result(capture,compare,before,point,cancel,verified_text=False,sleep=asyncio.sleep,clock=time.monotonic):
    """Readback-verified typing needs no visual polling delay.
    Other actions get bounded adaptive observation, never automatic retries.
    """
    if cancel.is_set():raise InterruptedError
    if verified_text:return 'text_readback_verified'
    started=clock()
    for offset in (.08,.20,.44,.72):
        await sleep(max(0,offset-(clock()-started)))
        if cancel.is_set():raise InterruptedError
        after=capture()
        evidence=compare(before,after,point)
        if evidence!='no_visible_change':return evidence
    return 'no_visible_change'
