# Verification

## AI Starter 0.6.3

- All 105 Linux source tests passed offscreen and under X11 with Xvfb. Verified saved destinations, pinned ordering, separate Move to Recents, sidebar indentation in both themes and window corners across maximize and restore. X11 can change window state without a resize event.
- Ubuntu 26.04 reproduced the package reader error on the published 0.6.2 Debian package when the saved library path included the application bundle. Its liblzma lacked XZ_5.4. With the corrected environment the real checksum and dpkg-deb metadata checks passed. The test simulated the apt-get handoff without changing the installation.

## AI Starter 0.6.2

- All 100 tests passed on Linux offscreen and under X11 with Xvfb. Checked global imports from Settings, restart, prompt restoration, matching workspace names, automatic selection priority and short prompt labels. Inspected Settings and both chat types in the smoke-blue themes at 880×600.
- On CPU, the installed Qwen2.5 Coder 7B Q4_K_M produced `ORBIT BLUE42` in General and a temporary workspace. The global agent supplied the prefix and the global skill supplied the code. Both files were imported into a temporary library.

## AI Starter 0.6.1

- All 97 tests passed offscreen and under X11 with Xvfb on Linux. Inspected both palettes at 880×600 and 1024×710, including the effort selector beside Stop and Queue, disabled controls and progress displays. The README screenshots use sample data.
- The installed 14B Q5_K_M session reported 27 of 49 layers on the GPU. A separate Vulkan b12977 run with little free VRAM used CPU for all 49 layers and answered a calculation.
- With reasoning separation enabled, Qwen2.5 Coder 7B Q4_K_M answered a calculation and searched a workspace. Its template advertised no selectable effort. A test template on the bundled server verified all five values through `/props` and `/apply-template`. No native five-level model was available to assess differences in reasoning.

## AI Starter 0.6.0

- Linux source passed all 92 tests offscreen and under X11 with Xvfb. The smoke-blue chat and model library were inspected at 1024×710 and the composer with Stop visible at 880×600. Two consecutive launches with temporary settings verified that a second process requested activation, exited and left the first process to quit cleanly with a running worker.
- The Ubuntu report for an earlier installed run contained the Qt fatal error “QThread: Destroyed while thread is still running”. The quit path cancels and joins workers. Old Ubuntu reports are left in place.
- Source with Qwen2.5 Coder 7B Q4_K_M and llama-server b12977 on CPU edited a temporary Python file, ran it with exit code 0 and found the changed line by searching for `print`. Review each proposal. In an earlier run the model proposed malformed Python. Project search uses the existing 256-directory scan, takes up to 30 matches and skips files over 2 MB. Reads and edits use UTF-8. Commands have a 60-second timeout and limited output. The command process has the user's permissions.
- With the same 7B model on CUDA (29/29 layers), a request for a titled fantasy story of at least 1,000 words produced a completed draft of approximately 1,804 words at 60.4 tokens/s. The original sampling settings repeated paragraphs. The fiction settings reached a natural stop. This is a single-model observation.

## AI Starter 0.5.5

- This release includes the 0.5.4 changes. The 0.5.4 workflow was canceled before publication to include the checkbox redesign.
- Source checks on Linux cover label clicks and keyboard toggles for Use GPU and Thinking. A visual check at 880×600 with Qt offscreen showed the checked, unchecked, focused and disabled states in light and dark mode. No model was needed for these UI checks.

## AI Starter 0.5.4

- On Linux, all 79 tests passed with `.venv/bin/python -B -m unittest discover -s tests` and with `QT_QPA_PLATFORM=xcb xvfb-run -a` before the same command. Xvfb required a session that could connect to the virtual display.
- The source Qt app used the existing Qwen2.5 Coder 7B Q4_K_M with CUDA llama-server b12977, 29/29 layers on GPU, and temporary history. An Arduino UNO R4 WiFi search saved three sources. After reopening the chat, “Source?” returned those exact URLs. After reopening again, “Tell me more” loaded the page text and gave additional board details.
- Using the installed Vulkan runtime with the source worker and the same model, a Kotlin lookup initially returned an older version despite retrieving the release history. After prioritizing dated rows, the response matched the published entry and date in [Kotlin release history](https://kotlinlang.org/docs/releases.html). Two identical raw JSON requests produced the same valid JSON after final reply formatting. These checks cover this model and runtime combination. Results can change with the available pages.
- The source worker with Qwen2.5 Coder 7B Q4_K_M, Vulkan b12977 and the packaged Wigolo binary tested “Can you search the full specs of an ESP32S3-OCTAL with 44pins?” with Thinking enabled. The original search missed the product family. A generic pinout page also mentioned both Octal and 44 pins, so the revised matcher checks the model name in the heading. The rerun returned two Espressif sources, summarized the chip and explicitly marked the exact board unverified.

## AI Starter 0.5.3

- All 69 tests passed on Ubuntu and Windows in the [release workflow](https://github.com/YAKITORIHOSHI/AI-STARTER/actions/runs/53185787337). Ubuntu also passed the X11 tests. GitHub published both platform installers after checking the Debian app launch and the Windows install and relaunch.
- The official Debian package upgraded a local 0.5.0 installation to 0.5.3. The updater selected the correct asset on both platforms and verified the downloaded Debian package against GitHub's SHA-256 digest.
- The installed Linux app reopened a saved chat and pinned another workspace while the chat remained active. A live lookup for `ESP32-DevKitC-1` with Qwen2.5 Coder 7B on Vulkan loaded 29 of 29 GPU layers and displayed Espressif's guide below the completed response. Both theme choices persisted, and Settings opened and closed.

## AI Starter 0.5.2

- Windows passed the test suite and the Inno Setup install and launch check. Ubuntu passed the offscreen tests. The X11 check failed because Qt's `xcb` plugin also needs `libxcb-shape0`. Version 0.5.3 includes that dependency in the Debian package and verifies X11 before building.

## AI Starter 0.5.1

- All 69 tests passed on Linux with both the offscreen and X11 Qt platform plugins. Checks cover workspace pinning and history scope, reference links below the completed reply, the prompt menu position, theme persistence, and the wrapped model card at 880×600.
- GitHub Actions stopped before publishing. Ubuntu lacked the Qt EGL library and the Windows skill test compared an abbreviated temp directory path with its canonical path. Version 0.5.2 installs the Linux libraries before testing and resolves the Windows test fixture path.

## AI Starter 0.5.0

- All 67 tests passed with the PySide6 X11 platform plugin. The Qt checks cover persistent workspace groups, opening a chat with its originating directory and skills, theme persistence, queued replies, both restore menus, and copying Markdown and code.
- A real pointer drag selected and copied a prompt. Escape dismissed the message menu. The Send button remained inside the composer through 130 resizes from 880 to 1,460 pixels wide with a reply in progress.
- The installed Qt app persisted both theme choices and opened Settings. Qwen2.5 Coder 7B loaded all 29 layers on the GPU. The exact prompt “Hey can u search for ESP32-DevKitC-1 full specs?” retrieved Espressif's Arduino board guide under **Web sources** and returned specifications drawn from it.
- The Debian package contains PySide6 Qt Core, Gui, and Widgets with X11 and Wayland platform plugins. The desktop and Windows icon assets use the blue and violet A. Windows runtime verification remains open.

## AI Starter 0.4.4

- All 69 tests passed on Linux with Xvfb. Coverage includes closing and reopening Settings during an update, preserving a ready installer, and keeping the empty composer out of selection while allowing real draft text and newlines to be selected.
- Send stayed fully inside the composer through 130 resize steps between 880 and 1,460 pixels wide, with Stop and the live web status visible. The status appears on the assistant side below the transcript. The README screenshots show the current sidebar and chat history design.
- The exact prompt “Search for full SPECS on github or google: ESP32-DevKitC-V1” returned related Espressif documentation in a live source run. The app could not verify the exact V1 designation. The fallback deadline regression covers an exact lookup that expires before related pages can be checked.
- The installed Debian app opened Settings and completed all three live lookup checks with Qwen2.5 Coder 7B. The V1 query returned related Espressif pages, the V4 search returned the official guide, and the Kotlin answer used the published 2.5.0 release and its date. The desktop app then launched with the saved 14B selection and offloaded 27 of 49 layers to the GPU. Windows runtime verification remains open.

## AI Starter 0.4.3

- All 66 tests passed on Linux. The packaged model planner received the pre-skill before choosing references, and the reply instructions applied both embedded skills without requiring a workspace.
- The selected history row stayed visible at 880×600. Settings accepted Markdown imports for both a workspace skill and an agent, and kept those controls disabled when no workspace was selected. A contrasting surface behind the modal confirmed visibility through all four corner cutouts.
- The installed app opened Espressif’s V4 guide through search and found related Espressif documentation for a lookup that used the spelling “seach” and the unverified V1 designation. The Kotlin check found the release page, but the model mistook a planned release for a published one. Version 0.4.4 preserves the dated release rows in web excerpts.

## AI Starter 0.4.2

- All 62 tests passed on Linux with Xvfb. Native X11 input verified that the Restore prompt menu dismisses on a composer click, a click outside the window, and Escape. Choosing Restore still invokes the selected prompt.
- The two sidebar cards match the surrounding rail at their rounded corners. Both cards render in full at 880×600 and 1200×790. The refreshed README previews and installed Linux icons use the new orange, red, and white A on black glass.
- The installed Debian build loaded Qwen2.5 Coder 7B with 29 of 29 GPU layers on Vulkan. The ESP32-DevKitC-V1 lookup reported that it could not verify a source. The follow-up “I though you can browse the internet?” returned the app's browsing capability without adding sources. Opening Espressif's V4 guide returned the official page and identified the revision correctly.
- A separate Playwright check loaded the V4 guide with the Chromium sandbox enabled. The Windows icon was checked at 16, 24, 32, 48, 64, 128, and 256 pixels. Windows runtime verification remains open.

## AI Starter 0.4.1

- All 60 tests passed on Linux. The chat checks cover Ctrl+A, caret spacing after clearing a draft, reply-only copy controls, and hover scrollbars that preserve the transcript width.
- The custom title bar passed move, edge resize, minimize, maximize, and restore checks with Xfwm. The delete confirmation displayed one title and canceled safely. The installed app opened with its themed frame under GNOME.
- Two workspaces with the same folder name retained separate histories across three launches. Restoring a prompt opened a new branch with the original prompt in the composer and left the original response on disk.
- The installed build repeated the ESP32 comparison after “On the internet.” It retrieved Espressif's V4 guide and marked V1 unverified. Playwright rendered static page text with its sandbox enabled. The 7B model returned a fenced Python block and loaded 29 of 29 layers on the GPU.
- The README screenshots were recaptured at 1200×790. The chat and library layouts were also checked at the minimum 880×600 size.

## AI Starter 0.4.0

- All 55 tests passed on Linux with a virtual display. Screenshots covered the empty chat, a populated chat, and the model library at desktop and minimum sizes. Tested blank-area clicks, reply selection, Markdown table wrapping and copying, and horizontal scrolling for wide tables.
- The installed Debian app ran Qwen2.5 Coder 7B with 29 of 29 layers on the GPU. It confirmed its web capability, found Espressif's V4 guide, marked the V1 designation unverified, and returned a fenced Python code block.
- The rename dialog worked with desktop motion enabled and with reduced motion. The README previews and packaged app icon use the orange, white, red, and black theme.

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
