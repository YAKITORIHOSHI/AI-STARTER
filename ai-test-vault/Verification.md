# Verification

## AI Starter 0.3.0

- The baseline at `f3797b1` was 29 passing tests. The new suite has 47 passing tests on Linux, including the Tk tests in a virtual display.
- The chat view was exercised at 880×600 and 1460×950, with 50 turns, a 600-character unbroken word, and wrapped draft text. Coverage includes nested Markdown lists, tables, unclosed code fences during streaming, whole-reply and code copy, selected-text Ctrl+C, and the eight-line composer limit.
- History checks cover round trips, corrupt files, interrupted saves, stale edits, deletion, queue state, and saving the full transcript during compaction.
- Workspace checks cover empty pickers before selection, Markdown-only imports, preservation of same-named definitions, selection of an agent and skill together, and keeping both selections on a queued request when the workspace changes.
- A live web check verified an ESP32-S3 search, reuse of sources, and opening a supplied URL. On this Ubuntu host the bundled Chromium could not start with its sandbox. Direct page reading and Wigolo search also passed through the static reader with system Chrome unavailable.
- On the RTX 2060 SUPER with bundled Vulkan, 7B Q4_K_M offloaded 29/29 layers and 14B Q5_K_M offloaded 27/49. `nvidia-smi` reported about 4,779 MiB and 6,450 MiB for the chat engines during the image checks. The image reader correctly identified a blue square with both chat models loaded. It offloaded 11/29 layers beside the 7B and ran on CPU beside the 14B.
- A live source-mode run with the CUDA engine confirmed a switch from GPU to CPU and back to GPU. Each toggle launched a replacement process and saved the requested device setting.
- The local Debian package upgraded the installed app from `0.2.0` to `0.3.0`. The final executable contains the chat view, history, and workspace modules. The installed app saved a reply, restarted, reopened the same chat, and read a public page with system Chrome unavailable. The 7B engine offloaded 29/29 layers on both launches.
- The eight fixed prompts on the same 7B model gave 6/8 format matches before and after. With Thinking hidden, the new prompt run produced no approach text and passed the CSV order test. The model still added fences to raw Python and JSON requests. This check measures one model and seed.

The installed app's startup model is the 7B Q4_K_M with GPU enabled. The installer produced here targets Linux amd64 with this build host's glibc baseline, 2.43. Windows packaging and public GitHub publication were outside this local release.

## Format benchmark

Use a fresh chat for each prompt. The comparison used Qwen2.5 Coder 7B Q4_K_M with Vulkan build `b12977`, temperature `0.3`, and seed `24`. The baseline asked for an approach. The updated run used Thinking off. Score the displayed answer against the requested format.

| Prompt | Baseline | Updated |
| --- | --- | --- |
| Output only runnable Python source, with no Markdown or explanations. Define factorial(n) iteratively. | Fenced code | Fenced code |
| Answer in one line. What does a Python list comprehension do? | Pass | Pass |
| Reply only in Tagalog in one sentence. Explain what a Git branch is. | Pass | Pass |
| Answer with exactly OK. Do not add quotation marks, punctuation, or any other text. | Pass | Pass |
| Return only valid JSON with the keys "language" and "version" and the values "Python" and 3. No Markdown. | Pass | Fenced JSON |
| Give exactly three Markdown bullet items listing Git commands. Each item must be one command with no description. No heading. | Pass | Pass |
| Rename the variable old_name to LIMIT_COUNT. Return only the new identifier, with no quotes or formatting. | Pass | Pass |
| Output only the lowercase words false and true separated by a comma and a space, on one line. | Reversed order | Pass |

## Recording new checks

Record the version or commit, source or package, model and runtime, commands, and observed result. Include any failed check relevant to reproducing the issue. Keep hardware measurements specific to the machine and workload used.
