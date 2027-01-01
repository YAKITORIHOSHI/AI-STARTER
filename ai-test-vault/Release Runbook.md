# Release Runbook

Use `APP_VERSION` for the source version. `packaging/build.py` uses that version by default. The GitHub release workflow passes the version tag explicitly and builds Debian and Windows installers.

Update the release notes in `.github/workflows/release.yml` and push a `v<version>` tag at the tested commit. The **Desktop release** workflow publishes the latest GitHub release once both installers pass their launch checks. Verify both assets appear before announcing the release.

## Build and verify on Linux

```bash
.venv/bin/python -B -m unittest discover -s tests
xvfb-run -a -s '-screen 0 1600x1000x24' .venv/bin/python -B -m unittest discover -s tests
.venv/bin/python -B packaging/build.py \
  --llama /path/to/llama-vulkan-release.tar.gz \
  --browsers /path/to/playwright-browsers \
  --wigolo /path/to/wigolo
```

The package is written to `release/ai-starter_<version>_amd64.deb`. The build checks that the chat view, history, and workspace instruction modules are inside the executable archive. Check the Debian metadata and launch the extracted or installed app with a display. For distribution, build on the release workflow's Ubuntu baseline so the bundled Python runtime targets that system's library versions.

```bash
dpkg-deb -I release/ai-starter_0.5.3_amd64.deb
sudo apt install ./release/ai-starter_0.5.3_amd64.deb
dpkg-query -W ai-starter
ai-starter
```

After installing, load a model and send a message. Check the model and layer count in the sidebar and the installed version in **Settings**. Reopen Settings during an update check, then verify the title-bar theme toggle and workspace groups after restart. On NVIDIA hardware, `nvidia-smi` shows the inference process while it runs.

The Windows build uses Inno Setup and the Windows Vulkan archive. The tagged workflow verifies installer launch and shortcuts on Windows. The current Linux verification is recorded in [[Verification]].
