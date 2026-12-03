---
name: clean-axi
description: >
  Transparent PC optimization CLI tool for storage hygiene, built-in disk mapping,
  old-file LZMA cold archiving, RAM and hidden background process auditing, startup app control,
  optional/bloatware Windows services review, and unused app auditing.
  Use when the user asks to clean their laptop/PC, free up RAM, fix a slow PC, check hidden
  background apps or startup programs, disable bloatware or unused services, check disk space
  without external disk analyzers, clean caches/build artifacts safely via Recycle Bin, compress SDKs with NTFS LZX,
  archive old personal files when no external SSD is available, move folders with Directory Junctions,
  or relocate cache environment variables.
  Returns token-efficient TOON or table output.
---

# clean-axi

`clean-axi` is a Windows-focused PC optimization CLI tool covering storage hygiene, built-in disk mapping, single-file LZMA cold archiving, RAM and silent background process auditing, startup management, optional service review, and safe folder migration.
It returns token-efficient TOON output designed for AI agents as well as formatted human tables.

Run globally:

```sh
clean-axi <command> [flags]
```

---

## Non-Negotiable Safety Guardrails

Follow these guardrails before proposing or executing any storage or RAM action:

1. **Always start read-only.**
   Run `status`, `lock list`, `map`, `scan`, `audit-apps`, and `audit-ram` before suggesting any deletion, move, or startup change.
2. **Always preview before changing state.**
   Run `--dry-run` on `clean`, `compact`, `backup`, `archive`, `cold-archive`, `compress-sql`, or `startup` and get explicit user confirmation first.
3. **Respect the persistent locklist (`[LOCKED]`).**
   Never delete or overwrite locked files, and never remove a lock pattern unless the user explicitly asks.
4. **Keep deletion reversible by default.**
   `clean`, `backup --delete-source`, `archive`, `cold-archive --remove-originals`, and `compress-sql --delete-original` default to the Windows Recycle Bin.
   Never pass `--permanent` unless the user explicitly requests permanent deletion.
5. **Never auto-uninstall apps.**
   `audit-apps` is strictly read-only.
   Present bloatware and unused app candidates to the user and let them decide which ones to remove.
6. **Never auto-kill processes or auto-disable system services.**
   `audit-ram` is strictly read-only and never terminates running processes or alters Windows services.
   Only toggle reversible current-user startup entries (`clean-axi startup disable "<name>" --dry-run`) after explicit user approval, and present Admin service changes as advisory commands for the user to confirm.

---

## 4-Phase Guided PC Cleaning & Optimization Playbook

Use this workflow whether the user knows exactly what they want or asks generally ("clean my laptop", "optimize my RAM", "why is my PC slow?").

### Phase 1: Full Read-Only Discovery + Top-5 Storage Sneak Peek

Gather complete disk and memory visibility using built-in scanning without external disk analyzers:

```sh
clean-axi status
clean-axi lock list
clean-axi map --preset system --depth 2 --top 5 --format toon
clean-axi scan --format toon
clean-axi audit-apps --format toon
clean-axi audit-ram --format toon
```

- Run only the subset relevant if the user asked specifically about RAM only (`audit-ram`) or storage only (`status`, `lock list`, `map`, `scan`), or run all of them for a full PC checkup.
- **Always include a concise 3-5 line "Biggest Storage Consumers (Sneak Peek)"** from `clean-axi map --preset system --depth 2 --top 5 --format toon` in your initial report so the user immediately sees what really fills Drive C: (such as Games, Videos, Documents, or AppData) without information overload.
- At the end of your initial report, proactively offer to explore those large folders or scan old personal files (`clean-axi old-files --format toon`) once quick cache cleanup is done.
- `clean-axi audit-apps` surfaces OEM/Store bloatware and apps unused for `> 90` days while protecting runtimes and drivers (`VC++`, `.NET`, `DirectX`, `Intel/AMD/NVIDIA`).
- `clean-axi audit-ram` reports physical RAM usage, hidden background processes (`bg=true`), Windows Startup entries (Registry Run, Startup folders, non-Windows Logon Scheduled Tasks), and curated optional/bloatware services while protecting core Windows/security processes.

### Phase 2: Adaptive Response Modes (Guided vs One-Shot)

Choose the response style automatically based on how the user prompted you:

- **Mode A - Guided Step-by-Step (Default for general prompts like "clean my laptop", "my PC is slow", "C drive is full"):**
  Avoid dumping 20-40 items and multiple simultaneous questions in one reply.
  1. **System Status (2-3 lines):** Drive C: free/total, RAM used/free, and active `[LOCKED]` patterns.
  2. **Step 1 Safe Action (Transparent & Human-Readable):** State the exact Tier 1 size and list every included item in 1-2 plain-language lines (never opaque IDs like `electron_githubdesktop_app-3_6_6` or a vague "3 GB cache" without saying what is inside), plus a 1-line guarantee (sent to Recycle Bin, does not touch accounts/projects) and any obvious safe startup toggle (such as unused `OneDrive`).
  3. **Sneak Peek (2-3 lines, info only - no decision needed yet):** Briefly mention larger optimization areas available for Step 2 (such as Steam/Games, Tier 2 dev/AI caches, Top unused apps, or old personal files / Cold Archive).
  4. **Single Confirmation Question:** Ask only whether to execute Step 1 first.
  5. **Follow-up Turns (Step 2+):** Only after Step 1 finishes (or if the user asks to inspect deeper), expand one chosen area at a time using the presentation rules below.

- **Mode B - Full Report / One-Shot (Token-Saver for power-user prompts like "full audit", "full report", "audit lengkap", "tampilkan semua sekalian"):**
  Present all buckets cleanly in one structured reply so the user can respond once (for example: "run A and C"):
  - Keep every bucket concise using human-readable names (zero raw internal IDs, capped at Top 5-8 items per bucket).
  - Label each actionable group clearly (`A`, `B`, `C`, `D`) and apply all mandatory presentation rules below.

**Mandatory Presentation Rules (Both Modes):**
  - **Separate Bloatware vs Unused Apps strictly.**
    Never merge preinstalled bloatware candidates and unused productivity/developer apps (`> 90` days) into a single combined list, and show at most the Top 5-8 largest unused apps by default.
  - **Show inactivity duration and confidence for every Unused App.**
    For each unused app, state its size, exact `days_unused`, `last_used` date, and `confidence` (`high`, `medium`, or `low` - noting that `low` means CLI/service apps like databases may still be used without GUI tracking).
  - **Explain deletion impact for every Tier 2 Dev/AI Cache item.**
    Always include the `impact` of deleting each Tier 2 item (for example: re-downloading AI weights, running `pip install` / `uv sync` / `npm install` again, or re-downloading Playwright browsers) and suggest moving via `HF_HOME` / `backup --link` when appropriate.
  - **Always state estimated compression savings upfront and recommend sorting photos/docs.**
    Whenever proposing `compact`, `compress-sql`, or `cold-archive`, show the user the estimated compressed size and estimated MB/GB saved before asking confirmation.
    For old photos, videos, and mixed documents (`Documents`, `Pictures`, `Videos`, `Downloads`), always recommend **sorting and deleting unneeded files first or moving them to Cloud/external drive**, especially when `old-files` reports low lossless compression savings (`< 35%`).
    When the user wants to keep uncertain old folders neatly without an external SSD, offer `cold-archive` to bundle them into 1 structured `.tar.xz` archive (`Documents/`, `Pictures/`, etc. plus `manifest.txt`).
  - **Never accept a blanket "yes" for Tier 2, Unused Apps, or Old Files.**
    A general confirmation may execute Tier 1 safe items only; Tier 2 caches, Unused Apps, and `cold-archive` targets require the user to confirm specific items.
  - **Proactively recommend system optimizations when relevant:**
    - Run `clean-axi audit-python` if the user has Python projects; if `uv` is not installed and heavy global packages or duplicate `.venv` folders exist, recommend `uv` (`winget install astral-sh.uv`) for zero-copy hardlinked environments.
    - Recommend disabling preinstalled Store/OEM bloatware (`audit-apps`) and silent startup/background RAM hogs (`audit-ram`) when detected.
    - Suggest built-in Windows hygiene when applicable (`Storage Sense`, `wsl --shutdown` when `vmmem` holds heavy RAM, or `DISM /Online /Cleanup-Image /StartComponentCleanup` if Windows update cache grows large).

### Phase 3: Action Decision Matrix (Storage, Old Files, RAM, Startup & Services)

Use this decision matrix to guide the user clearly on every category:

| Finding Type | Tier | Recommended Action | Command / Guidance |
| :--- | :--- | :--- | :--- |
| Temp, CrashDumps, Zoom/Discord logs, Spotify/Steam/Shader caches | **Tier 1 (Safe)** | Delete to Recycle Bin | `clean-axi clean --all --dry-run` then `clean-axi clean --all` |
| Superseded Electron `app-*` folders (not running) | **Tier 1 (Safe)** | Delete to Recycle Bin | Included in `clean-axi clean --all` |
| Orphaned agent scratch (`target`/`node_modules` in `.gemini/.../brain`) | **Tier 1 (Safe)** | Delete to Recycle Bin | Included in `clean-axi clean --all` |
| `node_modules`, `target`, `.venv`, `build`, `dist` in projects | **Tier 2 (Confirm)** | Ask first, check `stale` | `clean-axi stale --days 45` then `clean-axi clean --target <id> --dry-run` |
| `Playwright` browsers, `pip`/`npm` cache | **Tier 2 (Confirm)** | Ask first | `clean-axi clean --target <id> --dry-run` |
| `HuggingFace` / `Ollama` AI weights (`5+ GB`) | **Tier 3 (Keep/Move)** | Move + set env var | `clean-axi backup <src> <dest> --link` + `clean-axi env set --var HF_HOME --val <dest>` |
| Flutter / Android SDKs | **Tier 3 (Compress)** | Compress in-place (LZX) | `clean-axi compact --sdk flutter --dry-run` (shows est. ~45% savings) |
| Completed projects (`stale`) | **Tier 3 (Archive)** | Clean artifacts + zip | `clean-axi archive --project <name> --dest <ssd> --dry-run` |
| Raw `.sql` dumps (`> 100 MB`) | **Tier 3 (Compress)** | Gzip + verify CRC | `clean-axi compress-sql --all --dry-run` (shows est. ~88% savings) |
| Old personal files/folders when user has NO external SSD (`old-files`) | **Tier 3 (Cold Archive)** | Sort & delete/move photos & media first; bundle uncertain docs/folders into 1 structured `.tar.xz` | `clean-axi old-files --format toon` then `clean-axi cold-archive <paths...> --remove-originals --dry-run` |
| Old `.exe`/`.msi` installers, misplaced media | **Tier 3 (Triage)** | Organize or Recycle | `clean-axi stage` or `clean-axi triage` |
| Store/OEM bloatware or unused apps (`> 90d`) | **Tier 4 (Review)** | User-confirmed uninstall | Present Bloatware and Unused Apps separately from `clean-axi audit-apps`; let user run Settings or `winget uninstall` |
| Unused HKCU startup bloat (`cli_toggle=true`) | **RAM Tier 1 (Safe)** | Reversible startup disable | `clean-axi startup disable "<name>" --dry-run` then remove `--dry-run` |
| Silent background RAM hogs (`Ollama`, `WSL/Vmmem`, `OneDrive`, `Teams`) | **RAM Tier 2 (Review)** | Ask user to close / `wsl --shutdown` | Explain RAM impact and let user close or disable startup in Task Manager |
| Optional/bloatware Windows services (`DiagTrack`, `MapsBroker`, `PostgreSQL`) | **RAM Tier 3 (Advisory)** | User-approved Manual startup | Suggest `Set-Service -Name "<name>" -StartupType Manual` (Admin PowerShell) or `services.msc` |

### Phase 4: Safe Staged Execution & Verification

1. **Run dry-run previews first:**
   Show exact paths, startup entry names, estimated compressed sizes, and byte counts to the user before executing.
2. **Execute approved Tier 1 storage cleanup (Recycle Bin):**
   ```sh
   clean-axi clean --all --dry-run
   clean-axi clean --all
   ```
3. **Execute approved HKCU startup cleanup (reversible):**
   ```sh
   clean-axi startup disable "<name>" --dry-run
   clean-axi startup disable "<name>"
   ```
   To revert later: `clean-axi startup enable "<name>"`.
4. **Execute approved Tier 2 / Tier 3 storage actions:**
   - Only pass `--include-tier2` or `--target <id>` after the user approves those specific items.
   - For SDK compression: `clean-axi compact --sdk android --dry-run` then remove `--dry-run`.
   - For no-SSD old-file backup: `clean-axi cold-archive <paths...> --remove-originals --dry-run` then remove `--dry-run`.
   - For folder migration with junction: `clean-axi backup "<source>" "<dest>" --link --dry-run` then remove `--dry-run`.
   - For cache env relocation: `clean-axi env set --var GRADLE_USER_HOME --val D:\.gradle`.
5. **Verify results honestly:**
   Run `clean-axi status` and `clean-axi audit-ram --format toon` after execution and report exact Before vs After free space and RAM/startup state.

---

## Quick Reference Commands

| Goal | Command |
| :--- | :--- |
| Check all mounted drives | `clean-axi status` |
| Audit RAM, silent background apps, startup & services | `clean-axi audit-ram --format toon` |
| List Windows startup entries | `clean-axi startup list` |
| Reversibly disable an HKCU startup app | `clean-axi startup disable "<name>" --dry-run` |
| Re-enable an HKCU startup app | `clean-axi startup enable "<name>"` |
| Built-in disk space map | `clean-axi map --format toon` |
| System-wide top-5 sneak peek | `clean-axi map --preset system --depth 2 --top 5 --format toon` |
| Scan old personal files with LZMA savings estimate | `clean-axi old-files --format toon` |
| Bundle old files into 1 verified `.tar.xz` archive | `clean-axi cold-archive <paths...> --remove-originals --dry-run` |
| Audit installed, unused & bloatware apps | `clean-axi audit-apps --format toon` |
| Token-dense storage hygiene scan | `clean-axi scan --format toon` |
| Preview Tier 1 safe clean | `clean-axi clean --all --dry-run` |
| Execute Tier 1 clean (Recycle Bin) | `clean-axi clean --all` |
| View persistent safety vault | `clean-axi lock list` |
| Protect a project/file pattern | `clean-axi lock add "<pattern>"` |
| Compress SDK in-place (NTFS LZX) | `clean-axi compact --sdk flutter --dry-run` |
| Backup folder to secondary drive + Junction | `clean-axi backup <src> <dest> --link --dry-run` |
| Audit heavy global Python libs & `uv` status | `clean-axi audit-python` |
| Check stale inactive projects | `clean-axi stale --days 45` |
| Archive stale project cleanly | `clean-axi archive --project <name> --dest <dir> --dry-run` |
| Check unorganized files & raw SQL | `clean-axi stage` |
| Compress raw `.sql` to `.sql.gz` | `clean-axi compress-sql --all --dry-run` |
| Inspect / set cache env vars | `clean-axi env check` |
