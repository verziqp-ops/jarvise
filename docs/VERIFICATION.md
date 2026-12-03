# Verification of 2.1

- C# core behavior checks cover natural app aliases, scenarios, Viber contact-search planning, action validation, endpoint restrictions and voice-pack selection.
- Chromium tests cover settings persistence, voice engine selection (selecting a persona resets to Piper), localization, scenario editing, global search and all three mini-panel states without document overflow.
- UI screenshots under docs are captured in Chromium with a simulated native bridge and synthetic example task data. They are not screenshots of a tested Windows microphone session.
- Official b12948 Windows inference ZIP was downloaded and SHA256 matched 44f151f8bce9b3915fb7a0fa557f22c4498b7c1f307ab94e10910e25a9cddcd1.
- Official Ukrainian voice config maps Lada=0, Mykyta=1, Tetiana=2. Linux Piper synthesized three different WAVs from the mapped speakers using the same Ukrainian sentence. This checks model/speaker compatibility, not subjective similarity to an actor.
- Windows CI includes a process/window startup smoke check before publishing a release.

Not covered by these checks: user's sound device, hotkey conflicts, game/anti-cheat input compatibility, Viber UI differences, accessibility of arbitrary documents, multi-monitor DPI behavior, native companion display, subjective voice quality or real laptop memory use.
