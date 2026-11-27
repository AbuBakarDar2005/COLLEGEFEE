# OmniDesk: Free Local Desktop Voice Assistant Agent

OmniDesk is a 100% free, modular, open-source, local-first voice assistant architected specifically for **Windows 10/11**. It operates entirely offline without paid cloud subscriptions, proprietary API keys, or telemetric data leaks.

---

## Architecture Overview

```
                      +---------------------------------------+
                      |       Microphone Audio Stream        |
                      |      (16kHz Mono / sounddevice)       |
                      +---------------------------------------+
                                          |
                                          v
                      +---------------------------------------+
                      |     Wake Word Engine / Push-To-Talk   |
                      |  (openWakeWord / "Hey Jarvis" / Hotkey) |
                      +---------------------------------------+
                                          | (Activated)
                                          v
                      +---------------------------------------+
                      |       VAD Speech Capture              |
                      |    (1.2-second silence detector)      |
                      +---------------------------------------+
                                          |
                                          v
                      +---------------------------------------+
                      |       Local STT Engine                |
                      |   (faster-whisper base.en / GPU / CPU)|
                      +---------------------------------------+
                                          | (Transcript)
                                          v
                      +---------------------------------------+
                      |       Intent Parser (LLM Brain)       |
                      |     (Local Ollama llama3.2 / mistral) |
                      |    -> Strict Pydantic JSON Schema     |
                      +---------------------------------------+
                                          | (Validated Action)
                                          v
       +-------------------------------------------------------------------+
       |                    Sandbox & Whitelist Validator                  |
       +-------------------------------------------------------------------+
       |                                                                   |
       v                                   v                               v
[System Ops]                        [File Ops]                     [App Launcher]
- Screenshot capture                - Safe folder create           - Antigravity IDE
- Volume up / down / mute           - Move / Copy / Rename         - MS Word
- Screen locking                    - Explorer sync                - Windows Photos
                                                                   - File Explorer
       v                                   v                               v
[YouTube / Media]                   [WhatsApp Messaging]           [Audit Logging]
- Autoplay first video              - Playwright persistent ctx    - agent.log trace
- Native media keys                 - Zero-cost pywhatkit fallback - Rotating entries
                                          |
                                          v
                      +---------------------------------------+
                      |      Offline Voice Feedback Engine    |
                      |       (Windows SAPI5 via pyttsx3)     |
                      +---------------------------------------+
```

---

## Directory Structure

```
omni_agent/
│
├── config/
│   ├── settings.py           # Configuration (Wake word, directories, audio thresholds, safety flags)
│   └── app_registry.py       # Mapping of common aliases to Windows executable paths
│
├── core/
│   ├── listener.py           # Real-time microphone listener and wake-word detector
│   ├── transcriber.py        # Local Whisper STT model loader and audio processor
│   ├── brain.py              # Local Ollama / Structured JSON intent router
│   └── speaker.py            # Local pyttsx3 voice feedback engine
│
├── skills/
│   ├── system_ops.py         # Screenshot taker, volume/media keys, locking screen
│   ├── file_ops.py           # Create folders, move files, rename files, explore directories
│   ├── app_launcher.py       # Open Antigravity, Photos/Gallery, File Explorer, Word
│   ├── web_media.py          # Open YouTube, search, play music/video directly
│   └── messaging.py          # Format and dispatch WhatsApp messages via automated browser/session
│
├── safety/
│   ├── validator.py          # Whitelist sanitizer for paths and commands
│   └── confirmation.py       # Voice/terminal prompt before destructive file actions (delete, overwrite)
│
├── exports/
│   └── screenshots/          # Auto-saved timestamped screen captures
├── data/
│   └── whatsapp_profile/     # Persistent browser session profile (scan QR code once)
├── .env.example              # Template environment variables
├── requirements.txt          # Frozen, production-tested dependencies
├── README.md                 # Setup manual & usage reference
└── main.py                   # Async event loop coordinating listener -> brain -> skills -> speaker
```

---

## Step 1: Install & Configure Local Ollama (Zero Cost)

1. **Download Ollama for Windows**:
   - Download the Windows installer from [https://ollama.com/download/windows](https://ollama.com/download/windows) and run it.
2. **Pull the Recommended Model**:
   Open Windows Terminal or PowerShell and run:
   ```powershell
   ollama pull llama3.2
   ```
   *(Alternative lightweight models: `ollama pull mistral` or `ollama pull qwen2.5:3b`)*
3. **Verify Ollama is Running**:
   ```powershell
   curl http://localhost:11434/api/tags
   ```
   You should see `llama3.2:latest` in the list of installed models.

---

## Step 2: Python Environment Setup

1. **Open PowerShell in `omni_agent`**:
   ```powershell
   cd omni_agent
   ```
2. **Create and Activate a Virtual Environment**:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
3. **Install Dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```
4. **Install Playwright Browsers (for YouTube autoplay & WhatsApp Web)**:
   ```powershell
   playwright install chromium
   ```

---

## Step 3: Configure Environment Variables

Copy `.env.example` to `.env`:
```powershell
cp .env.example .env
```
Default parameters are pre-tuned for typical Windows hardware:
- `OMNI_WAKE_WORD_MODEL=hey_jarvis`
- `OMNI_PUSH_TO_TALK_HOTKEY=ctrl+alt+space`
- `OMNI_WHISPER_MODEL=base.en`
- `OLLAMA_MODEL=llama3.2`

---

## Step 4: Launching OmniDesk

Run the orchestrator:
```powershell
python main.py
```

You will see the startup banner:
```
======================================================================
  OmniDesk - 100% Free Open-Source Windows Desktop Voice Assistant
======================================================================
  - Version:        1.0.0
  - Wake Word:      hey_jarvis (openWakeWord)
  - Push-To-Talk:   [CTRL+ALT+SPACE]
  - Whisper STT:    base.en (auto)
  - LLM Brain:      llama3.2 (http://localhost:11434)
  - TTS Feedback:   Windows SAPI5 (185 wpm)
  - Audit Log:      agent.log
======================================================================
```

OmniDesk will announce: *"OmniDesk ready. Listening."*

---

## Spoken Commands Cheat Sheet

| Intent | Voice Command Example | Action Executed |
|---|---|---|
| **Screenshot** | *"Take a screenshot"* | Saves `Screenshot_YYYY-MM-DD_HH-MM-SS.png` to `exports/screenshots/` and chimes. |
| **App Launch** | *"Open Antigravity"* | Launches Antigravity IDE via detected path or `agy` command. |
| **App Launch** | *"Open Word"* | Launches Microsoft Word (`winword.exe`). |
| **App Launch** | *"Open Photos"* / *"Open Gallery"* | Opens Windows Photos app via `ms-photos:`. |
| **App Launch** | *"Open File Explorer"* | Launches `explorer.exe`. |
| **YouTube** | *"Open YouTube and play Bohemian Rhapsody"* | Navigates to YouTube, clicks the first result, and autoplays. |
| **Volume** | *"Volume up"* / *"Volume down"* / *"Mute"* | Dispatches native Windows volume keycodes. |
| **Media** | *"Pause music"* / *"Skip song"* | Toggles playback or advances to next track. |
| **Lock Screen** | *"Lock the screen"* | Executes `LockWorkStation()` hands-free. |
| **Folder Create**| *"Make a folder named Project Alpha"* | Creates folder in user Desktop/Documents with sandbox checks. |
| **File Move** | *"Move report.docx to Project Alpha"* | Finds file, creates folder if missing, and executes `shutil.move()`. |
| **WhatsApp** | *"Send WhatsApp message to John saying I will be there in 10 minutes"* | Uses persistent browser session to send message without scanning QR code repeatedly. |

---

## Safety & Sandbox Policy

OmniDesk is built with strict boundary controls:
1. **Directory Whitelisting**: File operations are strictly confined to the current user's profile (`Desktop`, `Documents`, `Downloads`, `Pictures`, `Music`, `Videos`) and the OmniDesk workspace.
2. **System Root Shield**: All operations targeting `C:\Windows`, `C:\Program Files`, root system drives, or system partitions are blocked and logged.
3. **Shell Sanitization**: Metasymbols (`;`, `&`, `|`, `$`, etc.) are stripped to eliminate command injection vectors.
4. **Destructive Guard**: Destructive actions trigger safety prompts requiring explicit confirmation before execution.

