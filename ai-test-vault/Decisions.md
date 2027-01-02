# Decisions

## Python decides when to look up web information

`needs_web` permits an explicit lookup, a request to read a URL, a freshness signal, or a clear follow-up immediately after a lookup. Python extracts explicit search terms so the model cannot replace the requested subject. For freshness requests the planner may propose keywords that preserve the subject. It can also select a relevant global or workspace skill. The gate keeps greetings, local work, and calculations offline by default. Offline wording takes precedence.

Short prompts such as “on the internet” and “try again” repeat a lookup. A follow-up reuses verified pages or retries a failed search. “Source?” returns the original URLs directly. Reopened chats retain only titles and URLs, so a request for more detail rereads those links through the public reader and checks search results against the saved subject. The renderer shows the resulting sources or the lookup failure from the app.

Retrieved page text is labeled as reference material in the latest prompt. That placement helps the model use fetched content when the user includes a URL. The web layer filters for relevant public pages. The transcript displays the links below the completed reply. Reopening history restores source links, titles, and the conversation context.

The system prompt describes the app's browsing capability. A standalone capability question gets a direct app response, including after a failed web lookup. A capability question followed by a lookup request is removed from the search keywords. Explicit lookup wording includes the typo “seach.” Searches for a specific part number start with the identifier. Comparisons check each distinct part number separately and report incomplete source coverage before generating a reply.

Wigolo proposes search results first. When none yields a readable matching page, Yahoo! JAPAN supplies additional links through the guarded HTTP reader. Playwright renders fetched pages with the Chromium sandbox enabled. The static parser handles extraction when the browser cannot start. Comparisons share the remaining time across model numbers. Compact ESP32 variant names and pin counts are normalized before searching. When an exact board cannot be verified, the app distinguishes family documentation from board specifications. Single-part lookups reserve time for related product-family pages when an exact match is unverified. Web excerpts preserve table rows and prioritize dated version records for release questions.

## Keep replies repeatable and respect the requested format

Streaming uses seed 24 at temperature 0.3. Fiction requests use temperature 0.75 and a repetition penalty of 1.12. A minimum word request can trigger up to two continuations in the same answer. Changing the runtime, context or retrieved pages can still change the answer. Markdown is the default. For raw-output requests the app removes a single enclosing code fence from the completed reply before saving it.

Enable thinking for every generated chat answer, including story continuations. Keep the trace out of the transcript. Use the loaded chat template’s advertised effort levels, default to the highest supported choice and hide the selector if fewer than two choices exist. Internal tasks such as structured tool routing and compaction use separate settings.

## Share global instructions and keep project instructions local

Settings imports a Markdown copy into the global library or the open workspace. The composer shows global definitions in all chats and adds definitions from the current workspace. Global choices have a “ · Global” suffix in the menus and saved prompts. Existing workspace names remain unchanged. Only global selections carry across workspace switches. Both copies remain selectable when names overlap. Auto skill matches the original name and prefers the workspace copy. A queued request keeps its selected paths and the workspace at send time. Importing instructions grants no file or command access.

The app bundles its pre-skill and post-skill with the model prompt. The pre-skill guides request interpretation and planning. The post-skill checks the reply against the request and gathered evidence. Both apply in general chats and workspace chats.

## Keep the displayed transcript independent of model context

Compaction summarizes older context to make room to reply. History preserves the displayed messages, attachment names and sources. The saved model context has its own summary and recent turn list. A chat switch clears queued prompts and current attachment chips. History files are plain JSON so both source and installed runs can read them.

The sidebar remembers workspace folders and groups chats by absolute directory. Pinning moves a workspace between **Projects** and **Pinned** and saves the preference in `settings.json`. General chats appear directly under **Recents**. Selecting a group starts a fresh chat and keeps the unsent draft. Selecting a saved chat loads that group's directory and refreshes its skill and agent catalog. **Restore prompt** in either message menu branches before the selected turn and rebuilds model context from that prefix. Historical attachment names remain in saved messages.

## Use PySide6 for the desktop and background tasks

Qt text widgets provide selection in prompts, replies, and the composer. The three-dot menus provide prompt restoration and reply copying. Markdown rendering batches redraws while streaming and flushes the final update immediately. `QThread` tasks report model, reply, download, and update events with queued signals. The existing inference protocol and file formats also support previously saved data.

Both themes use smoke-blue surfaces and contrasting primary controls. Reply actions and generation speed appear once streaming ends. Right-click a chat to rename, move or delete it. Move destinations mirror Pinned and Projects, excluding the current workspace. Move to Recents is a separate action. Only **+ Workspace** opens the directory picker. The title-bar toggle changes the active palette in place and persists the choice. Its icon shows the current palette (sun for light, moon for dark). The accessible label describes the action. Unavailable controls dim in both themes. The progress bar shows measured percentages or a wave that animates when Qt permits motion. The app and installer share the blue and violet icon.

The Qt title bar and dialogs use the platform's window management. Scrollbar gutters reserve space and reveal the thumb on pointer entry. Live activity sits below the transcript on the assistant side while a reply is in progress.

## Save device choice independently of model load

When the runtime reports a GPU, GPU use defaults on for a fresh setup. A saved choice stays in effect. The app reloads the current model on toggle and reports the actual offloaded layer count. **Use HARDWARE ACCELERATION** retains the existing `use_gpu` setting. Automatic fitting splits layers between the GPU and CPU when VRAM is limited. Packaged builds bundle Vulkan. `AI_STARTER_LLAMA_SERVER` selects an alternate executable such as the local CUDA build.


## Review workspace changes and commands

Only a structured planner response can request a tool. Chat prose and code fences never execute. Built-in reads and searches use the active workspace. Each write needs approval of a specific diff and a fresh check of the file. Commands require separate approval of the argument list. They run with the user’s normal OS permissions, including access outside the working directory. Declining an action ends the tool loop.

A lock under the platform data directory prevents a duplicate instance. A local Qt socket requests activation. The Unix updater launches its replacement after releasing the lock. On Linux, use `runtime_environment()` for the restart and for package tools. Restore the original library search path and remove any copies of the PyInstaller bundle directory left by older restarts. The application quit handler cancels and joins worker threads before Qt destroys their parent window.
