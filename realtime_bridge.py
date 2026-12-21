"""Opt-in bridge to the pinned upstream LiveAgent, not a second planner."""
import asyncio
import queue
from freefall.live.base import resample_pcm16

MODEL='gemini-duplex:gemini-live-duplex-1'
MARKER='jarvis-realtime-session-v1'

async def stream(hub, audio, cancelled, target, notify, test=False):
    # Wait for an authenticated private capture, never start a screen-wide
    # hosted session. No audio is forwarded until the upstream agent is ready.
    deadline=asyncio.get_running_loop().time()+20
    session=None
    while not cancelled.is_set():
        for s in tuple(hub.sessions):
            if not s.owner or not s.private_capture or s.mode!=('dry-run' if test else 'background'):
                continue
            if (s.target_app or '').casefold()!=target.casefold():continue
            frame=s.ring.newest()
            if frame is not None and frame.meta.get('region'):
                session=s
                break
        if session:break
        if asyncio.get_running_loop().time()>deadline:raise TimeoutError('Freefall private capture not ready')
        await asyncio.sleep(.05)
    if session is None:raise InterruptedError
    while True:
        try:audio.get_nowait()
        except queue.Empty:break
    try:
        await asyncio.wait_for(session.live_start(speak=False),30)
        if not session.live:raise RuntimeError('Live did not start')
        notify('REALTIME · '+session.live.backend.name)
        while not cancelled.is_set():
            if session not in hub.sessions or not session.live:
                raise RuntimeError('Live connection ended')
            for _ in range(8):
                if cancelled.is_set():break
                try:pcm=audio.get_nowait()
                except queue.Empty:break
                if len(pcm)%2:raise ValueError('PCM16')
                session.live.feed_audio(resample_pcm16(pcm,16000,24000))
            await asyncio.sleep(.025)
    finally:
        await session.live_stop(notify=False)
        await session.stop(False)
