# AI Starter

AI Starter is a desktop chat app for local GGUF models. It saves conversations locally and supports Markdown replies, queued messages, file attachments, automatic web research, and workspace skills and agents.

![AI Starter showing grouped chat history, a right-aligned user message, and a Qwen reply with copy controls](assets/chat-preview.png)

## Install

Get your installer from the [latest GitHub release](https://github.com/YAKITORIHOSHI/AI-STARTER/releases/latest).

- **Windows x64**. Run the setup executable, then open **AI Starter** from Start or the desktop shortcut.
- **Linux amd64**. Open the Debian package with your package installer, or run `sudo apt install ./ai-starter_<version>_amd64.deb`. Then open **AI Starter** from your applications menu.

Both packages include the app, a local inference engine, and the browsing tools. GGUF model weights download separately through the model library.

## Start a conversation

1. Open **Model library**, choose a model, and select **Download and load**. **Qwen2.5 Coder 7B Q4_K_M** uses about 4.4 GiB of disk space and fits on GPUs with 8 GB of VRAM in typical use. Use **+ Add GGUF** for a model you already have.
2. Type a message and press Enter. Use Shift+Enter for a new line. **Send** queues messages while the model replies, and **Stop** ends the active reply.
3. Replies render Markdown automatically. Use **Copy** on a reply or code block, or select reply text and press Ctrl+C. If the reply reaches the context limit, select **Continue** to pick up where it stopped.

Use **Thinking** to control whether the model is asked for a visible approach. Set preferences for response style, language, or format through **Instructions…** in the model library.

## Find and reopen chats

Chats are saved on send and when replies finish, stop, or fail. Select a chat under **Today**, **Yesterday**, or **Older** to reopen it. Use **Rename** or **Delete** on the selected chat. The full transcript stays visible when the app compacts older turns for the model.

History is stored as plain JSON in `~/.local/share/AI Starter/history/` on Linux, or under `$XDG_DATA_HOME` when set. On Windows it is stored in `%LOCALAPPDATA%\AI Starter\history\`. Source and installed copies use the same history directory.

Installed copies check GitHub for updates. Select **Install and restart** when an update is ready.

## Use the model library

![AI Starter's model library showing the Qwen Coder downloads, the Use GPU toggle, and custom instructions](assets/app-preview.png)

The library lists the Qwen Coder downloads in [AI-LINKS](AI-LINKS) and shows which files are on disk. Select **Download and load** for a listed model, or **+ Add GGUF** to register a model already on your computer. You can pause and resume a download. **Uninstall model** frees the disk space used by a model in the app library. For GGUFs in other folders, **Remove from library** removes the entry and keeps the original file.

**Use GPU** starts enabled when `llama-server` reports a supported GPU and there is no saved preference. Changing it saves your choice and reloads the active model immediately. The Windows and Debian packages include a Vulkan engine. The sidebar shows how many layers are on the GPU and when available VRAM limits offloading.

AI Starter restores the last successfully loaded model when you reopen the app. To use a different engine such as a CUDA build, set `AI_STARTER_LLAMA_SERVER` to its executable path before starting AI Starter.

## Work with local files

**Workspace…** opens a folder picker. Ask about the project or name a relative path such as `src/main.py` to prioritize that file. AI Starter reads excerpts from supported local files in the selected folder. Use **Clear** beside the workspace button to remove the selection. The workspace applies to the current app session.

Select **+ Attach** to include up to eight images or documents in a message. Select an attachment chip to remove it before sending. AI Starter reads text files, source code, CSV, DOCX, and PDFs with selectable text. The first image downloads the optional Qwen3-VL reader weights, which use about 2.3 GB of disk space. Attachment processing runs on your computer.

Queued messages run in order and keep their attachments, workspace, and skill and agent choices.

### Use workspace skills and agents

Select a workspace to populate **Skill** and **Agent**. **Auto-select skill** can choose a relevant skill from that workspace. Choose an agent to apply its instructions to the local model's reply.

**Add skill…** and **Add agent…** accept Markdown (`.md`) files and copy them into the selected workspace. Skills are stored in `.agents/skills/<name>/SKILL.md` and agents in `.agents/agents/<name>.md`. AI Starter also finds existing definitions in `.claude`, `.codex`, `.github`, or the workspace's `skills` and `agents` folders.

## Look up web sources

Ask AI Starter to search, provide a URL with a request to read it, or ask for current information such as the latest release or today's weather. Verified pages appear under **Web sources**. After a sourced reply, you can ask “Source?” or “Tell me more” to use those pages again. Include “answer offline” to keep a request offline.

If Chromium cannot start with its sandbox, AI Starter uses Wigolo for search and reads static text from public pages directly.

## Run from source

Install Python 3.10+, Tk, and `llama-server`, then install the Python requirements. For browsing, install Chrome or run `python -m playwright install chromium`.

```bash
python3 -m pip install -r requirements.txt
./run_qwen_chat.sh
```

The source launcher uses a workspace `.venv` when available. Downloaded source-mode models live in `AI-Model`.
To use the GPU from source, put a GPU-enabled `llama-server` build on your PATH.

## Project notes

Open `ai-test-vault` in Obsidian for the project architecture, release verification, and AI handoff. [Project vault](ai-test-vault/Welcome.md)

VIBE-CODED
