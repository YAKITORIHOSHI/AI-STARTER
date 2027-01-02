# AI Handoff

AI Starter is a PySide6 desktop app for running local GGUF models. Version `0.6.0` adds reviewed workspace actions, smoke-blue menus and themes, generation speed, story length checks and a single desktop instance per data directory. Run `./run_qwen_chat.sh` from the repository root to use the source checkout.

Version `0.6.3` fixes Ubuntu library paths after automatic restarts, rounds the window and popup menus, and keeps sidebar highlights out of the tree indentation. Move destinations come from Pinned and Projects. Use **+ Workspace** to add a folder.

Version `0.6.2` adds global skills and agents to General and workspace chats. Settings offers Global imports in every chat and Workspace imports inside a project. Auto skill prefers the workspace copy for matching names.

Version `0.6.1` updates the composer, hardware status and progress displays. Chat requests enable reasoning automatically. The composer shows effort levels only when the loaded template offers a choice. Disabled controls dim, Send becomes Queue during replies, and the library shows hardware acceleration, the GPU/CPU layer split and segmented progress.

```bash
./run_qwen_chat.sh
.venv/bin/python -B -m unittest discover -s tests
xvfb-run -a -s '-screen 0 1600x1000x24' .venv/bin/python -B -m unittest discover -s tests
```

The Qt tests default to offscreen rendering. On Linux, run `QT_QPA_PLATFORM=xcb xvfb-run -a .venv/bin/python -B -m unittest discover -s tests` to exercise the X11 platform plugin.

## Where to start a change

| Task | Read first |
| --- | --- |
| Reply behavior and local inference | `qwen_chat.py` |
| Desktop state, background tasks, model loading, queue, and cancellation | `qt_starter.py` |
| Transcript, copy controls, attachments, or composer | `chat_view.py`, `starter_ui.py` |
| App icon and screenshot assets | `assets/ai-starter.png`, `assets/ai-starter.ico`, `README.md` |
| Saved messages and compacted model context | `chat_history.py` and the history methods in `qwen_chat.py` |
| Workspace file actions and command execution | `workspace_tools.py`, `LocalModel.workspace_actions`, `Task.approve` |
| Whether a message should use the web | `chat_routing.py` |
| Search results, public URLs, and page extraction | `web_browser.py` |
| Finding and importing global and workspace skills and agents | `workspace_instructions.py`, `ChatWindow.refresh_instructions` in `qt_starter.py` |
| Models, saved device preferences, and downloads | `model_library.py`, `AI-LINKS` |
| Version, installers, and update behavior | `APP_VERSION`, `packaging/build.py`, `app_updates.py`, `runtime_env.py`, `.github/workflows/release.yml` |

## State to carry forward

- `0.2.0` installations predate this work. Verify the installed version separately from the source checkout when behavior looks different.
- On the RTX 2060 SUPER, the 7B Q4_K_M model offloaded all 29 layers. Start there when testing on this machine. The 14B file and the image reader can use a mix of GPU and CPU layers.
- Explicit searches bypass model query rewriting. “Source?” lists saved links. Reopened requests for details reread those sources. Replies default to Markdown and honor explicit raw-output requests. See [[Verification]] for the live checks.
- The sidebar lists workspace chats under **Pinned** or **Projects** and general chats under **Recents**. Opening a chat applies its directory to the model's local references. Use **Restore prompt** in either message menu to branch before the turn and edit the original prompt.
- When recording a new result, include the app version, model, runtime, and whether you used the source or installed app. Keep private conversations and model files in their existing local directories.

For changes that affect multiple areas, read [[Architecture]] and [[Decisions]] before editing. For installer work, use [[Release Runbook]].
