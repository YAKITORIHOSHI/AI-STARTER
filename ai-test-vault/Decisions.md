# Decisions

## Python decides when to look up web information

`needs_web` permits an explicit lookup, a request to read a URL, a freshness signal, or a clear follow-up immediately after a sourced reply. The planner can write a query and select a relevant project skill. The gate keeps greetings, local work, and calculations offline by default. A request such as “search it” makes the intent explicit. Offline wording takes precedence.

Retrieved page text is labeled as reference material in the latest prompt. That placement helps the model use fetched content when the user includes a URL. The web layer filters for relevant public pages and the transcript labels verified sources. Reopening history restores source links, titles, and the conversation context.

When the browser cannot start with its sandbox, the app keeps the same public URL and redirect checks and extracts text with a static HTML parser. Wigolo still supplies search results in that case.

## Scope skills and agents to the selected workspace

The pickers start empty and use Markdown files from the chosen workspace. An import creates a project-local copy and preserves same-named definitions. A queued request keeps the original selection so changing the workspace only affects later messages.

## Keep the displayed transcript independent of model context

Compaction summarizes older context to make room to reply. History preserves the displayed messages, attachment names, approach, and sources. The saved model context has its own summary and recent turn list. A chat switch clears queued prompts and current attachment chips. History files are plain JSON so both source and installed runs can read them.

## Keep the Tk text transcript

The redesign embeds user bubbles and copy controls in the Tk transcript. It preserves text selection, Markdown, and streaming without introducing a second UI framework. Markdown redraws are throttled during generation, and the final update renders immediately.

## Save device choice independently of model load

When the runtime reports a GPU, GPU use defaults on for a fresh setup. A saved choice stays in effect. The app reloads the current model on toggle and reports the actual offloaded layer count. Packaged builds bundle Vulkan. `AI_STARTER_LLAMA_SERVER` selects an alternate executable such as the local CUDA build.
