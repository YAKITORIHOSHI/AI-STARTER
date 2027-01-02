# Architecture

## Desktop and inference

`run_qwen_chat.sh` starts `qt_starter.py` using the repository virtual environment when present. `ChatWindow` owns the Qt application state, active conversation, and message queue. `Task` uses `QThread` and queued signals for model preparation, replies, downloads, and updates. `ChatView` owns the transcript and composer. `starter_ui.py` supplies the two Qt palettes and modal dialog surfaces.

`LocalModel` starts a `llama-server` child process, waits for its health endpoint, reads optional reasoning effort levels from `/props`, and streams reply chunks. Linux uses a temporary Unix socket. Windows uses a loopback port and a per-launch API key. GPU settings apply when starting the child, so a change reloads the active model. The vision reader is a separate local model that starts on the first image request.

## Reply lifecycle

1. On send, the app saves the user message and a pending or queued reply record. Queued requests keep their attachment paths, workspace, skill catalog or selection, agent selection and reasoning effort.
2. The worker evaluates the prompt and web intent. The model planner receives the embedded pre-skill when it helps select a global or workspace skill or search query. The worker then reads the applicable local references and web excerpts. For local workspace turns it can request structured search, read, edit, create or run actions from `workspace_tools.py`. An approval signal carries a diff or argument list to the GUI. The worker checks cancellation while it waits. Results feed back into the local planner and final answer.
3. The reply prompt carries both the embedded pre-skill and post-skill, along with relevant workspace guidance and evidence. The worker counts prompt tokens, compacts older turns when needed, and sends streamed text to the Qt view. A `QTimer` batches Markdown rendering.
4. The app records the visible answer, sources, generation speed and final status. It ignores separate reasoning deltas and strips leading `<think>` and `<plan>` blocks. Older history files can still contain an undisplayed approach. A `length` finish offers **Continue**, which carries forward the exact end of the previous answer even if earlier turns are compacted.

## Local data

| Data | Location |
| --- | --- |
| Source-mode models | `AI-Model/` in the repository |
| Installed models | `AI Starter/AI-Model/` below the platform data directory |
| Global skills and agents | `AI Starter/global/.agents/skills/` and `AI Starter/global/.agents/agents/` below the platform data directory |
| General history | `AI Starter/history/` below the platform data directory |
| Workspace history | `AI Starter/.workspace-cache/` below the platform data directory, keyed by the workspace's resolved path |
| Shared preferences and workspace list | `AI Starter/settings.json` below the platform data directory |
| Last loaded model | `last-model.json` inside the active model directory |

The platform data directory is `$XDG_DATA_HOME` or `~/.local/share` on Linux and `%LOCALAPPDATA%` on Windows. A saved chat has a complete `messages` list plus `context.summary` and `context.turns` for model input. Writes replace a temporary JSON file atomically. A write based on an older copy is rejected if another window updated or deleted the chat.

Open **Settings** to import Markdown instructions into the global library or the active workspace. Both roots use the same importer and catalog reader. Imports go to `.agents/skills/<name>/SKILL.md` or `.agents/agents/<name>.md`. The picker also scans recognized instruction directories within the chosen workspace. A selected agent provides guidance to the local model. A selected or automatically matched skill provides reference text.
