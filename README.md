# AI Starter

AI Starter is a desktop chat app for local GGUF models. It supports Markdown replies, queued messages, file attachments, web research with sources, automatic MCU Flasher skill selection, and context compaction.

![AI Starter's conversation view showing a local Qwen reply with a Markdown code block, message composer, and chat controls](assets/chat-preview.png)

## Install

Get your installer from the [latest GitHub release](https://github.com/YAKITORIHOSHI/AI-STARTER/releases/latest).

- **Windows x64**. Run the setup executable, then open **AI Starter** from Start or the desktop shortcut.
- **Linux amd64**. Open the Debian package with your package installer, or run `sudo apt install ./ai-starter_<version>_amd64.deb`. Then open **AI Starter** from your applications menu.

Both packages include the app, a local inference engine, and the browsing tools. GGUF model weights download separately through the model library.

## Start a conversation

1. Open **Model library**, choose a model, and select **Download and load**. Use **+ Add GGUF** for a model you already have.
2. Wait for the model to load, type a message, and press Enter. Try “Show me an Arduino Uno R4 example that blinks the built-in LED and explain how it works.”
3. Use **Attach files** to ask about your own code or images. Turn on **Browse web** when you want sources.

Installed copies check for new GitHub releases and download the matching installer. Select **Install and restart** when an update is ready. Save anything you want to keep from the current chat before restarting.

## Use the model library

![AI Starter's model library showing the available Qwen Coder downloads, Use GPU toggle, and app update control](assets/app-preview.png)

The library lists the Qwen Coder downloads in [AI-LINKS](AI-LINKS) and shows which files are on disk. Select **Download and load** for a listed model, or **+ Add GGUF** to register a model already on your computer. You can pause and resume a download. **Uninstall model** frees the disk space used by a model in the app library. For GGUFs in other folders, **Remove from library** removes the entry and keeps the original file.

Turn on **Use GPU** in the model library, then load or reload your model. The Windows and Debian installers include Vulkan support and use your installed graphics driver. The sidebar shows how many layers are on the GPU. A large model can run across the GPU and CPU if it exceeds available VRAM. Leave the toggle off to run on the CPU.

Select **Attach files** to include up to eight images or documents in a message. AI Starter reads text files, source code, CSV, DOCX, and PDFs with selectable text. The first image downloads the optional Qwen3-VL reader weights, which use about 2.3 GB of disk space. Attachment processing runs on your computer.

**Send** stays available during a reply. Waiting messages run in order and carry their own attachments. The activity bar shows the current task. Use **Thinking** to show or hide the model's visible approach. **Browse web** authorizes web lookups, and explicit search requests can also open public sources.

The MCU Flasher skill picker reads the skills from a local `PROJECT MCU Flasher by Naph - Stable Release` checkout next to the source folder, or in Downloads for the installed app.

## Run from source

Install Python 3.10+, Tk, and `llama-server`, then install the Python requirements. For browsing, install Chrome or run `python -m playwright install chromium`.

```bash
python3 -m pip install -r requirements.txt
./run_qwen_chat.sh
```

The source launcher uses a workspace `.venv` when available. Downloaded source-mode models live in `AI-Model`.
To use the GPU from source, put a GPU-enabled `llama-server` build on your PATH.

VIBE-CODED
