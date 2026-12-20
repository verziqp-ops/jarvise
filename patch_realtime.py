"""Keep the upstream headless Windows client alive for its owner's Live session.

The existing authenticated connection, recipient consent, capture scope,
command gate, user hooks and confirmation denials are unchanged.
"""
from pathlib import Path

def apply(path):
    path=Path(path)
    text=path.read_text(encoding='utf8')
    old="""    c.send_text(text)?;
    let start = Instant::now();
    let outcome = wait_for_task(&mut c, Duration::from_secs(a.seconds), || start.elapsed());"""
    new="""    let live = text == "jarvis-realtime-session-v1"
        && verified && a.private.is_some()
        && (a.mode == Mode::Background || (a.fake && a.mode == Mode::DryRun))
        && std::env::var("JARVIS_REALTIME").ok().as_deref() == Some("1");
    let start = Instant::now();
    let outcome = if live {
        wait_for_live(&mut c, Duration::from_secs(a.seconds), || start.elapsed())
    } else {
        c.send_text(text)?;
        wait_for_task(&mut c, Duration::from_secs(a.seconds), || start.elapsed())
    };"""
    loop="""fn wait_for_live<T: Transport>(
    c: &mut Client<T>,
    budget: Duration,
    mut elapsed: impl FnMut() -> Duration,
) -> Result<(), String> {
    let mut last_frame = Duration::ZERO;
    while elapsed() < budget {
        c.poll_user()?;
        if c.stopped() { return Ok(()); }
        let remaining = budget.saturating_sub(elapsed());
        c.pump(remaining.min(Duration::from_millis(100)))?;
        if c.stopped() { return Ok(()); }
        let now = elapsed();
        if now.saturating_sub(last_frame) >= Duration::from_secs(1) {
            c.capture_once()?;
            last_frame = elapsed();
        }
    }
    Ok(())
}

"""
    if new in text:return
    anchor='#[cfg(test)]\nmod tests {'
    if text.count(old)!=1 or text.count(anchor)!=1:raise RuntimeError('Pinned upstream runner changed; review Live patch')
    path.write_text(text.replace(old,new).replace(anchor,loop+anchor),encoding='utf8')

if __name__=='__main__':
    apply('original/clients/core/src/runner.rs')
