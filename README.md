# Backup42

Standalone backup orchestration script that manages file/folder backups, MySQL database backups, and AWS S3 synchronization — all from a single command and a single config file.

- **Location:** `~/Documents/script/backup42/`
- **Script:** `backup42.py`
- **Version:** v3.23 (Mar 28, 2026)
- **Python:** 3.12+
- **Maintainer:** Cloud Box 9 Inc.

---

## Overview

Backup42 is a self-contained Python script with no external script dependencies. On launch it presents an interactive profile selection menu — choose which backup profiles and options to run, then press **B** or **Enter** to begin. A stationary header/footer with real-time action bar keeps the terminal clean during long runs.

---

## Files

| File | Description |
|------|-------------|
| `backup42.py` | Main script — all logic embedded, no external scripts required |
| `backup42Config.json` | Active configuration file |
| `backup42Config_YYYY-MM.json` | Archived monthly config snapshots |
| `backup42ConfigShort.json` | Short/quick backup profile subset |
| `backup42ConfigTest.json` | Safe test configuration |
| `backup42Config_BPA5.json` | BPA5 server-specific config |
| `.AWS_CB9.template.json` | AWS credentials template (no real credentials) |
| `README.md` | This documentation |

---

## Quick Start

```bash
# Launch with interactive profile selection menu
python3 ~/Documents/script/backup42/backup42.py

# Skip the menu — run checkedByDefault profiles immediately
python3 ~/Documents/script/backup42/backup42.py --no-menu

# S3 sync only — skip backups
python3 ~/Documents/script/backup42/backup42.py sync

# Use an alternate config file
python3 ~/Documents/script/backup42/backup42.py --config backup42ConfigShort.json

# Show help
python3 ~/Documents/script/backup42/backup42.py help
```

---

## Commands

| Argument | Description |
|----------|-------------|
| *(none)* | Show profile selection menu, then run selected profiles |
| `--no-menu` | Skip menu — run all profiles with `checkedByDefault: true` |
| `sync` / `s3` / `upload` | Run S3 sync only — skip all backup jobs |
| `--config NAME.json` | Load an alternate config file (looks in script folder) |
| `-c NAME.json` | Shorthand for `--config` |
| `help` / `-h` / `--help` / `?` | Display usage information |

---

## Profile Selection Menu

On launch, a full-screen menu displays all configured profiles and run options:

```
=================================================================================
 Backup42 v3.23  [Profile Selection — Sources]
=================================================================================

  Folder Profiles
  ────────────────────────────────────────
▶ [✓] BackupAllFiles
        ~/ - Limited to ".cnf", ".conf", ".json", ...
        ~/Documents
        ~/Documents/script *
        ...
  [ ] BackupAllFilesShort
        ~/
        ~/Documents/script *
        ...

  MySQL Profiles
  ────────────────────────────────────────
  [✓] BPA5 CB9 AWS MySQL — Full
        Databases: BPACMSDB1, docInfo, AgentFirst, SQLAssist
  [ ] BPA5 CB9 AWS MySQL — Short
        Databases: docInfo, AgentFirst

  Options
  ────────────────────────────────────────
  [ ] Compress Backups
  [~]   Clean Up Folders
  [✓] Git Push
  [ ] S3 Sync
  [~]   Clean Up After Sync

=================================================================================
 [↑↓] Navigate  [Space] Toggle  [I] Destinations  [B/Enter] Begin  [Q/ESC] Quit
=================================================================================
```

### Menu Keys

| Key | Action |
|-----|--------|
| `↑` / `↓` | Move cursor up/down through profiles and options |
| `Space` | Toggle the selected item on/off |
| `I` | Toggle between Sources view and Destinations view |
| `B` / `Enter` | Begin backup with current selections |
| `Q` / `ESC` | Quit without running |

### Check States

| Display | Meaning |
|---------|---------|
| `[✓]` | Selected — will run |
| `[ ]` | Not selected — will be skipped |
| `[~]` | Disabled — dependent on a parent option that is off |

### Option Dependency Rules

- **Clean Up Folders** is disabled when **Compress Backups** is off
- **Clean Up After Sync** is disabled when **S3 Sync** is off

---

## Keyboard Controls During Backup

| Key | Running |
|-----|---------|
| `ESC` | Interrupt backup (offers cleanup prompt after stopping) |

### ESC Interrupt — Cleanup Prompt

If you press ESC during a backup, a prompt appears after the current job completes:

```
 [Enter] Clean Up Partial Backups   [E] Exit Without Cleanup
```

- **Enter** — deletes all output files/folders created during this run, then exits
- **E** — exits immediately, leaving created files on disk

---

## Configuration Overview

All settings live in `backup42Config.json`. The `jobs` section has been removed — profiles are selected interactively at runtime using `checkedByDefault`.

```json
{
  "_metadata": { "project": "Backup42", "version": "3.2", ... },
  "welcomeMessage": "...",
  "byeMessage":     "...",
  "logFile":        "~/Documents/log/backup42.log",
  "ignoreFiles":    [".DS_Store", ".git", ".ini", ".localized"],
  "folderProfiles": [ ... ],
  "mysqlProfiles":  [ ... ],
  "settings":       { ... },
  "gitPushAll":     { ... },
  "s3Sync":         { ... },
  "successAudio":   "...",
  "failureAudio":   "..."
}
```

### Folder Profile

```json
{
  "profileId":            "BackupAllFiles",
  "destinationFolder":    "~/Library/CloudStorage/GoogleDrive-.../My Drive/backup/...",
  "altDestinationFolder": "/Volumes/CB9_SSK/backup/backupAshCode2026",
  "sourceFolders": [
    { "path": "~/Documents/script", "recursive": 1 },
    { "path": "~/", "recursive": 0, "extensions": [".json", ".yaml", ".md"] }
  ],
  "zip":              true,
  "deleteAfterZip":   true,
  "checkedByDefault": true
}
```

### MySQL Profile

Credentials are looked up by `connectionName` from `~/.secureSettings.json`
(`connectionData[]`, matched on its own `connectionName` field) — nothing
secret is stored in `backup42Config.json` itself. `databaseHost`/`port`/
`user`/`password` still work directly on the profile as a legacy fallback
if `connectionName` is omitted.

Databases to back up can be listed explicitly with `databaseList`, or —
to back up every database on the server except a few — leave `databaseList`
empty and set `excludeDatabases` instead. When `databaseList` is empty,
the script runs `SHOW DATABASES` against the resolved connection and backs
up everything except the names in `excludeDatabases`, so newly created
databases are picked up automatically on the next run.

```json
{
  "profileId":            "BPAMySQL",
  "name":                 "BPA5 CB9 AWS MySQL — Full",
  "connectionName":       "BPA4a-MySQL-1",
  "databaseList":         [],
  "excludeDatabases":     ["information_schema", "performance_schema", "sample", "sys"],
  "extraArgs":            ["--single-transaction", "--routines", "--triggers"],
  "destinationFolder":    "~/Library/CloudStorage/GoogleDrive-.../My Drive/backup/...",
  "altDestinationFolder": "/Volumes/CB9_SSK/backup/backupAshDB2026",
  "zip":              1,
  "checkedByDefault": true
}
```

`~/.secureSettings.json` connection entry format (`connectionData[]`):

```json
{
  "connectionName": "BPA4a-MySQL-1",
  "connectionType": "MySQL",
  "desc":           "BPA4a All MySQL Databases (Server Level)",
  "host":           "3.209.18.178",
  "port":           3306,
  "username":       "BPABackupAdmin",
  "password":       "..."
}
```

### Settings

```json
"settings": {
  "continueOnError": true,
  "showSummary":     true,
  "pauseOnComplete": true
}
```

### S3 Sync

```json
"s3Sync": {
  "enabled":         false,
  "credentialsFile": "~/.AWS_CB9.json",
  "syncAfterBackup": true,
  "deleteRemoved":   true,
  "syncPaths":       ["/Volumes/CB9_SSK/backup/..."]
}
```

---

## AWS Credentials

Create `~/.AWS_CB9.json`:

```json
{
  "aws_access_key_id":     "YOUR_ACCESS_KEY",
  "aws_secret_access_key": "YOUR_SECRET_KEY",
  "bucket":                "bucket-name",
  "folder":                "optional-folder-prefix",
  "region":                "us-east-1"
}
```

```bash
chmod 600 ~/.AWS_CB9.json
```

Requires AWS CLI: `brew install awscli`

---

## Backup Report

After all jobs complete, a summary is displayed:

```
 BACKUP REPORT
────────────────────────────────────────
 📂 BackupAllFiles
    ✅  ~/Documents/script
    ✅  ~/Documents/sites
    ❌  /Volumes/Missing (not found)
    ✅  Zipped
    ✅  Deleted After Zip

 📊 BPA5 CB9 AWS MySQL — Full
    ✅  BPACMSDB1
    ✅  AgentFirst
    ❌  docInfo
    ✅  Zipped
────────────────────────────────────────
  Duration:  0:04:22
  Start:     Mar 15, 2026  10:12 am
  End:       Mar 15, 2026  10:16 am
────────────────────────────────────────
```

---

## Dependencies

| Dependency | Purpose | Install |
|-----------|---------|---------|
| Python 3.12+ | Runtime | `brew install python@3.12` |
| CB9Lib | Utility functions | `~/Documents/script/CB9Lib` |
| `mysqldump` | MySQL export | Bundled with MySQL client tools |
| AWS CLI | S3 sync (optional) | `brew install awscli` |

---

## Author

Cloud Box 9 Inc.

*See [USER_MANUAL.md](USER_MANUAL.md) for step-by-step setup and usage.*
*See [TECHNICAL_REFERENCE.md](TECHNICAL_REFERENCE.md) for implementation details.*
