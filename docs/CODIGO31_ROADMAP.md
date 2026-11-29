# Código31 Music Studio — Development Roadmap

This repository is a GPL-3.0 fork of pierrecinema/ai-music-studio. This document describes the Código31-specific direction; it does not imply that planned features are already implemented.

## Product goal

Build a Windows-first music production environment tailored to Código31 and practical Regional Mexicano workflows, while preserving the upstream studio's useful DAW, mixer, VST, stem-splitting, and mastering foundations.

## Design principles

- **Real singer first:** treat the user's own recorded voice as the source identity. Do not substitute a generic synthetic singer or claim that voice cloning exists until it is implemented and tested.
- **Local-first and privacy-conscious:** keep recordings and voice datasets on the user's computer by default. Clearly disclose any optional external service before sending audio.
- **CPU-aware:** provide a lightweight profile for modest Windows PCs; make heavyweight AI engines optional and explain GPU/VRAM requirements before downloading models.
- **Non-destructive editing:** preserve original recordings and stems; edits and renders should create new outputs.
- **Regional Mexicano-aware:** organize optional presets and workflows around banda sinaloense, cumbia acústica, norteño, grupera, and related arrangements without forcing one sound on every project.
- **Upstream compliance:** retain required GPL-3.0 notices, mark Código31 changes, and provide corresponding source when distributing binaries.

## Initial priorities

### Phase 1 — Safe Código31 foundation
1. Establish Código31 product identity, application metadata, icons, and Spanish-first terminology.
2. Add a Código31 settings/profile area without disrupting the existing DAW.
3. Add project templates and track-label presets for common Regional Mexicano sessions.
4. Add a lightweight hardware/setup recommendation screen that distinguishes CPU-only features from GPU-heavy AI features.

### Phase 2 — Vocal workflow
1. Build a vocal session workflow for lead, doubles, harmonies, ad-libs, and comp takes.
2. Add non-destructive vocal preparation tools and clearly labeled analysis/correction controls.
3. Design a private voice-data manager for user-owned recordings, with explicit consent and dataset deletion/export controls.
4. Evaluate singing voice conversion/voice-model options only after licensing, model terms, hardware requirements, and audio quality are verified.

### Phase 3 — Regional Mexicano production
1. Add session templates for banda, acoustic cumbia, norteño, and grupera.
2. Add track groups and starting mix suggestions that remain editable by the user.
3. Add mastering starting points for streaming delivery, with loudness and true-peak measurements rather than one-click promises.

## Hardware target

Primary test target: Windows 11 on a modest PC with AMD Radeon Vega 3 integrated graphics and limited RAM. The application must remain useful for editing, arranging, and mixing when AI generation/separation engines are unavailable or too heavy. AI model downloads must be optional.

## First implementation rule

Make small, reviewable changes on the `codigo31-dev` branch. Run type checks and relevant tests before considering a feature complete. Never overwrite source audio or silently upload private voice recordings.

## Código31 Voice Lab — first implementation (2026-11-28)

- Added a local personal voice-reference library: import a clean 4–30 second WAV/FLAC/AIFF singing sample, store it on the user's PC, list and delete profiles.
- Added a vocal-stem conversion job using the existing Seed-VC worker. It writes a new WAV and never overwrites the source stem.
- Added a dedicated Voice Lab screen and API wiring.
- This first step is **reference-audio / zero-shot conversion**, not personal model training. It does not yet learn a durable Código31 voice model from the user's full 80-song vocal library.
- Reference guidance: use a dry, isolated, representative singing phrase; ideally 8–15 seconds. Avoid backing vocals, heavy reverb, and other singers.
- Runtime prerequisite: install Voice exchange in Settings → AI Engines. Seed-VC now has its own Python environment because its pinned PyTorch 2.4 / Transformers 4.46 / Hugging Face Hub requirements differ from SoulX-Singer; this prevents the two engines from overwriting each other's dependencies. The conversion model is resource-intensive; CPU-only PCs with limited RAM may take several minutes or fail to load.
- Next: add a non-destructive recording-library importer, automatic vocal segmentation/quality checks, A/B audition, and evaluate a separately licensed fine-tuning path before any training implementation.

### Vocal library preparation — second implementation step (2026-11-28)

- Added recursive folder scan for WAV, FLAC and AIFF recordings (up to 300 files per scan).
- Audio metadata is analyzed in streaming blocks to avoid loading long recordings into RAM: duration, sample rate, channels, peak and clipped-sample percentage.
- Added explicit selection and local copy into the Código31 vocal library. Original recordings are never moved, renamed or modified.
- Duplicate imports are detected, including repeated selections in one import operation. Unsupported, silent, too-short and low-sample-rate files are not accepted.
- This is technical intake and organization only. A human listening/voice-identity review is still required before any file is treated as clean solo-vocal training material.
- Automated tests were added for profile validation, scan/import behavior, source preservation and duplicate handling; execution is still pending in a full checkout/Windows build environment.

### Human review and dataset curation — third implementation step (2026-11-28)

- Each imported vocal file now has a persistent human-assigned category: clean solo lead, processed solo, double, backing vocal, music bleed, or unknown.
- Added review states: pending, approved, rejected. The API enforces that only files explicitly categorized as clean solo can be marked approved for training review.
- Added optional notes for vocal qualities and recording issues. The desktop UI opens a selected file in the system audio player for listening before classification.
- This approval is a curation label only; it does not start model training or certify that a recording is suitable without human listening.
- Added a backend test for the clean-solo approval rule. Full pytest, TypeScript typecheck, and Windows packaging have not yet been run.

### Curated vocal dataset snapshots — fourth implementation step (2026-11-28)

- Added an export action that includes only recordings labeled clean_solo and explicitly marked approved.
- Each export is an immutable timestamped snapshot containing copied audio and a JSON manifest with recording metadata and SHA-256 checksums.
- Snapshot export is separate from model training. The manifest explicitly records training_ready: false; no training job is launched.
- Added a test for exclusion of non-clean recordings and manifest generation. Tests and desktop build still require execution in a full checkout.

### Conversion safety and honest job status (2026-11-28)

- Conversion requests now reject missing/unsupported files, files above 500 MB, stems outside 1 second–10 minutes, sample rates outside 16–192 kHz, and channel counts outside mono/stereo before starting the voice engine.
- The UI no longer presents the backend's placeholder progress value as a real percentage. It shows the engine message and elapsed time, with an explicit note that the current engine does not report granular progress.
- Added a test for rejecting a too-short conversion input. Full test execution and Windows build remain pending.

### Seed-VC CPU memory preflight — fifth implementation step (2026-11-28)

- The Seed-VC worker now checks available physical RAM before loading its models in CPU-only mode. It refuses to start below 6 GB available and returns a clear recovery instruction instead of risking a system-wide memory exhaustion.
- The Windows check uses the built-in GlobalMemoryStatusEx API; other supported platforms use sysconf. NVIDIA CUDA runs are not blocked by this CPU-only guard.
- Added focused tests for low-memory rejection and sufficient-memory/CUDA allowance.
- The guard protects startup only; it does not establish that conversion quality, speed, or full model loading has passed on the target PC. Runtime validation is still required.


### Isolated Seed-VC runtime — sixth implementation step (2026-11-28)

- Seed-VC now installs into its own Windows Python environment instead of sharing SoulX-Singer's environment.
- The isolated runtime uses Seed-VC's pinned PyTorch 2.4, Transformers 4.46.3, Hugging Face Hub 0.28+, and audio/model dependencies. This avoids the previous incompatible Singer pins (PyTorch 2.2.2, Transformers 4.41.2, Hugging Face Hub below 0.26).
- The desktop backend passes the dedicated Seed-VC interpreter to the conversion service. Voice Lab no longer needs the built-in Singer environment to be installed first.
- Existing Seed-VC model files remain in place; installing the updated engine creates a separate environment and does not alter user recordings or profiles.
- Full installer execution, package compatibility checks, model loading, and a real singing conversion still require validation on Windows.


### Voice Lab cancellation and install validation — seventh implementation step (2026-11-28)

- The Seed-VC worker now has a single persistent stdout reader and a message queue. This prevents two threads from competing to read the same pipe.
- Cancelling a conversion now terminates the worker process, including while the models are loading. The Voice Lab API exposes a cancel endpoint and the desktop UI shows a Cancel button and a distinct cancelled state.
- The installer verifies the required DiT, RMVPE, CAMPPlus, BigVGAN, and Whisper files after downloading them. It does not report success when a required checkpoint or Whisper weight is missing.
- Added a branch-specific GitHub Actions workflow for the Voice Lab server tests and Windows desktop typecheck. Its results are being checked; a successful typecheck or unit-test run does not replace a real Windows model-load and singing-conversion test.
- The conversion path uses the user's imported reference profile directly. The vocal-library dataset preparation remains a separate future training stage; it does not claim to fine-tune a personal model.


### YuE2 full-song engine — first planning step (2026-11-29)

- Replaced the obsolete YuE v1 catalogue entry with YuE2: full songs with vocals and an editable melody/chord score, using the native `yue2.cpp` runtime.
- Corrected the licence description: the runtime is MIT, while YuE2-3B/VAE model weights have separate CC BY-NC 4.0 terms with an individual-creator permission; SheetSage2 cover transcription has separate terms.
- Added `docs/CODIGO31_YUE2_INTEGRATION.md` with the proposed local-server architecture, model-download safeguards, hardware limits, licensing and implementation milestones.
- This is a planning/catalog change only. YuE2 is not installed or callable in the app yet; no model weights or binaries were added to the installer.
- The target PC's AMD Radeon Vega 3 path must not be auto-selected: upstream reports AMD/Intel Vulkan as experimental and Radeon integrated graphics can produce unintelligible vocals. CPU mode is supported by the C++ runtime but is expected to be very slow; the app must check free RAM before model load.
