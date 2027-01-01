> **New users:** [Complete Windows Installation Guide](WINDOWS-SETUP.md)

# Your Emotion Studio â€” Community Edition

A local Windows animation studio for generating original English animated stories and producing vertical 1080 Ã— 1920, 24 fps videos. Connect your own accounts, preview your work, and schedule approved Shorts on your own YouTube channel.

## Features
- Dynamic original story and scene plans through the official Codex CLI, with local history and duplicate checks.
- CPU-based 3D animation using Node.js and WebAssembly; no Blender or dedicated GPU required.
- Local Kokoro character voices, captions, procedural sound effects and optional Rhubarb lip sync.
- Three independent controls: **Start Video Making**, **Release to YouTube**, **Start Autopilot**.
- Configurable IANA time zone, up to four daily release times, durable queue and upload checkpoints.
- Live script stages, frame previews, progress, estimated render time, video playback, analytics and PC optimizer.
- Local 16:9 export and optional Telegram notifications.

## Windows installation

1. Install [64-bit Python 3.12](https://www.python.org/downloads/windows/) (include the Python launcher and Tcl/Tk), [Node.js LTS](https://nodejs.org/en/download), and [Git](https://git-scm.com/download/win) if using a Git checkout. Recommended starting hardware: 8 CPU threads, 16 GB RAM, at least 15 GiB free; rendering can be slow on weaker PCs.
2. Extract the release into a new, writable directory, or clone the repository. Do not mix this distribution with an existing personal installation. Double-click **Setup-Your-Emotion.cmd**. Enter your exact YouTube channel title, ASCII @handle and timezone (for example Asia/Dhaka or America/New_York). Setup creates an isolated Python environment, downloads the official Kokoro model files with consent, and checks FFmpeg/Node. The model files can alternatively be downloaded manually from [Kokoro releases](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) into assets/voices/kokoro/ as kokoro-v1.0.onnx and voices-v1.0.bin.
3. In PowerShell run `npm install -g @openai/codex` if Codex is absent. Read the [official CLI guide](https://developers.openai.com/codex/cli/). Authenticate using your own authorized ChatGPT account, either in Studio Connections or through the official CLI. No API-key fallback is configured. Plan eligibility and usage limits apply.
4. Optional: download the official Windows Rhubarb build from [its releases](https://github.com/DanielSWolf/rhubarb-lip-sync/releases) and extract its whole directory into tools/rhubarb/local/. Without it, lip movement uses an approximation from speech.
5. Double-click **Start-Your-Emotion.cmd**. Keep the terminal and PC running; the dashboard is private and loopback-only. Do not share the private launcher link or expose it to the internet.

## Connect your own YouTube channel

1. Create your own [Google Cloud project](https://console.cloud.google.com/) and [enable YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com).
2. Configure [Google Auth Platform](https://console.cloud.google.com/auth/overview): Branding, Audience (External/Testing as appropriate; add your own account as a test user), and [Data access](https://console.cloud.google.com/auth/scopes). Select YouTube scopes `https://www.googleapis.com/auth/youtube.readonly` and `https://www.googleapis.com/auth/youtube.upload`.
3. In [Clients](https://console.cloud.google.com/auth/clients) create a **Desktop app** OAuth client. Download its JSON privately; never commit it to GitHub.
4. In Studio â†’ Connections choose **Choose JSON** and select the downloaded Desktop client JSON. Sign in on Google's official consent page, selecting the configured channel. Studio checks channel title, handle and ID. Credentials stay on the local machine (Windows DPAPI for Google grants).
5. Test with **Check connections**. To renew credentials, stop production and use **Reconnect YouTube**. Testing-mode refresh tokens can expire after seven days; see [Google OAuth documentation](https://developers.google.com/identity/protocols/oauth2#expiration).

New or unaudited YouTube API projects may face private-only upload restrictions; public scheduling is subject to Google's current [quota and compliance audit requirements](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits). Do not attempt to bypass channel limits, OAuth review, API restrictions or subscription usage limits.

## Produce and release

1. Set Schedule â†’ daily times â†’ Save. Default is 06:00 in the timezone you selected at setup.
2. Click **Start Video Making** to produce locally. Watch Live Studio and preview a completed MP4 in the local queue. 
3. Default: manual preview approval is enabled, and the schedule buffer is seven calendar days. Release to YouTube moves ready jobs into the delivery queue; approve each preview in Intelligent Autopilot before upload. Start Autopilot coordinates both modes. You can opt into automatic releases in Intelligent Autopilot settings after testing and reviewing the policy obligations.
4. Check [YouTube Studio](https://studio.youtube.com/) to verify processing, scheduled time, title, audience and disclosure. Upload acceptance is not proof of public publication. The public build retains local MP4 files even after verified upload.
5. Stop the worker before changing accounts/settings or closing the terminal. Restarting resumes checkpoints when started again. To opt into automatic startup, use Production Lab; it opens on Windows sign-in, not while the PC is off. Do not delete queue or receipt records.

## Responsible publishing

Review factual sources, originality, rights, audience designation and disclosure. This edition targets general audiences, not specifically children. Choose the correct audience classification for each actual video. The automatic disclosure suggestion is based on known native cartoon provenance, not a content classifier: realistic altered/synthetic content and AI-generated music must be disclosed when required by [YouTube](https://support.google.com/youtube/answer/14328491). No music or personal sample media is bundled. New auto-generated videos use speech and original procedural Foley. The optional AI music toggle is disabled in this community build. The legacy CLI soundtrack presets require assets not included here; use `--sound off`. Respect YouTube policies and avoid repetitive low-value mass uploads. Unique outputs, unlimited availability, monetization and reach are not guaranteed.

The app does not charge per API call itself or fall back to paid API keys. Third-party plans, quotas, models, account eligibility, hardware and connectivity still apply.

## Analytics, diagnostics and privacy

- Analytics: enable [YouTube Analytics API](https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com) and [YouTube Reporting API](https://console.cloud.google.com/apis/library/youtubereporting.googleapis.com) in your own project, add the read-only analytics scope, and use Analytics â†’ Connect Analytics. Reports may be delayed or unavailable.
- `.venv\Scripts\python.exe render.py --check` checks Node/FFmpeg.
- `.venv\Scripts\python.exe render.py --voices --no-open` verifies local Kokoro voices.
- Live Studio/Activity shows current checkpoint, errors, queue and progress. The integrated Bengali guide contains additional help and official links.
- Use a separate clean checkout and setup for each channel. No personal account, token, production state, old videos or downloaded model weights should be committed. Never serve this dashboard publicly. Keep Google OAuth JSON, Codex credentials, Telegram tokens and the Studio URL private. See `.gitignore`; also inspect all staged files before pushing. Never use `git add -f` on credentials, downloaded assets or local state.

## Repository / license

This is a source distribution ready for a new repository. The maintainer must decide the license for original project code before public redistribution; no license for that code is assumed or granted by this package. Existing third-party notices are in `licenses/` and `yeweb/static/assets/OFL.txt`. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Do not assume that third-party models, music or other assets are covered by a project-code license.

Local smoke tests (no network access or real credentials): `python -m unittest discover -s tests -v`. The Windows-specific OAuth/DPAPI, voice model and actual publishing flows must be verified by the installer before enabling unattended release.

