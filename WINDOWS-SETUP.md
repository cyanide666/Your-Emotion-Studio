# Your Emotion Studio — Complete Windows Setup

## System Requirements

- Windows 10/11 (64-bit)
- 16 GB RAM recommended
- 15 GB free disk space recommended
- Internet connection
- ChatGPT account with Codex access
- Your own YouTube channel

No dedicated GPU or Blender is required.

## 1. Install Dependencies

Open PowerShell and run:

    winget install --id Git.Git -e
    winget install --id Python.Python.3.12 -e --architecture x64
    winget install --id OpenJS.NodeJS.LTS -e

Restart PowerShell after installation.

Verify:

    git --version
    py -3.12 --version
    node --version
    npm.cmd --version

## 2. Download the Project

    Set-Location $env:USERPROFILE
    git clone https://github.com/cyanide666/Your-Emotion-Studio.git
    Set-Location ".\Your-Emotion-Studio"

## 3. Install OpenAI Codex

    npm.cmd install -g @openai/codex
    codex.cmd --version
    codex.cmd login

Sign in using your own ChatGPT account.

Verify:

    codex.cmd login status

Documentation:
https://developers.openai.com/codex/

## 4. Install Your Emotion Studio

    .\Setup-Your-Emotion.cmd

Enter your own YouTube channel information when prompted.

Example:

- Channel title: My Animation Channel
- Channel handle: @myanimation
- Time zone: Asia/Dhaka
- Download missing model files: y

Wait until SETUP READY appears.

The installer sets up the Python environment,
Kokoro voice models and FFmpeg.

## 5. Verify Installation

    .\.venv\Scripts\python.exe render.py --check
    .\.venv\Scripts\python.exe render.py --voices --no-open
    .\.venv\Scripts\python.exe -m unittest discover -s tests -v

Expected results:

- SETUP READY
- ALL 5 VOICES READY
- All offline tests passed

## 6. Launch the Dashboard

    .\Start-Your-Emotion.cmd

The local web dashboard opens in your browser.
Keep the terminal running.

## 7. Create a Google Cloud Project

Visit:

https://console.cloud.google.com/

Create a new project and enable YouTube Data API v3:

https://console.cloud.google.com/apis/library/youtube.googleapis.com

## 8. Configure Google OAuth

Open Google Auth Platform:

https://console.cloud.google.com/auth/overview

Configure Branding:

https://console.cloud.google.com/auth/branding

- App name: Your Emotion Studio
- Provide your own support email.

Configure Audience:

https://console.cloud.google.com/auth/audience

- User type: External
- Publishing status: Testing
- Add your Google account as a test user.

Configure Data Access:

https://console.cloud.google.com/auth/scopes

Required scopes:

- https://www.googleapis.com/auth/youtube.readonly
- https://www.googleapis.com/auth/youtube.upload

Create an OAuth client:

https://console.cloud.google.com/auth/clients

- Application type: Desktop app
- Download the OAuth JSON file.

Keep this file private.

## 9. Connect YouTube

Open the dashboard:

1. Go to Connections.
2. Click Choose JSON.
3. Select the downloaded OAuth JSON.
4. Sign in with your Google account.
5. Select the correct YouTube channel.
6. Grant the requested permissions.
7. Click Check connections.

Verify that ChatGPT and YouTube are connected.

## 10. Configure Scheduling

Open the Schedule tab.

Select between one and four daily publishing times.

Example:

- 06:00 AM
- 12:00 PM
- 06:00 PM
- 10:00 PM

Times use the timezone selected during setup.

## 11. Production Modes

### Start Video Making

Generates stories, animations, voices and subtitles.
Saves completed videos locally without uploading.

### Release to YouTube

Processes completed local videos and schedules them
according to your selected publishing times.

### Start Autopilot

Coordinates video generation and YouTube delivery.

Manual preview approval is enabled by default.
Review your first video before publishing.

Automatic release can be enabled in Intelligent
Autopilot settings after reviewing the results.

### Stop

Requests the worker to stop at a safe checkpoint.

## 12. Live Studio

Monitor:

- Story generation status
- Script and scene plans
- Voice generation
- Lip sync
- Rendered frames
- Estimated rendering time
- YouTube delivery progress

## 13. YouTube Analytics (Optional)

Enable the following APIs in your Google Cloud project:

https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com

https://console.cloud.google.com/apis/library/youtubereporting.googleapis.com

Add the following read-only scope:

- https://www.googleapis.com/auth/yt-analytics.readonly

Stop production, open Analytics and connect your account.

## 14. Optional Rhubarb Lip Sync

Download the Windows release from:

https://github.com/DanielSWolf/rhubarb-lip-sync/releases

Extract the application into:

    tools\rhubarb\local\

Without Rhubarb, approximate speech-based mouth
movement is available.

## 15. Start the Application Again

    Set-Location "$env:USERPROFILE\Your-Emotion-Studio"
    .\Start-Your-Emotion.cmd

## 16. Update the Application

Stop Autopilot and close the dashboard first.

    Set-Location "$env:USERPROFILE\Your-Emotion-Studio"
    git pull --ff-only origin main

Follow any additional instructions in new releases.

## Troubleshooting

### Renderer or FFmpeg error

    .\.venv\Scripts\python.exe render.py --check

### Voice error

    .\.venv\Scripts\python.exe render.py --voices --no-open

### ChatGPT connection expired

    codex.cmd login

You can also use Sign in / Switch in Connections.

### Google authorization expired

Use Connections > Reconnect YouTube.

Google OAuth Testing-mode refresh tokens may expire
after seven days.

### YouTube upload limit

Wait until YouTube restores upload availability.
Check YouTube Studio and Google Cloud API quotas.

## Important Notes

- No separate paid API key is required by the application.
- ChatGPT/Codex eligibility and usage limits apply.
- YouTube API quotas and channel limits apply.
- Rendering speed depends on your hardware.
- Background music is not bundled.
- Local MP4 files are retained after upload.
- Review originality, copyright, factual accuracy,
  audience designation and AI disclosure before publishing.
- Never share OAuth credentials or access tokens.
- Do not expose the local dashboard to the internet.
- Use a separate installation for each YouTube channel.

## Support

Report issues at:

https://github.com/cyanide666/Your-Emotion-Studio/issues

Developed by Cyanide.
