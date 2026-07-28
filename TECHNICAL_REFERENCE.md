# Backup42 — Technical Reference

**Version:** 3.23
**Last Updated:** Mar 28, 2026
**Maintainer:** Cloud Box 9 Inc.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Architecture](#2-architecture)
3. [File Structure](#3-file-structure)
4. [Command-Line Parsing](#4-command-line-parsing)
5. [Configuration Loading](#5-configuration-loading)
6. [Profile Selection Menu](#6-profile-selection-menu)
7. [Display System (ANSI Scroll Regions)](#7-display-system-ansi-scroll-regions)
8. [Keyboard Listener](#8-keyboard-listener)
9. [Job Execution Pipeline](#9-job-execution-pipeline)
10. [Folder Backup Implementation](#10-folder-backup-implementation)
11. [MySQL Backup Implementation](#11-mysql-backup-implementation)
12. [Per-Profile Compression](#12-per-profile-compression)
13. [Git Push All](#13-git-push-all)
14. [AWS S3 Sync Implementation](#14-aws-s3-sync-implementation)
15. [ESC Interrupt and Cleanup](#15-esc-interrupt-and-cleanup)
16. [Backup Report](#16-backup-report)
17. [Logging](#17-logging)
18. [CB9Lib Integration](#18-cb9lib-integration)
19. [Error Handling](#19-error-handling)
20. [Output Folder Naming](#20-output-folder-naming)
21. [Configuration File Schema](#21-configuration-file-schema)

---

## 1. Project Overview

| Property | Value |
|----------|-------|
| Script | `backup42.py` |
| Version | v3.23 |
| Python | 3.12+ (`/opt/homebrew/opt/python@3.12/libexec/bin/python3`) |
| Lines | ~2,400+ |
| Pattern | Standalone — all logic embedded in single script file |
| Dependencies | Python stdlib + CB9Lib only |

### Design Principles

- **Self-contained:** No external scripts. All backup logic (folder, MySQL, compression, S3, Git push) is inside `backup42.py`.
- **Config-driven:** No hardcoded paths. All profile definitions and settings live in `backup42Config.json`.
- **Interactive profile selection:** A full-screen menu lets the user choose which profiles and options to run before each backup. `--no-menu` skips the menu and uses `checkedByDefault` from config.
- **Non-interactive during run:** Once started, the backup runs unattended. Keyboard input is handled by a background thread so the main thread is never blocked.
- **Resilient:** Failed jobs do not stop the run (configurable). Missing source folders are skipped with a log entry.
- **Safe interrupt:** ESC during a backup stops after the current job and offers a cleanup prompt to delete partial output.

---

## 2. Architecture

### Execution Flow

```
main(no_menu=False)
 ├── parse_args()                    ← command-line parsing (sets no_menu, sync_only, config)
 ├── load_config()                   ← JSON config load + validation
 │
 ├── [if not no_menu]
 │    └── _run_selection_menu()      ← interactive full-screen profile picker
 │         returns: {folderProfileIds, mysqlProfileIds, options}
 │         or None on Q/ESC → exit
 │
 ├── [if no_menu]
 │    └── build defaults from checkedByDefault fields in config
 │
 ├── _setup_display('', 'running')   ← ANSI scroll region setup + action bar
 ├── KeyboardListener.start()        ← background stdin thread (running state)
 │
 ├── [if not sync-only]
 │    ├── runFolderBackup()          ← folder backup phase (per selected folderProfile)
 │    └── runMySQLBackup()           ← MySQL backup phase (per selected mysqlProfile)
 │
 ├── [if options.compressFiles]      ← per-profile zip (triggered inside each job)
 │
 ├── [if options.gitEnabled]
 │    └── run_git_push_all()         ← Git Push All phase
 │
 ├── [if options.s3Enabled]
 │    └── run_s3_sync()              ← AWS S3 upload phase
 │
 ├── _print_detailed_report()        ← emoji summary report
 │
 ├── [if interrupted and cleanup_paths non-empty]
 │    └── _show_interrupt_prompt()   ← Enter=clean up, E=skip
 │
 └── _show_exit_text()               ← clear screen + closing display
```

### Key Functions

| Function | Purpose |
|----------|---------|
| `_build_selection_items(config)` | Builds unified profile + option list for the menu |
| `_apply_option_dependencies(items)` | Enforces dependency rules between options |
| `_navigable_indices(items)` | Returns indices of non-header items (cursor targets) |
| `_draw_selection_screen(items, cursor, show_dest)` | Full repaint of the selection menu |
| `_read_key_menu()` | Reads one keypress (cbreak, `os.read`) for the menu |
| `_run_selection_menu(config)` | Interactive loop returning selected profile IDs and options |
| `_show_interrupt_prompt(paths, logFile)` | Cleanup prompt after ESC interrupt |
| `runFolderBackup(profile, logFile, ...)` | Execute one folder backup profile |
| `runMySQLBackup(profile, logFile, ...)` | Execute one MySQL backup profile |
| `zipSqlFile(sqlPath, ...)` | Compress one `.sql` file; returns zip `Path` on success |
| `_show_exit_text(bye_message)` | Clear screen + print closing exit screen |

### Class Structure

| Class | Purpose |
|-------|---------|
| `KeyboardListener` | Background thread — reads stdin in cbreak mode; sets interrupt flag |

---

## 3. File Structure

```
~/Documents/script/backup42/
├── backup42.py                   Main script (v3.23, ~2400+ lines)
├── backup42Config.json           Active config (v3.2)
├── backup42Config_2026-02.json   Archived Feb 2026 config
├── backup42Config_2026-03.json   Archived Mar 2026 config
├── backup42Config_BPA5.json      BPA5 server config
├── backup42ConfigShort.json      Short/quick config
├── backup42ConfigTest.json       Test config
├── .AWS_CB9.template.json        AWS credentials template (no real credentials)
├── audio/                        Local audio files (failure sound)
├── README.md                     Overview and quick reference
├── USER_MANUAL.md                Step-by-step usage guide
├── TECHNICAL_REFERENCE.md        This document
├── CHANGE_LOG.md                 Version history
└── __pycache__/
    └── backup42.cpython-312.pyc
```

**AWS Credentials (outside project folder):**
```
~/.AWS_CB9.json     Hidden file, chmod 600
```

**Log file:**
```
~/Documents/log/backup42.log
```

---

## 4. Command-Line Parsing

Parsed at startup before config is loaded.

### Accepted Arguments

| Argument | Aliases | Action |
|----------|---------|--------|
| `--no-menu` | — | Skip interactive menu; run all `checkedByDefault: true` profiles |
| `sync` | `s3`, `upload` | Set `sync_only = True` — skip all jobs, run S3 only |
| `--config NAME` | `-c NAME` | Load `NAME` from the script's directory instead of default |
| `help` | `-h`, `--help`, `?` | Print usage and exit with code 0 |
| *(positional `.json`)* | — | Treated as `--config` if arg ends with `.json` |

**Invalid arguments** print help and exit with code 1.

### Config File Resolution

```python
SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "backup42Config.json")
```

`--config` arguments are resolved relative to `SCRIPT_DIR`. Absolute paths are used as-is.

---

## 5. Configuration Loading

`load_config(config_path)`:

1. Checks file existence — exits with error message if missing
2. Reads and JSON-parses the file — exits on `json.JSONDecodeError`
3. Strips trailing whitespace from all string values (recursive)
4. Expands `~` in `logFile` and all folder paths using `os.path.expanduser()`
5. Returns the config dict

### Path Expansion

All path values support `~` (tilde expansion). Expansion is applied at load time so all downstream code receives absolute paths.

---

## 6. Profile Selection Menu

When launched without `--no-menu`, `_run_selection_menu(config)` presents a full-screen interactive menu before any backup begins.

### Building the Item List

`_build_selection_items(config)` returns a flat list of items in display order:

```
header: "Folder Profiles"
  profile item (type='profile', kind='folder')
  profile item (type='profile', kind='folder')
  ...
header: "MySQL Profiles"
  profile item (type='profile', kind='mysql')
  ...
header: "Options"
  option item (type='option', key='compressFiles')
  option item (type='option', key='deleteFolderAfterCompressed', indent=True)
  option item (type='option', key='gitPush')
  option item (type='option', key='s3Sync')
  option item (type='option', key='deleteRemoved', indent=True)
```

Each **profile item** carries:

| Field | Description |
|-------|-------------|
| `type` | `'profile'` |
| `kind` | `'folder'` or `'mysql'` |
| `profileId` | Matches the profile's `profileId` in config |
| `label` | Display name |
| `checked` | Initial state from `checkedByDefault` |
| `sources` | List of `(path, star)` tuples for Sources view |
| `destinations` | List of non-empty destination strings for Destinations view |

Each **option item** carries:

| Field | Description |
|-------|-------------|
| `type` | `'option'` |
| `key` | Internal key (e.g., `'compressFiles'`) |
| `label` | Display label |
| `checked` | Current on/off state |
| `disabled` | `True` when parent dependency is off |
| `indent` | `True` for dependent sub-options (indented display) |

### Option Dependency Rules

`_apply_option_dependencies(items)` enforces:

- **Clean Up Folders** (`deleteFolderAfterCompressed`) is disabled and forced off when **Compress Backups** (`compressFiles`) is off
- **Clean Up After Sync** (`deleteRemoved`) is disabled and forced off when **S3 Sync** (`s3Sync`) is off

This is called after every Space toggle.

### Check State Display

| Display | Meaning |
|---------|---------|
| `[✓]` | Selected — will run |
| `[ ]` | Not selected — will be skipped |
| `[~]` | Disabled — parent option is off |

### Navigation

`_navigable_indices(items)` returns the list of indices for non-header items. The cursor always stays within this set.

### Key Reading

`_read_key_menu()` uses `os.read(fd, 1)` (not `sys.stdin.read(1)`) for both the initial byte and the follow-up escape sequence bytes. This is critical: Python's stdio buffer would consume the entire 3-byte escape sequence `\x1b[A` on the first `sys.stdin.read(1)` call, leaving `[A` in Python's buffer — invisible to `select.select()`, which checks the OS fd. By using `os.read` throughout, both the read and the select operate at the same OS level, so arrow keys are detected correctly.

```python
def _read_key_menu():
    fd = sys.stdin.fileno()
    ch = os.read(fd, 1).decode('utf-8', errors='replace')
    if ch == '\x1b':
        ready, _, _ = select.select([fd], [], [], 0.1)
        if ready:
            ch2 = os.read(fd, 1).decode('utf-8', errors='replace')
            if ch2 == '[':
                ready2, _, _ = select.select([fd], [], [], 0.1)
                if ready2:
                    ch3 = os.read(fd, 1).decode('utf-8', errors='replace')
                    if ch3 == 'A': return 'UP'
                    if ch3 == 'B': return 'DOWN'
                return 'ESC_SEQ'
            return 'ESC_SEQ'
        return 'ESC'
    return ch
```

### Sources / Destinations Toggle

Pressing `[I]` flips `show_dest` between `False` (Sources view) and `True` (Destinations view). The header subtitle updates to reflect the current view.

### Return Value

`_run_selection_menu()` returns:

```python
{
    'folderProfileIds': ['BackupAllFiles'],      # selected folder profile IDs
    'mysqlProfileIds':  ['BPAMySQL'],            # selected MySQL profile IDs
    'options': {
        'compressFiles':              False,
        'deleteFolderAfterCompressed': False,
        'gitPush':                    True,
        's3Sync':                     False,
        'deleteRemoved':              False,
    }
}
```

Returns `None` if the user quits with Q or ESC (script exits without running).

### `--no-menu` Mode

When `--no-menu` is passed, the menu is skipped. Profile IDs are collected from all `folderProfiles` and `mysqlProfiles` where `checkedByDefault: true`. Options default to the values specified in `gitPushAll.enabled` and `s3Sync.enabled` in config.

---

## 7. Display System (ANSI Scroll Regions)

The stationary header/footer during the backup run is implemented using ANSI escape sequences for terminal control.

### ANSI Codes Used

| Escape Sequence | Effect |
|-----------------|--------|
| `\033[{row};{col}H` | Move cursor to absolute position (row, col) |
| `\033[2K` | Erase entire current line |
| `\033[2J` | Clear entire screen |
| `\033[{top};{bottom}r` | Set scroll region (DECSTBM) — only rows `top`–`bottom` scroll |
| `\033[r` | Reset scroll region to full terminal |
| `\033[?25l` | Hide cursor |
| `\033[?25h` | Show cursor (restored on exit) |
| `\0337` / `\0338` | DEC DECSC/DECRC — save/restore cursor position |

### Layout (`HEADER_LINES = 5`, `FOOTER_LINES = 3`)

```
Row 1:  ═══════════════════════════════════════════════════════
Row 2:   Backup42 v3.23
Row 3:    Action: [Backup Files ✓] | [Backup DBs] | ...
Row 4:  ═══════════════════════════════════════════════════════
Row 5:  (blank)
        ↕ SCROLL REGION (rows 6 .. terminal_rows - 3) ↕
Row n-2: ═══════════════════════════════════════════════════════
Row n-1:  [ESC] Interrupt
Row n:   Copyright 2026 Cloud Box 9 Inc.
```

`terminal_rows` is read at startup and re-read on `SIGWINCH` (terminal resize signal).

### Action Bar Phase Symbols

The action bar updates after each phase completes:

| Symbol | Meaning |
|--------|---------|
| `▶` (yellow) | Currently running phase |
| `✓` (green) | Phase completed successfully |
| `❌` (red) | Phase failed |
| `○` (dim) | Phase not yet run |

### Cursor Save/Restore

The header separator (row 4) was previously being overwritten when the backup phase began. This was fixed by switching from ANSI SCO sequences (`\033[s` / `\033[u`) to DEC DECSC/DECRC (`\0337` / `\0338`), which are more widely supported and correctly scope the save/restore to the header area.

### SIGWINCH Handler

```python
signal.signal(signal.SIGWINCH, _handle_resize)
```

On terminal resize: recalculates `rows`/`cols`, redraws header and footer at new positions, resets scroll region.

### `_print_line(text)`

A helper that truncates output to `get_width() - 1` characters before printing, preventing long lines from wrapping into the footer area.

---

## 8. Keyboard Listener

`KeyboardListener` is a `threading.Thread` subclass that reads stdin without blocking the main thread. It starts immediately in the **running** state (no idle prompt in v3.23).

### Implementation

```python
class KeyboardListener(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.interrupted = False
        self.done        = False

    def run(self):
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            while not self.done:
                if select.select([sys.stdin], [], [], 0.1)[0]:
                    ch = sys.stdin.read(1)
                    self._handle_key(ch)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
```

**`select` with 0.1s timeout** — non-blocking check so `self.done` is polled regularly.

**`tty.setcbreak()`** — puts terminal in cbreak mode so each keypress is read without waiting for Enter.

**`daemon=True`** — thread exits automatically when the main thread exits.

### Key Handling

| Key | Action |
|-----|--------|
| `ESC` (`\x1b`) | Sets `self.interrupted = True` — main thread checks after each job |

The main thread calls `kb.stop()` after the run loop ends, then checks `kb.interrupted` to decide whether to show the cleanup prompt.

---

## 9. Job Execution Pipeline

In v3.23 the old `jobs[]` section is removed. Jobs are built at runtime from the profile IDs returned by the selection menu (or `checkedByDefault` defaults).

### Profile Resolution

```python
# Folder jobs
for pid in selection['folderProfileIds']:
    profile = next(p for p in config['folderProfiles'] if p['profileId'] == pid)
    result  = runFolderBackup(profile, logFile, ignoreFiles, interrupted_flag)
    all_cleanup_paths.extend(result.get('cleanupPaths', []))
    folder_results.append(result)

# MySQL jobs
for pid in selection['mysqlProfileIds']:
    profile = next(p for p in config['mysqlProfiles'] if p['profileId'] == pid)
    result  = runMySQLBackup(profile, logFile, interrupted_flag)
    all_cleanup_paths.extend(result.get('cleanupPaths', []))
    mysql_results.append(result)
```

### Cleanup Path Tracking

Every backup function returns a `cleanupPaths` key — a list of files and folders it created during the run. These are aggregated in `all_cleanup_paths` and passed to `_show_interrupt_prompt()` if the run was interrupted.

### Phase Order

1. All selected folder profiles (in menu order)
2. All selected MySQL profiles (in menu order)
3. Git Push All (if option enabled)
4. S3 sync (if option enabled)
5. Detailed report
6. Interrupt cleanup prompt (if ESC was pressed)
7. Exit screen

---

## 10. Folder Backup Implementation

`runFolderBackup(profile, logFile, ignoreFiles, interrupted)`

### Steps

1. **Resolve destination** — try `destinationFolder`; if not found, try `altDestinationFolder`; fail if neither exists
2. **Create output folder** — named `{YYYY-MM-DD}_{HHMM}_{profileId}_Backup42/`
3. **For each source folder:**
   - Expand path
   - If path not found: log, add `❌` to results, continue
   - If `recursive = 1`: `os.walk()` — traverse all subdirectories
   - If `recursive = 0`: `os.listdir()` — top-level files only
   - Apply ignore list: skip filenames in `config['ignoreFiles']`
   - Apply extension filter: if `extensions` set, skip files not matching
   - Copy each file: `shutil.copy2(src, dst)` — preserves metadata
   - Use `os.makedirs(dst_dir, exist_ok=True)` — avoids race condition errors
4. **Multiple sources** → each source gets its own subfolder inside the output folder
5. **Single source** → files copied directly to output folder (no subfolder)
6. **If `zip = true`**: compress output folder to `.zip`
7. **If `deleteAfterZip = true`**: `shutil.rmtree(output_folder)`
8. Return result dict including `cleanupPaths`

### Return Value

```python
{
    'success':            bool,
    'sourceFolderResults': { path: bool, ... },
    'zipEnabled':         bool,
    'zipSuccess':         bool,
    'deleteAfterZip':     bool,
    'cleanupPaths':       [str, ...],   # zip file and/or output folder
}
```

### File Copy

```python
shutil.copy2(src_path, dst_path)
```

`copy2` preserves modification time and other metadata. Failures are logged and counted but do not stop the job.

### Ignore List

Applied by checking `os.path.basename(file)` against `config['ignoreFiles']`. Comparison is exact string match.

Extension filter is applied by checking `os.path.splitext(file)[1].lower()` against the `extensions` list.

---

## 11. MySQL Backup Implementation

`runMySQLBackup(profile, logFile, interrupted)`

### Steps

1. **Resolve credentials:** `resolveConnectionCredentials(profile, logFile)` → `(host, port, user, password)`
2. **Resolve destination** — same primary/alt logic as folder backup
3. **Create output folder** — named `{YYYY-MM-DD}_{HHMM}_{profileId}_DB/`
4. **For each database in `resolveDatabaseList(profile, logFile)`:**
   - Build `mysqldump` command (see below)
   - Run via `subprocess.run()` with stdout redirected to `.sql` file
   - Check file size — 0 bytes = ALERT, delete, mark as failed
   - Log any stderr (warnings only)
   - If `zip = 1`: call `zipSqlFile()` → returns zip `Path` on success
5. Return per-database result list including `cleanupPaths`

### Credential Resolution — `resolveConnectionCredentials(profile, logFile=None)`

Returns `(host, port, user, password)`. If `profile['connectionName']` is set,
looks up the matching entry in `~/.secureSettings.json`'s `connectionData[]`
(`loadSecureConnection()`) and uses its `host`/`port`/`username`/`password`.
If the profile has no `connectionName`, or the lookup fails, falls back to
`databaseHost`/`port`/`user`/`password` read directly off the profile
(legacy). A failed lookup with no legacy fields present resolves to an
empty user/password, which will fail the subsequent `mysqldump` call and
be logged as an error per-database — it does not raise.

### Database List Resolution — `resolveDatabaseList(profile, logFile=None)`

Returns the list of database names to dump:
- If `profile['databaseList']` is non-empty, returns it as-is (explicit mode).
- Else if `profile['excludeDatabases']` is set, resolves credentials via
  `resolveConnectionCredentials()`, runs `mysql -N -e "SHOW DATABASES"`
  against the server, and returns every database name **not** in
  `excludeDatabases`. This means the set of databases backed up is
  computed fresh on every run — new databases created on the server after
  the profile was configured are included automatically without a config
  change.
- Else returns `[]`.

A separate, network-free function, `databaseListForDisplay(profile)`, is
used by the preview screen and the selection menu instead — in exclude
mode it returns a one-line summary string (`"(all databases except: ...)"`)
rather than querying the server, so navigating the menu never blocks on a
DB connection.

### Return Value

```python
{
    'success':      bool,
    'dbResults':    { dbName: bool, ... },
    'zipEnabled':   bool,
    'cleanupPaths': [str, ...],   # created zip files + output folder
}
```

### `zipSqlFile(sqlPath, zipEach, zipDest, logFile)`

Returns the `Path` of the created zip file on success, `None` on failure. The caller adds the returned path to `createdZips`. This return-value pattern was added in v3.23 to enable cleanup path tracking.

```python
def zipSqlFile(sqlPath, zipEach, zipDest, logFile):
    ...
    try:
        subprocess.run([...], check=True)
        sqlPath.unlink(missing_ok=True)
        return zipTarget    # Path object
    except subprocess.CalledProcessError:
        return None
```

### `mysqldump` Command

```python
host, port, user, password = resolveConnectionCredentials(profile, logFile)

cmd = [
    'mysqldump',
    '-h', host,
    '-P', str(port),
    '-u', user,
    '--databases', db_name,
    '--default-character-set=utf8mb4',
    '--skip-lock-tables',
] + profile.get('extraArgs', ['--single-transaction', '--routines', '--triggers'])

env = os.environ.copy()
env['MYSQL_PWD'] = password   # Never on command line
```

**Password security:** Passed via `MYSQL_PWD` — never as a command-line argument, which would be visible in `ps` output.

### Zero-Byte Detection

```python
if os.path.getsize(output_file) == 0:
    log("ALERT: 0-byte file detected for {db} — dump failed")
    os.remove(output_file)
    db_results[db] = False
```

---

## 12. Per-Profile Compression

Each folder and MySQL profile has a `zip` field. When `zip = true` (or `zip = 1`), the output is compressed immediately after that job completes.

### Folder Backup Zip

The entire output folder is zipped to `{outputFolder}.zip`:

```python
with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
    for root, dirs, files in os.walk(folder_path):
        for file in files:
            abs_path = os.path.join(root, file)
            arcname  = os.path.relpath(abs_path, os.path.dirname(folder_path))
            zf.write(abs_path, arcname)
```

### MySQL Zip

Each `.sql` file is individually zipped to `{file}.sql.zip` by `zipSqlFile()`. The original `.sql` is deleted after successful compression.

### Compression Ratio Logging

```python
original   = sum(f.stat().st_size for f in Path(folder).rglob('*') if f.is_file())
compressed = os.path.getsize(zip_path)
ratio      = (1 - compressed / original) * 100
log(f"Compressed {original/1e6:.1f} MB → {compressed/1e6:.1f} MB ({ratio:.1f}% reduction)")
```

---

## 13. Git Push All

When the **Git Push** option is enabled (from the menu or `gitPushAll.enabled` in config), Backup42 calls the external `gitPushAll.py` script after all backup jobs complete.

### Configuration

```json
"gitPushAll": {
    "enabled":       true,
    "scriptPath":    "~/Documents/script/gitPushAll/gitPushAll.py",
    "commitMessage": "Backup42"
}
```

### Implementation

```python
subprocess.run([
    'python3',
    os.path.expanduser(config['gitPushAll']['scriptPath']),
    config['gitPushAll'].get('commitMessage', 'Backup42'),
])
```

The phase is skipped if the run was interrupted (ESC pressed) before it began.

---

## 14. AWS S3 Sync Implementation

`run_s3_sync(config, logFile)`

### Steps

1. **Load credentials** from `s3Sync.credentialsFile`
2. **Validate credentials** — check all required fields: `aws_access_key_id`, `aws_secret_access_key`, `bucket`
3. **Measure bucket size before** via `aws s3 ls s3://bucket --recursive --human-readable --summarize`
4. **For each path in `s3Sync.syncPaths`:**
   - Verify path exists locally
   - Build S3 target: `s3://{bucket}/{folder}/{basename(local_path)}/`
   - Run sync command (see below)
5. **Measure bucket size after**
6. Return `(success, size_before, size_after)`

### Sync Command

```python
cmd = [
    'aws', 's3', 'sync',
    local_path,
    s3_target,
    '--exclude', '*',
    '--include', '*.zip',
]
if config['s3Sync'].get('deleteRemoved', False):
    cmd.append('--delete')

env = os.environ.copy()
env['AWS_ACCESS_KEY_ID']     = creds['aws_access_key_id']
env['AWS_SECRET_ACCESS_KEY'] = creds['aws_secret_access_key']
env['AWS_DEFAULT_REGION']    = creds.get('region', 'us-east-1')
```

**Only `.zip` files are synced** — all other file types are excluded.

**Credentials** are passed via environment variables, not command-line arguments.

---

## 15. ESC Interrupt and Cleanup

### Interrupt Signal

`KeyboardListener` sets `self.interrupted = True` when ESC (`\x1b`) is pressed during a run. The main thread checks this flag after each job finishes. If set, the run loop exits without starting further jobs.

### Cleanup Prompt

`_show_interrupt_prompt(cleanup_paths, logFile)` displays a full-screen prompt listing all files and folders created during the interrupted run:

```
 Backup was interrupted. The following output was created:

   ~/Library/.../2026-03-28_1042_BackupAllFiles_Backup42.zip
   ~/Library/.../2026-03-28_1042_BPAMySQL_DB/

 [Enter] Clean Up Partial Backups   [E] Exit Without Cleanup
```

| Key | Action |
|-----|--------|
| `Enter` | Delete all listed paths (`shutil.rmtree` for directories, `os.remove` for files), log each deletion, exit |
| `E` | Log "CLEANUP: Skipped by user", exit without deleting |

Key reading uses `_read_key_menu()` (cbreak mode, `os.read`).

### Cleanup Path Aggregation

Each backup function (`runFolderBackup`, `runMySQLBackup`) returns a `cleanupPaths` list. `main()` extends `all_cleanup_paths` after each job. Only paths that actually exist are shown in the prompt.

---

## 16. Backup Report

`_print_detailed_report(folder_results, mysql_results, ...)` — called after all phases complete.

### Folder Result Dict

```python
{
    'profileId':           'BackupAllFiles',
    'success':             True,
    'sourceFolderResults': {
        '~/Documents/script': True,
        '~/Documents/sites':  True,
        '/Volumes/Missing':   False,
    },
    'zipEnabled':     True,
    'zipSuccess':     True,
    'deleteAfterZip': True,
    'cleanupPaths':   [...],
}
```

### MySQL Result Dict

```python
{
    'profileId':   'BPAMySQL',
    'name':        'BPA5 CB9 AWS MySQL — Full',
    'success':     False,
    'dbResults':   {
        'BPACMSDB1': True,
        'AgentFirst': True,
        'docInfo':    False,
    },
    'zipEnabled':  True,
    'cleanupPaths': [...],
}
```

### S3 Results

Stored in the s3 result dict:
```python
{
    'success':    True,
    'size_before': '12.3 GB',
    'size_after':  '12.8 GB',
    'size_delta':  '+500.0 MB',
}
```

### Report Icons

| Condition | Icon |
|-----------|------|
| Success | `✅` (U+2705) |
| Failure / not found | `❌` (U+274C) |
| Disabled / N/A | `⍉` (U+29F9) |
| Folder job header | `📂` (U+1F4C2) |
| MySQL job header | `📊` (U+1F4CA) |

---

## 17. Logging

All logging goes to the single consolidated `logFile` defined in config.

### Log Entry Format

```
[2026-03-28 10:12:01] Message text here
```

### Log Events

| Event | Message Pattern |
|-------|----------------|
| Script start | `BACKUP42 STARTED` |
| Profile begin | `=== Backup {profileId} ===` |
| Source folder not found | `Source not found: {path} — skipped` |
| ZIP created | `Zipped backup to {filename}.zip` |
| ZIP ratio | `Compressed {x} MB → {y} MB ({z}% reduction)` |
| DB dump start | `Dumping DB: {db} → {filename}.sql` |
| DB dump warning | `WARN: stderr from mysqldump: {msg}` |
| DB dump 0 bytes | `ALERT: 0-byte file detected for {db} — dump failed` |
| Job success | `SUCCESS: {profileId}` |
| Job failure | `FAILED: {profileId}` |
| S3 sync start | `Starting S3 sync for {path}` |
| S3 sync complete | `S3 sync complete. Bucket: {before} → {after}` |
| Interrupt cleanup | `CLEANUP: Deleted {path}` or `CLEANUP: Skipped by user` |
| Script complete | `BACKUP42 COMPLETED — duration: H:MM:SS` |

---

## 18. CB9Lib Integration

CB9Lib is located at `~/Documents/script/CB9Lib` and is imported at script startup:

```python
sys.path.insert(0, os.path.expanduser('~/Documents/script'))
from CB9Lib.func import (
    clear_screen, color_text, pause, get_width,
    scriptStart, scriptEnd,
    get_project_sound, play_sound,
    RED, GREEN, BOLD, DIM, RESET,
    BRIGHT_YELLOW, CYAN, MAGENTA, WHITE, BRIGHT_GREEN
)
```

### Functions Used

| Function | Usage |
|----------|-------|
| `clear_screen()` | Clear terminal on startup and before exit screen |
| `color_text(text, fg, style)` | Apply ANSI color to a string |
| `get_width()` | Terminal column width for separator lines and `_print_line()` |
| `scriptStart(name)` | Log script startup event |
| `scriptEnd(name)` | Log script exit event |
| `get_project_sound(name, key, default)` | Resolve audio path from `~/userProfile.json` |
| `play_sound(path)` | Play audio file via system command |

### Color Constants Used

`RED`, `GREEN`, `BOLD`, `DIM`, `RESET`, `BRIGHT_YELLOW`, `CYAN`, `MAGENTA`, `WHITE`, `BRIGHT_GREEN`

Used in conjunction with `color_text()` for the action bar, scroll output, and report.

### Sound Integration

```python
SOUND_SUCCESS = os.path.join(SCRIPT_DIR, 'audio/success.mp3')
SOUND_FAILURE = os.path.join(SCRIPT_DIR, 'audio/tunetank.com_bad-file.wav')

# At play site — always via get_project_sound:
play_sound(get_project_sound(SCRIPT_NAME, 'successAudio', SOUND_SUCCESS))
play_sound(get_project_sound(SCRIPT_NAME, 'failureAudio', SOUND_FAILURE))
```

Per-project audio overrides can be set in `~/userProfile.json` using `projectName = "Backup42"`.

---

## 19. Error Handling

### Folder Backup

| Condition | Action |
|-----------|--------|
| `destinationFolder` not found | Try `altDestinationFolder`; fail job if also missing |
| Source folder not found | Log, mark `❌`, skip — continue with remaining sources |
| File copy failure | Log exception, continue with remaining files |
| ZIP creation failure | Log exception, mark `zipSuccess = False` |

### MySQL Backup

| Condition | Action |
|-----------|--------|
| `mysqladmin ping` fails | Log, fail entire job |
| `mysqldump` returns non-zero | Log stderr, check file size |
| `.sql` file is 0 bytes | ALERT, delete file, mark DB as failed |
| `stderr` output (non-zero exit still produced file) | Log as warning |

### S3 Sync

| Condition | Action |
|-----------|--------|
| `credentialsFile` not found | Log error, return `False` |
| Missing required credential fields | Log which field is missing, return `False` |
| `aws` CLI not found | Log "AWS CLI not found", return `False` |
| Sync path not found | Log "path not found — skipped", continue |

### Configuration

| Condition | Action |
|-----------|--------|
| Config file not found | Print error to stderr, `sys.exit(1)` |
| Invalid JSON | Print JSON error with filename, `sys.exit(1)` |
| Unknown CLI argument | Print help, `sys.exit(1)` |

### `continueOnError`

When `settings.continueOnError = true` (default), a job failure does not stop subsequent jobs. The failure is recorded in the results and shown in the final report.

When `false`, the first failed job halts the entire run. Remaining jobs are not started.

---

## 20. Output Folder Naming

### Folder Backup Output

```
{destinationFolder}/{YYYY-MM-DD}_{HHMM}_{profileId}_Backup42/
```

Example:
```
~/Library/CloudStorage/.../2026-03-28_1042_BackupAllFiles_Backup42/
```

If `zip = true`, a ZIP archive is also created:
```
~/Library/CloudStorage/.../2026-03-28_1042_BackupAllFiles_Backup42.zip
```

### MySQL Backup Output

**Folder:**
```
{destinationFolder}/{YYYY-MM-DD}_{HHMM}_{profileId}_DB/
```

**Per-database files:**
```
{YYYY-MM-DD}_{HHMM}_{profileId}_{databaseName}.sql
{YYYY-MM-DD}_{HHMM}_{profileId}_{databaseName}.sql.zip   (if zip=1)
```

Example:
```
~/Library/CloudStorage/.../2026-03-28_1042_BPAMySQL_DB/
    2026-03-28_1042_BPAMySQL_BPACMSDB1.sql.zip
    2026-03-28_1042_BPAMySQL_AgentFirst.sql.zip
```

### Timestamp Format

The timestamp embedded in folder/file names:
- **Format:** `YYYY-MM-DD_HHMM` (e.g., `2026-03-28_1042`)
- Generated once at job start — all files in that job share the same timestamp

---

## 21. Configuration File Schema

Complete reference for all fields in `backup42Config.json` (config format v3.2).

### Top-Level

```json
{
  "_metadata":      { ... },
  "welcomeMessage": "string",
  "byeMessage":     "string",
  "logFile":        "string",
  "ignoreFiles":    ["string"],
  "folderProfiles": [ folderProfile ],
  "mysqlProfiles":  [ mysqlProfile ],
  "settings":       { settings },
  "gitPushAll":     { gitPushAll },
  "s3Sync":         { s3Sync },
  "successAudio":   "string",
  "failureAudio":   "string"
}
```

| Field | Type | Description |
|-------|------|-------------|
| `_metadata` | object | Informational only — not used by script |
| `welcomeMessage` | string | Shown at top of scroll area on startup |
| `byeMessage` | string | Shown on exit screen |
| `logFile` | string | Path to log file; supports `~` |
| `ignoreFiles` | array | Filenames to skip in all folder backups |
| `folderProfiles` | array | Folder backup profile definitions |
| `mysqlProfiles` | array | MySQL backup profile definitions |
| `settings` | object | Global runtime behavior |
| `gitPushAll` | object | Git push configuration |
| `s3Sync` | object | AWS S3 sync configuration |
| `successAudio` | string | URL or path played on successful completion |
| `failureAudio` | string | Path played on failure |

> **Note:** The `jobs[]` section used in configs before v3.2 is no longer supported. Profile selection is done at runtime via the interactive menu or `checkedByDefault`.

### `folderProfile` Object

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `profileId` | string | Yes | — | Unique ID used in output folder names |
| `destinationFolder` | string | Yes | — | Primary output path; supports `~` |
| `altDestinationFolder` | string | No | `""` | Fallback output path if primary not found |
| `sourceFolders` | array | Yes | — | List of source folder objects |
| `zip` | bool | No | `false` | Compress output folder to `.zip` after backup |
| `deleteAfterZip` | bool | No | `false` | Delete unzipped folder after zip succeeds |
| `checkedByDefault` | bool | No | `false` | Pre-checked state in selection menu / used with `--no-menu` |

#### `sourceFolders` item

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `path` | string | Yes | Source directory; supports `~` |
| `recursive` | int | No | `0` = top-level only; `1` = full recursive walk |
| `extensions` | array | No | Extension filter, e.g. `[".py", ".json"]`. If absent, all files are copied |

### `mysqlProfile` Object

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `profileId` | string | Yes | — | Unique ID |
| `name` | string | Yes | — | Display name shown in menu and report |
| `connectionName` | string | No | — | Resolves host/port/user/password from the matching `connectionData[]` entry in `~/.secureSettings.json` via `resolveConnectionCredentials()`. Preferred over inline credentials. |
| `databaseHost` | string | No | `"localhost"` | MySQL hostname or IP — legacy fallback, only read when `connectionName` is absent or fails to resolve |
| `port` | int | No | `3306` | MySQL port — legacy fallback (also resolved from `connectionName` when present) |
| `user` | string | No | — | MySQL username — legacy fallback, only read when `connectionName` is absent or fails to resolve |
| `password` | string | No | — | MySQL password — legacy fallback, only read when `connectionName` is absent or fails to resolve |
| `databaseList` | array | No | — | Database names to dump (explicit mode). Leave empty to use `excludeDatabases` instead. |
| `excludeDatabases` | array | No | — | Used only when `databaseList` is empty. `resolveDatabaseList()` runs `SHOW DATABASES` on the resolved connection and dumps everything except these names. |
| `extraArgs` | array | No | `["--single-transaction","--routines","--triggers"]` | Extra `mysqldump` flags |
| `destinationFolder` | string | Yes | — | Primary output path |
| `altDestinationFolder` | string | No | `""` | Fallback output path |
| `zip` | int | No | `1` | `1` = compress each `.sql` to `.sql.zip` |
| `checkedByDefault` | bool | No | `false` | Pre-checked state in selection menu / used with `--no-menu` |

### `settings` Object

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `continueOnError` | bool | `true` | Continue run after a failed job |
| `showSummary` | bool | `true` | Show Backup Report after completion |
| `pauseOnComplete` | bool | `true` | Wait for Enter before exiting |

### `gitPushAll` Object

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `enabled` | bool | Yes | `false` | Default state for Git Push option in menu |
| `scriptPath` | string | Yes | — | Path to `gitPushAll.py` |
| `commitMessage` | string | No | `"Backup42"` | Commit message passed to the script |

### `s3Sync` Object

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `enabled` | bool | Yes | `false` | Default state for S3 Sync option in menu |
| `credentialsFile` | string | Yes | `"~/.AWS_CB9.json"` | AWS credentials JSON path |
| `syncAfterBackup` | bool | No | `true` | Auto-sync after jobs complete (when enabled) |
| `deleteRemoved` | bool | No | `false` | Default state for Clean Up After Sync option |
| `syncPaths` | array | Yes | `[]` | Local folders to sync to S3 |

### AWS Credentials JSON (`~/.AWS_CB9.json`)

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `aws_access_key_id` | string | Yes | IAM access key |
| `aws_secret_access_key` | string | Yes | IAM secret key |
| `bucket` | string | Yes | S3 bucket name |
| `folder` | string | No | S3 key prefix / folder |
| `region` | string | No | AWS region (default: `us-east-1`) |

---

*For end-user setup and usage, see [USER_MANUAL.md](USER_MANUAL.md).*
*For a quick overview, see [README.md](README.md).*
