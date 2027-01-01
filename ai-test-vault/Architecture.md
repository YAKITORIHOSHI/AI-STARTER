# Architecture

## Desktop and inference

`run_qwen_chat.sh` starts `qwen_chat.py` using the repository virtual environment when present. `ChatWindow` owns the Tk application state, active conversation, message queue, and the worker update loop. `ChatView` owns the transcript and composer. `StarterTheme` supplies the Tk styles and modal dialog surfaces.

`LocalModel` starts a `llama-server` child process, waits for its health endpoint, and streams reply chunks. Linux uses a temporary Unix socket. Windows uses a loopback port and a per-launch API key. GPU settings apply when starting the child, so a change reloads the active model. The vision reader is a separate local model that starts on the first image request.

## Reply lifecycle

1. On send, the app saves the user message and a pending or queued reply record. Queued requests keep their attachment paths, workspace, skill catalog or selection, and agent selection.
2. The worker reads local references, evaluates web intent, and gathers any applicable web excerpts. The worker reports results through a queue. Tk rendering and state changes run on the UI thread.
3. The worker counts prompt tokens, compacts older model turns when needed, and uses the remaining context for the reply. The view redraws streaming Markdown about every 150 ms and renders the final buffer immediately.
4. The app records the visible answer, approach, sources, and final status. A `length` finish offers **Continue**, which carries forward the exact end of the previous answer even if earlier turns are compacted.

## Local data

| Data | Location |
| --- | --- |
| Source-mode models | `AI-Model/` in the repository |
| Installed models | `AI Starter/AI-Model/` below the platform data directory |
| Shared history | `AI Starter/history/` below the platform data directory |
| Shared preferences | `AI Starter/settings.json` below the platform data directory |
| Last loaded model | `last-model.json` inside the active model directory |

The platform data directory is `$XDG_DATA_HOME` or `~/.local/share` on Linux and `%LOCALAPPDATA%` on Windows. A saved chat has a complete `messages` list plus `context.summary` and `context.turns` for model input. Writes replace a temporary JSON file atomically. A write based on an older copy is rejected if another window updated or deleted the chat.

Workspace definitions live with the project. Imports go to `.agents/skills/<name>/SKILL.md` or `.agents/agents/<name>.md`. The picker also scans recognized instruction directories within the chosen workspace. A selected agent provides guidance to the local model. A selected or automatically matched skill provides project reference text.
