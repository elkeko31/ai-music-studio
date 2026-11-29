# Código31 YuE2 integration plan

Status: Windows CPU runtime build is verified in CI; an opt-in backend supervisor and API are now on `codigo31-dev`. YuE2 is **not yet installed on the user's PC, model weights are not supplied, and the Create UI is not connected**.

## Why this engine

YuE2 composes a melody-and-chord score from style and lyrics, then renders a full stereo song with vocals and accompaniment. The score can be inspected and edited before rendering. The intended native runtime is [ServeurpersoCom/yue2.cpp](https://github.com/ServeurpersoCom/yue2.cpp), a C++/GGML implementation with a local HTTP job API.

## Intended Código31 architecture

- Keep YuE2 as a separate optional engine; do not replace ACE-Step, MusicGen, or Seed-VC.
- Build a pinned Windows x64 CPU `yue-server.exe`. Bundle its required GGML DLLs and the Visual C++ runtime statically where possible. Ship runtime binaries only, never model weights.
- Supervise the server as a child process from the Python service. Bind it to `127.0.0.1` only; never expose its unauthenticated local API to the LAN.
- Use the engine's `/health`, `/props`, `/synth`, `/job`, and `/logs` endpoints. Poll job state, support cancellation, and import completed WAV/MP3 output into the existing library without overwriting source files.
- Keep model files in the existing user-selected models folder. Download only after explicit user action; verify pinned file sizes and SHA-256 before marking a model complete.
- Offer the symbolic score and request JSON as project assets so a user can review, edit, and replay a composition.
- Add a Código31 style preset layer (Regional Mexicano, banda, cumbia acústica, norteño, grupera) without changing the user's lyrics. Default song duration should target 3:00–3:45, while remaining editable.
- For a Código31 voice workflow, generate the backing/song first, separate the vocal stem, then optionally pass that stem to Seed-VC. YuE2 generation itself is not the user's trained voice model.

## Hardware and the user's Windows PC

The user's current target is Windows 11, 13 GB system RAM and AMD Radeon Vega 3 integrated graphics.

- The upstream C++ engine supports CPU execution. CPU generation is expected to be many times slower than a supported NVIDIA GPU.
- The upstream Q8 model pair is about 4.4 GB on disk before the KV cache. A 65-second song at full context is documented to peak around 5.8 GB of VRAM; reducing context trades memory for context length.
- Vulkan on AMD/Intel is experimental. A published Windows studio using this engine reports unintelligible vocals on AMD Radeon integrated graphics. Do not select Vega 3 Vulkan automatically or describe it as supported/quality-safe.
- The first Código31 validation path should be CPU-only with an explicit free-memory preflight, a short test lyric, cancellation, and preservation of all source files. If available RAM is too low, refuse before loading the model and explain how to free memory or use a stronger PC.
- Do not automatically install or download multi-GB weights on this PC. Show disk and memory estimates and require a deliberate install action.

## Licensing and distribution

- The yue2.cpp runtime is MIT; preserve its license and third-party notices.
- YuE2-3B and YuE2 VAE weights have separate CC BY-NC 4.0 terms with an individual-creator permission described by the model authors. The authors state that individual creators/musicians may monetize outputs under that permission; companies need a separate commercial license.
- SheetSage2 cover transcription has separate model terms and must remain optional. Do not bundle it with the basic generation model or imply the same permission applies.
- Keep all model weights out of the Código31 installer. The user downloads the exact selected model files after reviewing their terms.

## Implementation milestones

1. **Catalog and design record (current):** replace the obsolete YuE v1 catalog entry with accurate YuE2 details; document hardware, architecture, and licensing.
2. **Runtime packaging:** pin yue2.cpp and build/test the Windows CPU runtime in CI. Add Vulkan/CUDA only as separately validated optional backends.
3. **Model manager:** add explicit model selection/download, checksums, disk-space checks, cancellation, and cleanup of partial downloads.
4. **Backend supervisor:** start/stop the local server securely, health-check it, submit/poll/cancel jobs, and safely parse returned audio.
5. **Create UI and library:** lyrics/style/duration controls, editable score, progress/cancel, result import, and clear warnings for unsupported settings.
6. **Voice handoff:** optional vocal separation followed by Seed-VC, retaining the original generated song and original vocal stem.
7. **Validation:** CI tests plus a real Windows test on NVIDIA, CPU-only, and AMD integrated hardware before calling the feature supported.

No milestone beyond step 1 is implemented by this document.
