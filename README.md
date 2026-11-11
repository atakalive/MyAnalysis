# MyAnalysis

[English](README.md) | [日本語](README_ja.md)

A desktop app (Python / PySide6) for analyzing measurement data by chatting with an AI agent.

Ask "plot the relationship between A and B", and the agent inspects how the data is organized, analyzes and plots it in Python, and shows the figure in a tab. The chat history and the analysis code, figures, and reports the agent saved are kept in the dataset's folder, so if you put the folder on a sync drive you can pick up where you left off on another PC.

**Repositories:**
- **GitHub (stable):** <https://github.com/atakalive/MyAnalysis>
- **GitLab (development):** <https://gitlab.com/atakalive/MyAnalysis>

The detailed documents under `docs/` are available in Japanese only.

---

## QuickStart

**Supported OS**: Windows 11 x64; macOS 14.4+ (Intel / Apple Silicon); Ubuntu 24.04+ or Debian 12+ (amd64). macOS GUI testing is pending.

**AI engine**: an account and authentication for your chosen service are required. Claude Code needs a paid plan. Install missing engines through **Settings → Backend status…** in the app (→ [AI engines](#ai-engines)).

> [!WARNING]
> The agent runs commands with your user privileges, without asking for confirmation. Your requests and the data it reads are sent to the engine's provider. → [Security](#security)

1. **Install**: download your OS's file from [Releases](https://github.com/atakalive/MyAnalysis/releases/latest) and open it.

   | OS | File and action |
   |---|---|
   | Windows | Double-click `setup.bat` |
   | macOS | Install `MyAnalysis.pkg`, then open **MyAnalysis** in Applications |
   | Ubuntu / Debian | Install `MyAnalysis.deb` with the graphical package installer, then open **MyAnalysis** from the application menu |

   A terminal shows progress on first launch. Usable Python, Git, checkouts and packages are reused; only missing components are installed (an installed package changes version only when a new requirement needs it, and never when another installed package would break). Windows uses python.org Python, never Microsoft Store Python. Complete any OS installer or authentication dialog. Installing the `.pkg`/`.deb` and preparing the app as your normal user are two separate stages.

   macOS packages are unsigned: if blocked, allow this specific file in **System Settings → Privacy & Security → Open Anyway**. If Windows SAC or organizational policy blocks execution, read its reason and use the [detailed installation steps](#detailed-installation). OS protection settings are not changed automatically.

2. **Launch**: setup opens the GUI when finished. Afterwards use **MyAnalysis** in the Windows Start menu, macOS Applications, or Linux application menu. Keep the terminal open on macOS / Linux. The UI starts in English (Japanese: **Settings → Language / 言語 → 日本語**). If no window appears, see [Troubleshooting](#troubleshooting).

3. **AI engine**: open **Settings → Backend / model settings…** and choose **Claude (VS Code bundled engine)** under "Engine (how to run)". The model field can be left empty. Press **Connectivity check**; when it shows `OK (…s / <model name>)`, press **Apply**. If it shows "Failed", check that you are signed in to the Claude Code extension in VS Code (or the `claude` command) with an account on a paid plan. On the second and later PCs that use [R2 config sync](docs/config_sync_ja.md), first read [the section for the second and later PCs](docs/config_sync_ja.md#2-台目以降).
4. **Dataset**: choose the folder with your measurement data in **File → New dataset**. The folder name is filled in as the name; change it if it contains symbols or starts with `-` (→ [Datasets](#datasets)). When registration finishes, the dataset opens.
5. **Ask**: type something like "describe what is in this dataset" or "plot the relationship between `<column A>` and `<column B>`" in the chat pane on the right and press **Ctrl+Enter** (**⌘+Return** on macOS). A reply can take from tens of seconds to a few minutes, and figures open in tabs on the left. If you see `[error: …]` (`[エラー: …]` in the Japanese UI) → [Troubleshooting](#troubleshooting)
6. **Save**: the tab layout and chats are not saved automatically. Use **File → Save session** often, and **File → Save and quit** when you are done (→ [Saving and resuming](#saving-and-resuming)).

---

## Contents

- [Installation and launch](#installation-and-launch)
- [Detailed installation](#detailed-installation)
- [AI engines](#ai-engines)
- [Datasets](#datasets)
- [Usage](#usage)
- [Saving and resuming](#saving-and-resuming)
- [Security](#security)
- [Optional features](#optional-features)
- [Troubleshooting](#troubleshooting)
- [Uninstall](#uninstall)
- [Limitations](#limitations)
- [For developers](#for-developers)
- [License](#license)

---

## Installation and launch

- Name the venv `.venv`. `run.bat` (`run.sh` on macOS / Linux) looks for this name only and activates it itself.
- Commands that start with `python` (the CLI, etc.) are run in the `MyAnalysis` folder after `.venv\Scripts\activate` (`source .venv/bin/activate` in Terminal on macOS / Linux), every time you open a new Command Prompt.
- To update, choose **Help → Update MyAnalysis**. It fetches `main` from GitHub and moves to it (fast-forward only; if there are commits that are not on GitHub, or local changes the update would overwrite, nothing is changed), runs `pip install -r requirements.txt` if `requirements.txt` changed, and then asks whether to restart. The restart reopens the datasets that were open. It runs only when you choose it; there is no check at startup and no "update available" notice. Datasets are not affected.
- A copy installed with GitHub's **Download ZIP** can be launched, but **Help → Update MyAnalysis** does not work because there is no `.git`. Install with `git clone`.
- To update by hand, close the app, run `git pull` and then `.venv\Scripts\python -m pip install -r requirements.txt` (`.venv/bin/python` on macOS / Linux), and launch again.

- If `activate` fails in PowerShell, use Command Prompt or call `.venv\Scripts\python` directly.
- To open TIFF images, also run `.venv\Scripts\python -m pip install tifffile` (`.venv/bin/python` on macOS / Linux).
- Package versions are not pinned. If something does not work, match the tested versions (Python 3.12.1 / PySide6 6.10.1 / pyqtgraph 0.14.0 / numpy 1.26.4 / pandas 2.2.0 / matplotlib 3.8.2 / Pillow 10.3.0. These are the versions for Python 3.12).
- To try the screens without data, run `python tool.py --demo`.

### macOS / Linux

See the [validation matrix](docs/installer-validation.md) for OS testing status and [detailed installation](#detailed-installation) for terminal setup.

- **Launch**: launch with `./run.sh`. `run.sh` uses `.venv/bin/python` and keeps the bytecode (`__pycache__`) in the repository's `data/pycache`. Running `.venv/bin/python tool.py` directly creates `__pycache__` inside a sync folder when you open an analysis stored there.
- **Terminal**: the app runs inside the Terminal, so keep it open while you use the app (also after an update or a restart). If the app fails to start, the reason is shown in the Terminal, not in a dialog.
- **Keys**: read Ctrl in this README and in the docs as ⌘, and Alt as ⌥ (send is ⌘+Return, chat search ⌘F, previous/next analysis tab ⌘←/→, previous/next dataset ⌥←/→). Inside a text input, ⌘←/→ (start/end of line) and ⌥←/→ (move by word) are taken by the input.
- **Menus**: "Quit" (and "About MyAnalysis…" in the English UI) is in the app menu at the left end of the menu bar ("Python"). The other menus are as described in this README.
- **File access**: the first time you open data in the Documents, Desktop, or Downloads folders, or on an external or network volume, macOS asks whether to allow Terminal to access it; allow it. If you denied it, allow "Terminal" in System Settings → Privacy & Security → Files and Folders.
- **Certificates**: with the python.org build of Python, run **Install Certificates.command** in Applications → Python 3.x once. Without it, the OpenAI-compatible engine over HTTPS fails with `CERTIFICATE_VERIFY_FAILED` (Claude, Codex, and pi are not affected). Homebrew's Python does not need it.
- **Sync drives**: FUSE mounts (macFUSE, FUSE-T, rclone) and network mounts (SMB, NFS, AFP, WebDAV) are treated as sync drives (fragile); everything else (disks such as APFS, and the iCloud, Google Drive, Dropbox, and OneDrive folders) as ordinary disks (→ [docs/troubleshooting_ja.md](docs/troubleshooting_ja.md#同期ドライブでの書き込み)).
- **Claude sub**: the token is kept in the login Keychain (item `MyAnalysis-claude-sub`). macOS may ask for Keychain access when it is saved or read. In sessions that cannot use the Keychain, such as SSH, it shows as "Not set".
- **Linux**: on Debian / Ubuntu, install `sudo apt install git python3-venv libxcb-cursor0` first. The steps are the same as for macOS (`xcode-select`, `scutil`, certificates, and file access are macOS only).

---

## AI engines

Set it up in step 3 of [QuickStart](#quickstart).

- Claude is recommended (it is the most tested). "Claude (VS Code bundled engine)" uses the `claude` command on PATH when the VS Code extension is not found.
- Install a missing Claude, Codex, or pi from **Settings → Backend status… → Install**. No Node.js/npm preparation is needed. Official distributions go into `~/.myanalysis/backends`, including a private runtime for pi. The app detects them immediately without a restart or PATH changes; then use **Log in**. The default Claude entry uses the app-managed copy when no editor extension is found.
- Claude sub (a second Claude account) can also be selected. Paste a token made with `claude setup-token` into the settings dialog (→ [docs/engines_ja.md](docs/engines_ja.md)).
- With the VS Code Codex extension installed and signed in, select "Codex (VS Code extension / CLI)". MyAnalysis prefers an app-managed copy when present, then PATH, then the extension-bundled engine. Explicit custom executable overrides take priority.
- Claude Code, Codex, and pi are meant to be used by logging in to each engine (a subscription to the respective service, or a local llama.cpp server through pi). Pay-per-use API keys are not the intended path and are untested; the app has no API-key setting (only the OpenAI-compatible HTTP engine reads `OPENAI_API_KEY` from `.env`).
- Only Claude Code / Codex / pi can run analyses (execute Python). The OpenAI-compatible HTTP engine can only operate the GUI, such as opening tabs.
- **What to put in the model field**
  - Claude / Codex: can be left empty (that engine's default model). To specify one for Claude, use an alias such as `opus` / `sonnet` / `haiku`. For Claude, the result of **Connectivity check**, `OK (…s / <model name>)`, shows the official model ID, which can be used as is. Both Claude and Codex have suggestions in the dialog, and **Fetch models** in **Settings → Backend status…** adds the newer IDs the engine knows to the suggestions.
  - pi: choose the **Provider** (`openai-codex` / `github-copilot` / `llama.cpp`); the model is an ID shown by `pi --list-models` (the dialog has suggestions; **Fetch models** adds more).
  - OpenAI-compatible HTTP: the server-side model name (the names shown by `ollama list` for Ollama). When empty, `OPENAI_MODEL` in `.env` is used, and if that is also unset, `gpt-4o-mini`, which fails with Ollama and the like.
- Effort (how much it thinks) can be chosen in **Settings → Backend / model settings…** (Claude / Codex / pi; also per chat). Usually leave it at "Default" (→ [docs/engines_ja.md](docs/engines_ja.md#モデルの指定)).

To use an engine other than Claude (Codex / pi / an OpenAI-compatible HTTP server such as Ollama), to change the model per chat, or to write the configuration file by hand, read [docs/engines_ja.md](docs/engines_ja.md).

---

## Datasets

A dataset is a pair of "one folder containing measurement data" and "its name". Registration is per PC.

- **Name**: names containing whitespace, `/`, `\`, or starting with `.` cannot be registered. **Avoid names that contain symbols (`"` `'` `&` `$`) or start with `-`.** They can be registered and opened from the GUI, but agent and CLI commands may treat them as options or break the quoting, so you cannot specify them there.
- **Data format**: any layout (the agent inspects it before reading). A layout where every subfolder contains one CSV file with the same file name (e.g. `data.csv`) can be read as-is by the standard loader.
- **What the app creates in the folder**: `myanalysis.toml` (settings), `meta.json` (for the list view), `analyses/` (analysis modules), `_work/` (outputs, chat history, tab layout). You need write permission on the folder. The app itself does not modify measurement files. The agent is instructed not to modify them, but this is not enforced mechanically.
- **Using a dataset on several PCs via a sync drive**: register it with the same name on each PC. **Do not open the same dataset on two PCs at the same time** (there is no locking between PCs; for the tab layout, and for a chat changed on both PCs, the later save wins). The first send on another PC resends the whole chat history.

To remove a registration, select the dataset in **File → Open dataset…** and press **Remove registration** (this removes it from this PC's registry together with the paths for every host; with R2 sync, the registration on the other PCs is removed too; files in the folder are not deleted). A row shown as "No path on this host" (registered on another PC and synced here) becomes openable once you press **Register path on this PC…** in the same list and select the folder on this PC. To register from the CLI, or to change the output location or read format (`myanalysis.toml`), read [docs/usage_ja.md](docs/usage_ja.md#データセット).

---

## Usage

**Everything the agent produces (figures, code, reports) is saved under the dataset's `_work/` (`figures/`, `code/`, etc.).** The figures shown are usually files saved there.

- The agent uses the Python in `.venv` and may pip install missing packages (such as scipy) into `.venv`.
- Right-click a chat tab → **Close** **deletes** the chat. To keep it, use **Archive**.
- **Ctrl+←/→** switches to the previous/next analysis tab and **Alt+←/→** to the previous/next dataset, wherever the focus is (in a text input, Ctrl+←/→ moves the cursor by word instead).
- **Ctrl+F** (**View → Search chats…**) searches past chats and lists the hits in a new chat tab. With **AI search** on, the agent looks through your chats, sums up what was concluded, and answers follow-up questions (→ [docs/usage_ja.md](docs/usage_ja.md#チャット)).

To view microscope images and the like as in ImageJ (16-bit / multi-dimensional TIFF, LUTs, channel composites), use the image viewer. Ask in the chat, e.g. "open `<file path>` in the image viewer" (the agent opens the image viewer only when asked), or open it from the CLI. For the steps, read [docs/usage_ja.md](docs/usage_ja.md#図ビューアと画像ビューア).

---

## Saving and resuming

- **The tab layout and chats are not saved automatically.** Save them with **File → Save session** or **Save and quit**. After a crash or a forced exit, chats since the last save are lost.
- Closing with unsaved changes asks for confirmation. However, a chat that never became attached to a dataset is not saved, and no confirmation is shown for it (when a chat gets attached: [docs/usage_ja.md](docs/usage_ja.md#チャット)).
- To resume, use **File → Open dataset…** (restores that dataset's tabs and chats) or **File → Restore last session** (opens all datasets that were open at the last save).

What is saved in which file: [docs/usage_ja.md](docs/usage_ja.md#保存データと再開).

---

## Security

- **The agent runs with your user privileges, without asking for confirmation.** By default Claude runs with `bypassPermissions`, Codex without a sandbox, and pi with all tools allowed.
- **Your requests and the data the agent reads are sent to the engine's provider.** The agent also communicates externally through the shell, web search, and so on. MyAnalysis itself sends no telemetry.
- The agent can read `.env` and shell environment variables (API keys, etc.).

To restrict the agent's permissions, read [docs/security_ja.md](docs/security_ja.md) (restricting them breaks GUI operations and analyses).

---

## Optional features

| Feature | Description | Document |
|---|---|---|
| Your own analysis modules | Build an interactive analysis tab from a single Python file. Export PNGs in batch without the GUI | [docs/analysis_module_ja.md](docs/analysis_module_ja.md) |
| CLI | Operate the GUI, register datasets, and run checks from the command line | [docs/cli_ja.md](docs/cli_ja.md) |
| Config sync across PCs | Sync the registry and engine settings between PCs via Cloudflare R2 | [docs/config_sync_ja.md](docs/config_sync_ja.md) |
| Meeting share | Share the analysis view and chat to a remote participant's browser (connecting to outside participants requires Cloudflare setup). **Anyone with the join link can run the agent without approval** | [docs/meeting_share_ja.md](docs/meeting_share_ja.md) |
| Chat recall (experimental) | Finds saved chats by meaning, even when the words differ: **Ctrl+F** gains embedding search and free search (exact + embedding, across all registered datasets), and agents and the AI search can use it too. Enable it from **Settings → Chat recall (experimental)…**: it installs `onnxruntime` and `tokenizers` with pip and downloads a pretrained embedding model (Ruri v3 30m, Apache-2.0) from Hugging Face (checked against sha256 hashes fixed in the app). It runs on the CPU inside the app with no API, no fees and no training or fine-tuning; the index stays on this PC. Off by default | [docs/usage_ja.md](docs/usage_ja.md) |
| Math rendering in the chat | Draws the LaTeX math (`$…$` / `$$…$$`) in chat replies. Install it from **Settings → Math rendering…**: it downloads MathJax (Apache-2.0) and one math font from the npm registry (checked against sha512 hashes fixed in the app) into `~/.myanalysis/mathjax`, and renders with QtWebEngine (included in PySide6). While math is being rendered, one Chromium process runs. Without it, math is shown as LaTeX source | — |

---

## Detailed installation

For terminal installation, use `setup.bat --install-dir C:\Apps\MyAnalysis --no-pause`, or `bash setup.sh --install-dir "$HOME/MyAnalysis" --no-pause` on macOS / Linux. `--no-launch` prepares without opening the GUI. Rerunning setup rechecks actual components, skips usable installations and resumes missing stages. It does not implicitly upgrade healthy Python or Git. Update the app through **Help → Update MyAnalysis**.

Setup reuses saved locations, an existing source checkout and the old home-directory `MyAnalysis` location; use `--install-dir` to select one. Venvs are never moved. ZIP copies, unrelated repositories, unknown directories and user data are preserved.

New installations go to `%LOCALAPPDATA%\Programs\MyAnalysis` on Windows, `~/Library/Application Support/MyAnalysis/app` on macOS, and `${XDG_DATA_HOME:-~/.local/share}/myanalysis/app` on Linux. The installer itself may be opened from a sync folder.

Manual setup requires ordinary 64-bit Python 3.11+ (python.org on Windows), Git, and Git Bash on Windows. New Intel Mac environments use Python 3.11–3.13. If macOS Git is missing, run `xcode-select --install` and wait for the OS installer to finish.

```bat
cd /d %USERPROFILE%
git clone https://github.com/atakalive/MyAnalysis.git
cd MyAnalysis
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
run.bat
```

macOS / Linux:

```sh
cd ~
git clone https://github.com/atakalive/MyAnalysis.git
cd MyAnalysis
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./run.sh
```

A complete environment requires no network, pip or administrator authentication on rerun. Closing the monitor does not terminate an active OS installer; finish it before rerunning. Dependency conflicts and detection timeouts do not trigger replacement. Logs are shown on screen and stored under `%LOCALAPPDATA%\MyAnalysis\setup`, `~/Library/Application Support/MyAnalysis/setup`, or `${XDG_STATE_HOME:-~/.local/state}/myanalysis/setup` respectively. Pinned downloads and testing status are recorded in the [validation matrix](docs/installer-validation.md).

---

## Troubleshooting

| Symptom | What to do |
|---|---|
| No window appears with `run.bat` | A dialog shows the cause. If Python is too old, there is only the dialog (nothing is logged). Otherwise a traceback is left in `data/logs/gui-crash-*.log` (logs at warning level and above go to `data/logs/myanalysis.log`). If it says "A required package is missing", run the command shown in the dialog (it names the full path of the Python in `.venv`), or run setup.bat again. `MyAnalysis environment is missing` means `.venv` does not exist (run setup.bat, or redo step 1 of QuickStart). To see details, activate the venv and run `python tool.py` |
| `'py' is not recognized as an internal or external command`, or `py -3` fails with `Unable to create process` | The launcher may be missing or point to a removed Python. Rerun `setup.bat` to detect or prepare python.org Python. Store builds are excluded; see [detailed installation](#detailed-installation). |
| The chat says "No AI engine is selected, so nothing can be sent" | No AI engine is configured → step 3 of [QuickStart](#quickstart) |
| `[error: RuntimeError('Claude Code engine not found…')]` | Install the Claude Code extension or the `claude` command and sign in (→ [AI engines](#ai-engines)). Or point to `claude` with `[claude_code].bin` in `llm_backend/config.toml` or the `CLAUDE_CODE_BIN` environment variable |
| The chat shows `[error: …]` | Expired authentication, rate limits, etc. Send again, or log in to the engine again |
| No window appears with `./run.sh` (macOS / Linux) | Read the Terminal and `data/logs/gui-crash-*.log`, then rerun `bash setup.sh` to inspect and resume missing stages. For manual repair see [detailed installation](#detailed-installation). |
| On Linux, `Could not load the Qt platform plugin "xcb"` | Install `libxcb-cursor0` (`sudo apt install libxcb-cursor0` on Debian / Ubuntu) |
| On macOS, `CERTIFICATE_VERIFY_FAILED` | With the python.org build of Python, run Install Certificates.command (→ [macOS / Linux](#macos--linux)) |
| On macOS, a dataset shows "No path on this host" | Check the current name with `python -m llm_bridge host`, and move registrations under an old name with `python -m llm_bridge rename-host <old name>` (you can also add the path with **Register path on this PC…** in **File → Open dataset…**) |
| "Save failed verification" | The sync drive is misbehaving. Common with mounts such as rclone → [docs/troubleshooting_ja.md](docs/troubleshooting_ja.md) (includes the check-and-repair command `doctor`) |

Other symptoms, problems with sync drives, and what to include when reporting a bug → [docs/troubleshooting_ja.md](docs/troubleshooting_ja.md)

---

## Uninstall

1. Close the app and remove its launcher: MyAnalysis in the Windows Start menu, `/Applications/MyAnalysis.app` on macOS, or the `myanalysis` package through the Linux package manager. Removing the `.deb` leaves per-user files.
   On Linux, also remove the launcher created during first-run setup: `${XDG_DATA_HOME:-~/.local/share}/applications/myanalysis.desktop`.
2. If needed, remove the checkout: Windows `%LOCALAPPDATA%\Programs\MyAnalysis`, macOS `~/Library/Application Support/MyAnalysis/app`, Linux `${XDG_DATA_HOME:-~/.local/share}/myanalysis/app`, or the existing location reused by setup. Settings and datasets are separate. Keep needed data before selecting what to remove. Python, Git and existing AI engines are not removed automatically.
3. To restore a dataset folder, delete `myanalysis.toml`, `meta.json*`, `analyses/`, and `_work/`. `analyses/` holds the analysis modules and `_work/` holds the chat history and outputs.

To also remove the engines' conversation records and the R2 / Cloudflare settings, read [docs/usage_ja.md](docs/usage_ja.md#アンインストールの詳細).

---

## Limitations

- Tested on Windows 11 only (validation status → [macOS / Linux](#macos--linux)).
- An analysis tab keeps its data in memory while it is open. Opening many large datasets puts pressure on memory.
- In the Japanese UI, some displays remain in English (→ [display language](docs/usage_ja.md#表示言語)).
- Details → [docs/usage_ja.md](docs/usage_ja.md#制限事項の詳細)

---

## For developers

For developing MyAnalysis itself (structure, tests, hot reload, conventions), see [docs/development_ja.md](docs/development_ja.md). Conventions for AI coding agents are in [CLAUDE.md](CLAUDE.md).

---

## License

MIT License ([LICENSE](LICENSE))
