# Backup42 — Change Log

---

## v3.33 — Jul 28, 2026

- Selection menu / preview screen: a source folder's extension filter now reads `~/ - Limited to ".cnf", ".conf", ...` instead of the old bracketed `~/ [".cnf", ".conf", ...]` — clearer at a glance

## v3.32 — Jul 28, 2026

- **Credentials moved out of `backup42Config.json`** — `mysqlProfiles` can now reference a `connectionName` instead of storing `databaseHost`/`user`/`password` inline
  - Credentials are looked up from `~/.secureSettings.json`'s `connectionData[]` by matching `connectionName`
  - `databaseHost`/`port`/`user`/`password` still work directly on a profile as a legacy fallback when `connectionName` is not set
  - `port` also resolves from the `connectionName` entry (falls back to `3306`)
  - Added `loadSecureConnection()` and `resolveConnectionCredentials()`
  - `BPA5_MySQL_Backup` and `BPA5_Complete_MySQL_Backup` migrated to `connectionName: "BPA4a-MySQL-1"`

## v3.31 — Jul 28, 2026

- **"Backup all except" database mode** — `mysqlProfiles` can now set `excludeDatabases` instead of listing every database in `databaseList`
  - When `databaseList` is empty and `excludeDatabases` is set, the script runs `SHOW DATABASES` against the resolved connection and backs up everything except the listed names — new databases on the server are picked up automatically on future runs
  - Added `resolveDatabaseList()` (used at backup time) and `databaseListForDisplay()` (network-free summary shown by the preview screen and selection menu, e.g. `(all databases except: performance_schema, sample, sys)`)
  - `BPA5_Complete_MySQL_Backup` migrated to `excludeDatabases: ["information_schema", "performance_schema", "sample", "sys"]`

---

## v3.23 — Mar 28, 2026

- **Interactive Profile Selection Menu** — full-screen menu replaces the old idle screen
  - Lists all `folderProfiles` and `mysqlProfiles` from config with checkboxes
  - `checkedByDefault: true/false` sets initial state for each profile
  - ↑/↓ arrow navigation across all profiles and options in a single unified list
  - Space to toggle; B/Enter to begin; Q/ESC to quit
  - `[I]` key toggles between Sources view (paths / database names) and Destinations view
- **5 run options** shown below profiles, with dependency rules:
  - Compress Backups, Clean Up Folders (disabled when Compress is off)
  - Git Push
  - S3 Sync, Clean Up After Sync (disabled when S3 Sync is off)
- **`--no-menu` flag** — skips interactive menu, runs `checkedByDefault` profiles directly
- **Config format** — `jobs[]` section removed; `folderProfiles` and `mysqlProfiles` used directly
- **`compressFiles` / `deleteFolderAfterCompressed`** removed from `settings` (redundant with per-profile `zip`)
- **ESC Interrupt Cleanup Prompt** — if ESC is pressed during a backup, offers Enter (clean up partial output) or E (exit without cleanup); tracks every file/folder created during the run
- **Clear screen** added before the exit/closing screen
- Config file updated to `backup42Config.json` v3.2

---

## v3.22 — Mar 28, 2026

- Removed `Action:` label from the action bar
- Header row 5 separator changed from `-` to `=`
- Footer top row separator changed from `-` to `=`
- Exit screen: removed leading blank line and blank lines surrounding the title

---

## v3.21 — Mar 28, 2026

- Action bar now shows `✓` (green) for completed phases and `❌` (red) for failed phases
- Added `_done_actions` / `_failed_actions` module globals and `_mark_action()` helper
- Phase tracking inserted after Backup Files, Backup Databases, Zipping, and AWS S3 Upload

---

## v3.20 — Mar 26, 2026

- Fixed header separator being overwritten when backup phase begins — switched cursor
  save/restore from ANSI SCO (`\033[s/u`) to DEC DECSC/DECRC (`\0337/\0338`)

---

## v3.19 — Mar 26, 2026

- Fixed footer being overwritten during long copy output — replaced `ensure_folder()` in
  recursive copy with `os.makedirs(exist_ok=True)`
- Added `_print_line()` helper — truncates output to terminal width to prevent footer overlap
- Copy status lines now use `_print_line()`

---

## v3.18 — Mar 25, 2026

- Footer changes to "Backups Complete. Press Enter to Continue…" when backup finishes
- Removed separate `pause()` call after completion — footer is now the prompt

---

## v3.17 — Mar 24, 2026

- `HEADER_LINES` reduced from 6 to 5 — removed blank row between separator and scroll region

---

## v3.16 — Mar 24, 2026

- Added Git Push All phase (`gitPushAll` config section)
- Git Push All runs after S3 sync; skipped if interrupted

---

## v3.15 — Mar 24, 2026

- Added `welcomeMessage` and `byeMessage` config fields
- `welcomeMessage` shown at top of scroll area on startup
- `byeMessage` shown on exit screen

---

## v3.10 — Mar 20, 2026

- Added `gitPushAll` config section support

---

## v3.09 — Mar 15, 2026

- Compression logging improvements — clearer output for each compressed subfolder
- "Delete After Zip" report entry now uses `✅` / `⍉` icons instead of text

---

## v3.08 — Mar 15, 2026

- Do not clear screen immediately after backups complete
- Detailed report now displays after the user presses Enter
- Exit screen improvements — cleaner layout on quit

---

## v3.07 — Mar 15, 2026

- Fixed tilde expansion in `logFile` path
- Strip trailing whitespace from config string values on load
- Use `exist_ok=True` on `os.makedirs()` to avoid race condition errors

---

## v3.06 — Mar 15, 2026

- All job output consolidated to a single `logFile`
- Simplified log viewer — `V` key opens the single consolidated log

---

## v3.05 — Mar 15, 2026

- Added `--config` / `-c` command-line argument for alternate config file
- Added `getS3BucketSize()` — measures S3 bucket size before and after sync
- Added `_print_detailed_report()` — per-job emoji status report with S3 delta

---

## v3.04 — Mar 15, 2026

- Planned S3 bucket size tracking and per-job detailed report (superseded by v3.05)

---

## v3.03 — Mar 14, 2026

- S3 sync now uploads `.zip` files only
- Action bar shows `Complete` label when all phases finish

---

## v3.02 — Mar 14, 2026

- Stationary header/footer using ANSI scroll regions
- `KeyboardListener` background thread for real-time key handling
- Pre-flight idle prompt — B/Enter to begin, V to view log, Q/Escape to quit
- `SIGWINCH` signal handler for terminal resize

---

## v3.01 — Mar 14, 2026

- Clear screen on startup
- Action bar with phase highlighting
- Footer legend with keyboard shortcuts
- Closing/exit screen on quit

---

## v3.0 — Feb 20, 2026

- Made fully standalone — all logic embedded in `backup42.py`
- No longer depends on external `backup.py` or `backupMySQL.py` scripts

---

## v2.3 — Feb 13, 2026

- Post-backup compression support (`compressFiles`, `deleteFolderAfterCompressed`)

---

## v2.2 — Feb 13, 2026

- Added `sync` command for S3-only run

---

## v2.1 — Feb 13, 2026

- Optional AWS S3 sync after backups complete

---

## v2.0 — Feb 13, 2026

- Full config file support
- `folderProfiles` and `mysqlProfiles` sections for reusable backup definitions
- `altDestinationFolder` fallback
- Per-job `enabled` flag

---

## v1.01 — Jan 14, 2026

- Added logging to `~/Documents/log/backup42.log`

---

## v1.0 — Jan 14, 2026

- Initial release
- File/folder backup with recursive traversal
- MySQL database backup via `mysqldump`
