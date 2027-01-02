# Forge · development checkout

Does the lesson transfer? Run controlled adapter experiments with a controller and a separate worker.

[Resonance source](https://gitea.evelynn.dev/binary-star-labs/resonance) · [Release notes](RELEASE.md)

For the architecture and data contracts, open `docs/architecture.md` and
`contracts/README.md` at the matching commit. Standalone ZIPs omit those files.

The Unraid controller owns experiments; the KDE neon worker owns the GPU. One source tree, two independent installs. No paid endpoint, external telemetry service, live Observatory connection, automatic promotion or deployment. See RELEASE.md for the synthetic-only 0.2.1 pilot. Development builds still report 0.2.1; use the same revision on both machines.

**Development importer:** use a reviewed Distillery ZIP. `synthetic:false` marks personal or mixed material, not permission to publish it. Use a trusted local worker and keep datasets and derived artifacts outside the checkout. Do not include credentials. Treat workers as trusted operators. Only the train/eval rows and experiment settings go to the agent, never the lineage file or a Distillery credential. Worker returns evaluation generations and adapter artifacts. Distillery withdrawal is NOT synchronized: manually withdraw the matching bundle ID here too.

**Introduced in 0.2.0: Recovery** is separate from personality training. No dataset, teacher model, GPU or conversion script needed for recovery. Install the controller and CPU worker below first. Update controller and desktop together (new wire version); finish any 0.1.0 jobs before switching, back up state, use fresh pilot directories and keep the prior release for rollback. Do not resume 0.1.0 jobs on 0.2.1.

## 1 · Unraid controller

Start in apps/forge in a clean checkout or a new standalone directory. Keep dotfiles. Use Docker Compose v2, a local pool outside mover activity and a separate writable folder (not /mnt/user, SMB or NFS). Edit env.example values in a **new .env**. Set a unique random OWNER_PASSWORD of at least 16 printable ASCII characters, for example the output of openssl rand -hex 24. Do not post the password or rendered config. Docker administrators can read it. Replace pool name and IDs as needed; verify using id nobody. Example only for a fresh directory:

    umask 077
    cp -n env.example .env
    # edit .env now; do not proceed without a password
    install -d -m 0750 -o 99 -g 100 /mnt/cache/appdata/forge/data
    docker compose config -q
    docker compose up -d --build
    docker compose ps
    curl -fsS http://127.0.0.1:8767/health

One process per database. Controller needs neither GPU nor Docker socket. On the desktop open an SSH tunnel to the server and leave it running throughout the pilot:

    ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8767:127.0.0.1:8767 USER@UNRAID

Browse to http://127.0.0.1:8767 as owner. Use this exact URL for the agent too. HTTP Basic is not encryption; do not expose this port publicly. For a permanent installation use authenticated TLS with a trusted certificate or a managed tunnel. A reverse proxy must forward Authorization, allow 16 MiB uploads, disable event buffering and preserve access restrictions. Agent accepts --ca /absolute/path/to/ca.pem at pairing; no insecure TLS switch.

## 2 · KDE neon desktop, CPU first

On the desktop, copy `apps/forge` from a clean checkout of the same revision or extract the matching standalone archive. The service files expect `requirements.txt` and `deploy/` directly under `~/forge`. Never copy the controller’s `.env` or data to the worker. Use Python 3.12 or 3.13 on Linux x86-64 with venv, pip and several GB free. Only the desktop needs the trainer. In a terminal:

    cd ~/forge
    umask 077
    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m pip install torch==2.8.0+cpu --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple
    python -m pip install -r training.txt
    python -m pip check
    python -m forge.worker probe

In Workers, generate a single-use code (valid 5 min, replaces previous). At the prompt paste the code, **not** the owner password.

    python -m forge.worker pair http://127.0.0.1:8767 --name training-desktop
    python -m forge.worker mode manual
    python -m forge.worker run

Run in the foreground for the first pilot. The worker is outbound-only and disabled by default. Never run the worker as root. Keep ~/.local/share/forge/config.json private (key inside). Revoke misplaced credentials in Workers; stop the agent and archive its config securely before pairing again. Only one agent per home and one job per agent. Use one agent per desktop in this release.

## 3 · Five-minute functional rehearsal

1. In **Datasets**, choose **Add lamp & keyboard sample**. Alternatively, export invented train and eval examples from **different works** in Distillery and use **Import export**. Check the bundle ID and origin. A training-only ZIP can be catalogued but is ineligible for training. Forge rejects repeated prompts after case folding and whitespace normalization, missing lineage, source overlap between splits and bad checksums. Check related works and near duplicates upstream.
2. Workshop → Tiny Qwen3, revision fixture-v1, LoRA, default settings. Queue. A job waits until a compatible worker accepts it. Manual accepts one job and disables itself. In Experiments check final step count and losses. Tiny is random, byte-based, CPU-only and deliberately emits token IDs: this proves plumbing, **not** conversational quality.
3. Blind reviews → vote on each held-out prompt (tie is valid). The hidden ordering reveals after the last vote. Compare base, prompted base, adapter and prompted adapter. Notes and votes persist. Registry → download, verify SHA-256 against the UI, select a version then revert to base. Selection is per exact model/revision; reselect any prior eligible version to roll back. No runtime changes. Never load untrusted archives.
4. Copy settings into a new run with more steps. Try pause, resume, checkpoint and hibernate. Pause holds VRAM; hibernate checkpoints at a safe boundary, exits the process and releases memory. Wait for sleeping AND verify the process is gone before gaming. Resume from Experiments and re-enable the worker. Cancellation invalidates the lease and stops the child at next contact, not necessarily immediately. No automatic retries of failed training; inspect the private log and copy settings for a fresh job.
5. Test controller recreation, a dropped tunnel, worker restart and restoration with synthetic data. Confirm an expired job becomes interrupted, not silently reassigned. Confirm withdrawal blocks all dependent jobs, exports and selections. Withdrawal is irreversible in this library; use disposable fixtures.

## Recovery · optional one-time setup per file pair

Use only a trusted local, unmodified GGUF and the exact public upstream Hugging Face model commit used to make it. A quant name alone is NOT model provenance. Check the publisher's conversion metadata first. Do not guess the latest commit. The desktop must be able to keep reading the GGUF and every numbered shard at the original path. Use the first shard, not the multimodal projector or a draft model. The first registration downloads reference safetensors over the network; this is not a teacher run. There is no automatic deployment.

**Choose one registration command** on the paired desktop in the activated environment. Replace COMMIT_SHA with the 40-character upstream model revision and the example path with yours. Do not put a controller password in this command. Stop the worker before staging; restart after. To register additional quantizations, give multiple paths after --recover (one first shard per quantization). Files are hashed; registration and each job can take a while.

    # Qwen4-35B-A3B: include the low-bit routed experts; large reference download.
    python -m forge.worker cache Qwen/Qwen4-35B-A3B COMMIT_SHA --experts --recover "/path/to/model-Q4_K_M-00001-of-00002.gguf"

    # Compact alternative, or a Qwen3 smoke test
    python -m forge.worker cache Qwen/Qwen4-35B-A3B COMMIT_SHA --recover "/path/to/model-Q4_K_M-00001-of-00002.gguf"
    python -m forge.worker cache Qwen/Qwen3-4B-Instruct-2507 COMMIT_SHA --recover "/path/to/qwen3-Q4_K_M.gguf"

- **Qwen4 expert preset (experimental):** includes gate, up and down per routed expert plus full attention and shared experts. Rank fixed at 4 for size. For the inspected public layout, budget ~70 GiB of reference shards in total plus the GGUF, ample staging space and at least 4 GiB of working disk. Estimated output ~604 MiB; reserve runtime memory too. 30,720 routed matrices is a long CPU job. Use a recent llama.cpp with 3-D expert LoRA support. Test without MoE caching or tensor fusion optimizations first; verify the adapter is actually applied.
- **Compact Qwen4:** ~15 GiB reference shards in the inspected layout. Skips routed experts. On Unsloth UD-Q4_K_M the 160 compact projections are all Q8_0, so do not expect it to fix the lower-bit experts. Neither preset touches linear attention, PLE, embeddings, routers, output head or draft layers. Qwen4 is not available for supervised fine-tuning in this release.
- **Qwen3 dense:** targets standard attention and MLP projections on the two existing models. Caches the normal training snapshot.
- **Recognized file profiles:** Q4_K_M (preferred), Q3_K_M, Q3_K_S, Q2_K and IQ2_XXS. Actual per-tensor types can differ. Nonstandard mapping, missing shards, unsupported encodings, mismatched shapes or suspicious residuals stop the job. No automatic substitution. Paths stay local; the controller receives pair metadata and checksums. Keep the source weights, target manifest under targets/, and checkpoint files private and unchanged.

**In the dashboard:** start the worker, open Recovery, confirm the file pair, keep the suggested rank and click Queue recovery. Use Manual mode for one job. Experiments shows progress by tensor. Pause is checked between expert slices, hibernation resumes at the last complete tensor. Recovery → Completed corrections provides a ZIP with adapter.gguf, job.json and report.json. No blind votes are required because this contains no generations; it cannot be promoted as a personality adapter.

**Try separately in an isolated llama.cpp test:** extract the adapter and compare the same exact base GGUF without and with the extra arguments `--lora-scaled /path/to/adapter.gguf 1.0`. Use matching context, template, sampling and unseen prompts. Only then try a separate personality adapter. Removing the flag removes the correction. Never reuse a correction on a different file or merge it into an unquantized model. A lower weight error is NOT an accuracy score. Retain the original model as the control.

## 4 · Optional KDE controls (after successful foreground run)

Stop the foreground worker before starting the service. Install only into unused paths. Review existing units first. The user service assumes ~/forge, a running tunnel or HTTPS, and ~/.local/share/forge. The tray is optional and independent.

    mkdir -p ~/.config/systemd/user ~/.config/autostart
    cp -n deploy/forge-worker.service ~/.config/systemd/user/
    systemctl --user daemon-reload
    systemctl --user enable --now forge-worker
    systemctl --user status forge-worker
    # optional tray, run in a graphical session
    .venv/bin/python -m pip install PyQt6
    .venv/bin/python -m forge.tray
    # optional autostart after verifying the tray
    cp -n deploy/forge-tray.desktop ~/.config/autostart/

Change mode from the tray or via .venv/bin/python -m forge.worker mode MODE:

- manual = accept the next matching job once; available = accept continuously.
- disabled = no new jobs; hibernate current work at the next safe point.
- idle = require the KDE ScreenSaver D-Bus idle counter (gdbus, defaults to 15 minutes). Probe returning -1 means unsupported and blocks idle training. Check both active and idle behavior on the real desktop before relying on it.
- scheduled = desktop local hours, start inclusive / end exclusive (defaults 01–06; overnight supported). Losing eligibility requests hibernation. Mode changes are read live; edit other config only with the agent stopped. Closing the tray does not stop the worker. Service shutdown: systemctl --user disable --now forge-worker.

## 5 · RX 9070 XT gate — do together, not part of the CPU test

Do not change drivers based on this guide. First record /etc/os-release, uname -r, groups, ls -l /dev/kfd /dev/dri/renderD*, and worker probe. Check the [AMD compatibility matrix](https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityrad/native_linux/native_linux_compatibility.html) against the actual Ubuntu base, kernel and amdgpu driver. KDE neon is not a separately certified target. Check available disk (allow at least 50 GiB for build and staging), VRAM, group permissions and temperatures. No privileged container, no chmod workarounds. Docker access itself is powerful; only use an existing trusted local Docker setup. If unavailable, stay on CPU.

Candidate image: PyTorch 2.8.0 + ROCm 6.4 wheels, isolated training subprocess. **Not validated on this host.** Agent remains native with the CPU rehearsal environment. Build locally from ~/forge, inspect the reported render node and substitute it for renderD128. The one-off GPU check must show HIP, the expected GPU, BF16 and a successful allocation before enabling GPU jobs.

    docker build -t forge-training:0.2.1 -f Dockerfile.training .
    RENDER=/dev/dri/renderD128
    docker run --rm --network=none --cap-drop=ALL --security-opt=no-new-privileges \
      --user "$(id -u):$(id -g)" --device /dev/kfd --device "$RENDER" \
      --group-add "$(stat -c %g /dev/kfd)" --group-add "$(stat -c %g "$RENDER")" \
      --entrypoint python forge-training:0.2.1 -c 'import torch;print(torch.version.hip,torch.cuda.get_device_name(),torch.cuda.is_bf16_supported());print(torch.ones(4,device="cuda",dtype=torch.bfloat16))'

Stop if any check fails. Do not enable unknown hardware. The agent reads AMD kernel sysfs telemetry (edge temperature, busy, VRAM, power when available) without an AMD SMI dependency. It picks the AMD render node with most VRAM. Check it matches the discrete card. Temperature missing or at limit blocks new GPU jobs. Default 80 °C edge requests hibernation, not a hardware thermal safeguard. Retain hardware protections. Check the worker and actual GPU load before unattended use.

Choose a reviewed 40-character commit in the official model's Hugging Face history, check license and expected files, then explicitly stage public model weights. Requires network and disk; no private dataset goes to the Hub. Do not give the controller a Hub token. Supervised jobs support `Qwen/Qwen3-4B-Instruct-2507` and `Qwen/Qwen3-8B` in addition to the CPU fixture. Qwen4 staging is for recovery only. Example:

    .venv/bin/python -m forge.worker cache Qwen/Qwen3-4B-Instruct-2507 COMMIT_SHA

Stop agent; edit **only** gpu to true in the existing private JSON, keeping docker true, qlora false and mode disabled. Start the worker. In Workers verify staged revision. In Workshop use that exact SHA, 4B LoRA, one epoch, rank 8, length 512, accumulation 1 and synthetic sample. Set manual. Verify actual GPU/VRAM usage, held-out generation, metrics, checkpoint recovery and the artifact. Hardware estimates are heuristics, not reservations. No silent truncation or fallback. Start 8B only as a later QLoRA experiment after explicit 4-bit forward/backward validation and setting qlora true locally. The CPU fixture is never a substitute for these checks.

For supervised personality jobs, GGUF conversion is optional and **native only** in this release. A separately verified native ROCm environment with the training dependencies, compatible llama.cpp convert_lora_to_gguf.py and its dependencies is required. Configure docker false and converter as the trusted absolute script path locally; never enter commands in the web UI. Verify converted adapter against a GGUF derived from the identical base revision, not a different Qwen variant. Do not connect it to OpenClaw until approved. To avoid conversion while piloting, simply review and export the PEFT archive. See RELEASE.md for boundaries.

[Licensing](LICENSING.md) · Software: AGPL-3.0-only · Documentation: CC BY-SA 4.0
