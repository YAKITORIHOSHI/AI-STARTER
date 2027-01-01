# AI Handoff

AI Starter is a Python and Tk desktop app for running local GGUF models. Version `0.3.0` adds saved chats, a redesigned transcript and composer, automatic web routing, GPU preference persistence, and continuation for replies that fill the context window. The normal entry point is `./run_qwen_chat.sh` from the repository root.

```bash
./run_qwen_chat.sh
.venv/bin/python -B -m unittest discover -s tests
xvfb-run -a -s '-screen 0 1600x1000x24' .venv/bin/python -B -m unittest discover -s tests
```

Use the last command on Linux to exercise the Tk tests in a virtual display. The ordinary unit test command can skip GUI cases on a headless machine.

## Where to start a change

| Task | Read first |
| --- | --- |
| Reply behavior, model loading, queue, or cancellation | `qwen_chat.py` |
| Transcript, copy controls, attachments, or composer | `chat_view.py`, `starter_ui.py` |
| Saved messages and compacted model context | `chat_history.py` and the history methods in `qwen_chat.py` |
| Whether a message should use the web | `chat_routing.py` |
| Search results, public URLs, and page extraction | `web_browser.py` |
| Finding and importing workspace skills and agents | `workspace_instructions.py` |
| Models, saved device preferences, and downloads | `model_library.py`, `AI-LINKS` |
| Version, installers, and update behavior | `APP_VERSION`, `packaging/build.py`, `app_updates.py`, `.github/workflows/release.yml` |

## State to carry forward

- `0.2.0` installations predate this work. Verify the installed version separately from the source checkout when behavior looks different.
- On the RTX 2060 SUPER, the 7B Q4_K_M model offloaded all 29 layers. Start there when testing on this machine. The 14B file and the image reader can use a mix of GPU and CPU layers.
- The reply format depends on the model. The eight-prompt check found that Qwen could still add Markdown fences around requested raw output. See [[Verification]].
- When recording a new result, include the app version, model, runtime, and whether you used the source or installed app. Keep private conversations and model files in their existing local directories.

For changes that affect multiple areas, read [[Architecture]] and [[Decisions]] before editing. For installer work, use [[Release Runbook]].
