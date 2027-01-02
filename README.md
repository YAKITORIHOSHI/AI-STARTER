# AI Starter

AI Starter is a PySide6 desktop chat app for local GGUF models. It saves conversations locally and supports Markdown replies, queued messages, file attachments, automatic web research, and global or workspace skills and agents.

![AI Starter's smoke-blue workspace showing a code answer and generation speed](assets/chat-preview.png)

## Install

Get your installer from the [latest GitHub release](https://github.com/YAKITORIHOSHI/AI-STARTER/releases/latest).

- **Windows x64**. Run the setup executable, then open **AI Starter** from Start or the desktop shortcut.
- **Linux amd64**. Open the Debian package with your package installer, or run `sudo apt install ./ai-starter_<version>_amd64.deb`. Then open **AI Starter** from your applications menu.

Both packages include the app, a local inference engine, and the browsing tools. GGUF model weights download separately through the model library.

## Start a conversation

1. Open **Model library**, choose a model, and select **Download and load**. **Qwen2.5 Coder 7B Q4_K_M** uses about 4.4 GiB of disk space and fits on GPUs with 8 GB of VRAM in typical use. Use **+ Add GGUF** for a model you already have.
2. Type a message and press Enter. Use Shift+Enter for a new line. Activity appears on the assistant side of the conversation. **Send** becomes **Queue** while the model replies. **Stop** ends the active reply. Unavailable controls dim until you can use them again.
3. AI Starter asks the model to reply in Markdown. Select text in your prompt or the assistant’s reply and press Ctrl+C. When the reply finishes, use the three-dot reply menu for **Copy reply** or the **Copy code** link on a code block. Ctrl+A selects the text in the focused draft or message. Hover the scroll edge to reveal its scroll bar.

Model replies show generation speed in tokens per second when the runtime provides timing or token usage. For stories, try a request such as “Write a story titled ‘The Last Orchard’ with at least 1,000 words.” AI Starter checks the draft length and can continue it twice within the model context. The word count is an estimate. Model quality varies.

AI Starter automatically enables reasoning for chat replies on compatible models and hides the thinking trace. If the model advertises multiple effort levels, a menu beside Skill and Agent shows the supported choices from **LOW**, **MEDIUM**, **HIGH**, **XHIGH** and **MAX**. It starts at the highest available level when you load a model.

Set preferences for response style, language, or format through **Instructions…** in the model library. The title bar shows a sun in light mode and a moon in dark mode. Select the icon to switch themes and save your choice.

## Find and reopen chats

Chats are saved on send and when replies finish, stop, or fail. Open a workspace under **Projects** and select a chat to reopen it. Right-click a workspace to move it to **Pinned** or back to **Projects**. Chats without a workspace appear under **Recents**. Right-click a chat for **Rename**, **Move to workspace** or **Delete**. The move menu shows saved workspaces only, with pinned destinations first. Use **+ Workspace** in the sidebar to add a new folder. Choose **Move to Recents** to return a project chat to General. Moving a chat preserves its transcript and uses the destination folder for future requests. The full transcript stays visible when the app compacts older turns for the model.

Open the three-dot menu on a prompt or its reply and choose **Restore prompt** to start a branch from just before that turn. Edit the restored text in the composer and send it to continue. The original chat remains available. If the current reply reaches the context limit, select **Continue** to pick up where it stopped.

Each workspace folder has its own plain JSON history under `~/.local/share/AI Starter/.workspace-cache/` on Linux. General chats live in `~/.local/share/AI Starter/history/`. On Linux, `$XDG_DATA_HOME` overrides `~/.local/share`. On Windows, both history locations are under `%LOCALAPPDATA%\AI Starter\`. Source and installed copies share the same history. Launching AI Starter again activates the open window.

Open **Settings** to check for updates. Installed copies also check GitHub in the background. Select **Install and restart** in Settings when an update is ready. If an older Ubuntu build reports a `dpkg-deb` error after an automatic restart, quit the app completely and open it from the applications menu before retrying.

## Use the model library

![AI Starter's light model library showing an example download at 67% and the hardware acceleration control](assets/app-preview.png)

The library lists the Qwen Coder downloads in [AI-LINKS](AI-LINKS) and shows which files are on disk. Select **Download and load** for a listed model, or **+ Add GGUF** to register a model already on your computer. You can pause and resume a download. **Uninstall model** frees the disk space used by a model in the app library. For GGUFs in other folders, **Remove from library** removes the entry and keeps the original file.

**Use HARDWARE ACCELERATION** starts enabled when `llama-server` reports a supported GPU and there is no saved preference. Changing it saves your choice and reloads the active model immediately. The Windows and Debian packages include a Vulkan engine. When only part of a model fits in available VRAM, the GPU handles the layers that fit and the CPU handles the rest. The sidebar shows the split. Downloads show a percentage when the total size is known. A moving wave indicates work with no measured percentage.

AI Starter restores the last successfully loaded model when you reopen the app. To use a different engine such as a CUDA build, set `AI_STARTER_LLAMA_SERVER` to its executable path before starting AI Starter.

## Work with local files

Select **+ Workspace** to add a directory and start a chat there. Workspace groups and pins are saved across launches. Opening a workspace chat makes its files and instructions available alongside your global skills and agents. Name a relative path such as `src/main.py` to prioritize that file.

In a workspace, try “Search this project for SAMPLE_MS and show the line numbers” or “Change SAMPLE_MS in src/sensor.cpp from 5000 to 2500 and run the tests.” The local model can request up to six actions per turn. Reads and searches run automatically. You review a diff before each file change and the exact argument list before each command. Cancel declines the proposal and stops further actions for that turn. Earlier changes remain saved.

**Review commands carefully.** They start in the workspace with your account permissions and can access the network or files outside the folder. There is no command sandbox. The app requests a stop after 60 seconds or excessive output. Stopping a command cannot undo its effects. File and command output may appear in the saved chat.

Select **+ Attach** to include up to eight images or documents in a message. Select an attachment chip to remove it before sending. AI Starter reads text files, source code, CSV, DOCX, and PDFs with selectable text. The first image downloads the optional Qwen3-VL reader weights, which use about 2.3 GB of disk space. Attachment processing runs on your computer.

Queued messages run in order and keep their attachments, workspace, skill, agent and reasoning effort.

### Use global and workspace skills and agents

Open **Settings** and select **Add skill…** or **Add agent…** in the **Global** row. Choose a Markdown (`.md`) file. AI Starter saves a copy under `AI Starter/global/.agents/` in your app data folder and selects it in the composer. You can use it in General and in any workspace.

When you have a project open, the **Workspace** row imports files into that project only. Skills go in `.agents/skills/<name>/SKILL.md` and agents in `.agents/agents/<name>.md`. AI Starter also finds definitions in `.claude`, `.codex`, `.github`, or the project's `skills` and `agents` folders.

Use the menus beside **Attach** to change your selection. Choices marked **Global** stay selected across chat switches. If names overlap, you can select either copy. **Auto skill** prefers the workspace copy when names match. Choose **No skill** or **No agent** to clear a selection. Global instructions do not give General chats access to workspace files or commands.

## Look up web sources

Ask AI Starter to search, provide a URL with a request to read it, or ask for current information such as the latest release or today's weather. The **Web sources** section below the assistant's reply links to the verified pages. When comparing model numbers, AI Starter looks up each one and tells you when it cannot verify a source. After a lookup, say “on the internet” to search the same topic again. After a sourced reply, ask “Source?” for the exact links or “Tell me more” for a follow-up using those pages. Include “answer offline” to keep a request offline.

For an exact lookup, try “Search: Arduino UNO R4 WiFi. Name its main microcontroller.” AI Starter sends the search keywords to the provider and keeps the full question for the local model. “Try again” repeats a lookup. In a reopened chat, “Tell me more” reads the saved links again because history stores links and titles without the page text.

AI Starter tries Wigolo first and checks a fallback provider if it cannot read a relevant result. If Chromium cannot start with its sandbox, the app reads static text directly. The links let you check the model's answer against the pages it received.

## Run from source

Install Python 3.10+ and `llama-server`, then install the Python requirements, which include PySide6. For browsing, install Chrome or run `python -m playwright install chromium`.

```bash
python3 -m pip install -r requirements.txt
./run_qwen_chat.sh
```

The source launcher uses a workspace `.venv` when available. Downloaded source-mode models live in `AI-Model`.
To use the GPU from source, put a GPU-enabled `llama-server` build on your PATH.

## Project notes

Open `ai-test-vault` in Obsidian for the project architecture, release verification, and AI handoff. [Project vault](ai-test-vault/Welcome.md)

VIBE-CODED
