# Jarvis training preparation (not a trained checkpoint)

The initial GUI dataset contains generated mock controls, synthetic colloquial Ukrainian/Russian prompts, valid next actions and no-action examples. No user screen, audio, credentials, private messages, or third-party transcripts are collected. It is intentionally small and does not establish real-world computer-use quality.

1. In the existing development environment run `python training/make_dataset.py --out training-data`. This creates the Qwen-style image + conversations format, separate train and held-out evaluation splits, and rectangle metadata.
2. Evaluate the original model first with a manually started local llama-server and `python training/evaluate.py --data training-data --port 8080`. Use an environment variable JARVIS_LOCAL_TOKEN if the server requires a key. This benchmark never sends input to Windows.
3. For actual LoRA use the official Qwen3-VL fine-tune code (https://github.com/QwenLM/Qwen3-VL/tree/main/qwen-vl-finetune) and the full-precision Hugging Face Qwen3-VL-Instruct checkpoint, not the existing GGUF deployment file. Register train.json with its generated image directory. Review GPU/VRAM and dependencies first. No training environment is installed or started by Jarvis; no weights have been modified.
4. Before replacing the runtime model, evaluate on additional independent, consented real Windows fixtures: app switching, two-photo tasks, multi-step icon arrangements, noisy/ambiguous instructions and harmless stop cases. Compare completion, false clicks, response format and p50/p95 latency. Synthetic success alone is insufficient.
5. For speech, compare Whisper Small and Turbo on explicitly supplied, labeled recordings of ordinary Ukrainian and mixed-language phrases; keep recordings local, do not silently record. Calculate word error rate and time with evaluate.py --speech-results results.json (array of reference, recognized, seconds). Fine-tuning Whisper is separate from Qwen LoRA. No speech recording or real speech accuracy measurements are included.

A stronger model can improve accuracy but may increase inference latency; fewer failed attempts can reduce total task time. Do not promote a checkpoint unless it improves real held-out tasks without reducing safety checks.

## Live voice comparison on the actual PC

Use your own explicitly consented recordings, not synthetic TTS or other people's conversations. Prepare 20–40 mono 16 kHz PCM16 WAV files of 1–30 s, including Ukrainian, Russian, English, code-switching, app names, natural pauses and quiet/noisy variants. Keep them outside Git. Create a local JSON array of objects such as `{"wav":"01.wav","reference":"Відкрий Visual Studio Code","language":"auto"}`. Reference text is what was actually said, not the ideal corrected command. With Jarvis closed, run in the existing development Python environment:

`python training/voice_benchmark.py --manifest E:/Freefall/private-voice/manifest.json --runtime <extracted-runtime-folder> --device auto`

Run again with `--device cpu` for CPU comparison. Already installed Small/Turbo only; missing Turbo is reported, not downloaded. The benchmark reports aggregate WER, empty results, initial inference, p50/p95, real-time factor and backend; it does not output transcript text or paths, record audio, or send anything over the network. Use a separate held-out set before any model promotion. This script is a development tool, not yet a button in the packaged EXE. No live benchmark has been executed here.

See [ACCEPTANCE.md](ACCEPTANCE.md) for the unrun single-agent Windows acceptance protocol and explicit success criteria.
