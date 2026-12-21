# Experimental local vision backends

This build includes optional adapters, not bundled model weights or server dependencies.
Keep the default UIA + Qwen mode until you have installed and verified a local service.
For a 4 GB VRAM laptop, test one extra backend at a time; use CPU for OmniParser
and measure memory/latency. This may be slower than the baseline.

- OmniParser: official repository https://github.com/microsoft/OmniParser.
  Install and verify the CPU-capable local OmniParser server in a separate environment
  under E:\Freefall, following the upstream documentation and model licenses.
  Bind to 127.0.0.1:8000. The adapter expects POST /parse/ with base64_image
  and parsed_content_list entries with content and normalized xyxy bbox.
  Current upstream versions differ; check the schema before enabling.
- DeskForge: https://huggingface.co/docling-project/DeskForge-Qwen3.5-4B.
  Start a compatible local OpenAI-style multimodal server on 127.0.0.1:8081
  with a verified DeskForge checkpoint. A third-party GGUF conversion exists,
  but has not been verified against the official checkpoint or this Windows build.
  Do not silently download it. Use an explicitly verified local checkpoint,
  limited context and offload only as resources permit. The adapter accepts only a
  single strict normalized click response; no generated code is executed.

Choose one in Jarvis settings, then run a harmless task in a disposable test window.
Only when UIA lacks a unique named target does Jarvis ask the selected sidecar
for a candidate; Qwen must still verify a crop before an ordinary action is proposed.
No cloud endpoints, redirects, proxies, automatic service starts, or screen recording.
A missing service falls back to Qwen; no new action authorization is granted.
The selected local service receives the current screenshot only when enabled and needed.
Close private windows and verify the local service before enabling.

Acceptance: compare baseline and each backend on the same independently labeled
screenshots and safe desktop tasks. Record correct target, wrong target, abstention,
p50/p95 time, peak RAM/VRAM. Test repeated labels, tiny controls, calculator digits,
Ukrainian Start/Search, editor and a game's menu. A candidate is not a successful action.
Real model weights, Windows service startup and end-to-end GPU tests remain unverified.

## Vision Fusion

Select `Vision Fusion · Auto (local)` after verifying the sidecar services on this device. UIA has priority; then OmniParser OCR/icon descriptions, then DeskForge, then Qwen's original candidate. Each non-corroborated location must pass crop verification. Rejected crops for the same planning frame are not retried blindly. The sidecars are called sequentially, not in parallel. OmniParser's parsed rows and DeskForge's per-label results are cached only for the current unchanged image; missing services are skipped for 30 seconds. The sidecars may still keep their weights resident independently: this version does not manage their RAM/VRAM lifecycle. OCR comes from OmniParser, not a standalone OCR installation. The baseline UIA + Qwen setting is preserved and Fusion is opt-in. The planner uses up to four proposals, with the final one requesting an alternative route. This is not a guarantee of successful task completion, and no task-specific scripts or new input permissions are introduced.
