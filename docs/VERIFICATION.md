# Verification of 2.1

- C# core behavior checks cover natural app aliases, scenarios, Viber contact-search planning, action validation, endpoint restrictions and voice-pack selection.
- Chromium tests cover settings persistence, voice engine selection (selecting a persona resets to Piper), localization, scenario editing, global search and all three mini-panel states without document overflow.
- UI screenshots under docs are captured in Chromium with a simulated native bridge and synthetic example task data. They are not screenshots of a tested Windows microphone session.
- Official b12948 Windows inference ZIP was downloaded and SHA256 matched 44f151f8bce9b3915fb7a0fa557f22c4498b7c1f307ab94e10910e25a9cddcd1.
- Official Ukrainian voice config maps Lada=0, Mykyta=1, Tetiana=2. Linux Piper synthesized three different WAVs from the mapped speakers using the same Ukrainian sentence. This checks model/speaker compatibility, not subjective similarity to an actor.
- Windows CI includes a process/window startup smoke check before publishing a release.

Not covered by these checks: user's sound device, hotkey conflicts, game/anti-cheat input compatibility, Viber UI differences, accessibility of arbitrary documents, multi-monitor DPI behavior, native companion display, subjective voice quality or real laptop memory use.

Actual Qwen2.5-1.5B Q4_K_M weights (1,117,320,736 bytes) were downloaded, SHA256 verified as 6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e, and loaded with Linux b12948 llama.cpp. The same C# Planner API path returned a valid action-free JSON response in Ukrainian after strengthening response-language instructions. This tests the real model API on Linux, not Windows sound/input.

GitHub Windows run 47120683496 built the app, verified the official inference-engine checksum, found the actual Jarvis Assistant window, and successfully published the first release. The final patch adds a five-second stability check and the corrected language/pitch/native-library changes.

Final local Windows x64 publish passed. Packaging checks found Jarvis.exe, libvosk.dll, the bundled inference executable and the referenced frontend assets. Native source formats were checked with file/PE headers.

2.1.2: migration tests cover byte-preserving moves, commit ordering, conflicting files, cancelled copies, settings-commit failure, identical existing destination files and bounded path remapping. Core suite now contains 36 checks. UI coverage adds model-location controls. Disk/migration operations still need exercise with the actual user drive and antivirus/file-lock behavior.
