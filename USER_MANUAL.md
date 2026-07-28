# Backup42 — User Manual

**Version:** 3.23
**Last Updated:** Mar 28, 2026
**Maintainer:** Cloud Box 9 Inc.

---

## Table of Contents

1. [Installation & Requirements](#1-installation--requirements)
2. [First-Time Setup](#2-first-time-setup)
3. [Running a Backup](#3-running-a-backup)
4. [Profile Selection Menu](#4-profile-selection-menu)
5. [Understanding the Screen During Backup](#5-understanding-the-screen-during-backup)
6. [The Backup Report](#6-the-backup-report)
7. [Folder Backup Profiles](#7-folder-backup-profiles)
8. [MySQL Backup Profiles](#8-mysql-backup-profiles)
9. [Global Settings](#9-global-settings)
10. [AWS S3 Sync](#10-aws-s3-sync)
11. [Log File](#11-log-file)
12. [Using Alternate Config Files](#12-using-alternate-config-files)
13. [S3 Sync Without a Backup](#13-s3-sync-without-a-backup)
14. [Adding a New Profile](#14-adding-a-new-profile)
15. [Disabling a Profile by Default](#15-disabling-a-profile-by-default)
16. [Troubleshooting](#16-troubleshooting)

---

## 1. Installation & Requirements

### Requirements

| Requirement | Version | Install |
|------------|---------|---------|
| Python | 3.12+ | `brew install python@3.12` |
| CB9Lib | Latest | Located at `~/Documents/script/CB9Lib` |
| `mysqldump` | Any | Bundled with MySQL client tools |
| AWS CLI | Any | `brew install awscli` *(S3 sync only)* |

### Verify Installation

```bash
python3 --version
mysqldump --version
aws --version
```

---

## 2. First-Time Setup

### Step 1 — Verify the config file exists

```bash
ls ~/Documents/script/backup42/backup42Config.json
```

If it is missing, copy the template and edit it:
```bash
cp ~/Documents/script/backup42/backup42ConfigTest.json ~/Documents/script/backup42/backup42Config.json
```

### Step 2 — Set up the log directory

```bash
mkdir -p ~/Documents/log
```

### Step 3 — Set up AWS credentials (optional — only for S3 sync)

```bash
cp ~/Documents/script/backup42/.AWS_CB9.template.json ~/.AWS_CB9.json
chmod 600 ~/.AWS_CB9.json
```

Edit `~/.AWS_CB9.json` and replace the placeholder values:
```json
{
  "aws_access_key_id":     "YOUR_ACCESS_KEY",
  "aws_secret_access_key": "YOUR_SECRET_KEY",
  "bucket":                "your-bucket-name",
  "folder":                "backups",
  "region":                "us-east-1"
}
```

---

## 3. Running a Backup

### Standard Run

```bash
python3 ~/Documents/script/backup42/backup42.py
```

This opens the **Profile Selection Menu** where you choose which profiles and options to run before starting.

### Skip the Menu (automated / scripted use)

```bash
python3 ~/Documents/script/backup42/backup42.py --no-menu
```

Skips the menu entirely and runs all profiles that have `"checkedByDefault": true` in the config, using config defaults for all options.

### Other Commands

```bash
# S3 sync only — no backups
python3 ~/Documents/script/backup42/backup42.py sync

# Alternate config file
python3 ~/Documents/script/backup42/backup42.py --config backup42ConfigShort.json

# Help
python3 ~/Documents/script/backup42/backup42.py help
```

---

## 4. Profile Selection Menu

When you run the script normally, the profile selection menu appears first:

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
        ~/Documents/sites *
  [ ] BackupAllFilesShort
        ~/
        ~/Documents/script *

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

### Navigation Keys

| Key | Action |
|-----|--------|
| `↑` / `↓` | Move the cursor up or down |
| `Space` | Toggle the selected item on (`[✓]`) or off (`[ ]`) |
| `I` | Switch view between **Sources** (paths / database names) and **Destinations** |
| `B` / `Enter` | Begin backup with current selections |
| `Q` / `ESC` | Quit without running |

### Check States

| Display | Meaning |
|---------|---------|
| `[✓]` | Selected — will run |
| `[ ]` | Not selected — will be skipped |
| `[~]` | Disabled — parent option is off; cannot be toggled |

### Options

The five options below the profiles control what happens after backups complete:

| Option | Description |
|--------|-------------|
| **Compress Backups** | Run a post-backup compression sweep on `s3Sync.syncPaths` |
| **Clean Up Folders** | Delete uncompressed folders after compression (disabled if Compress is off) |
| **Git Push** | Run `gitPushAll.py` after backups to commit and push all repos |
| **S3 Sync** | Upload `.zip` files to AWS S3 after backups |
| **Clean Up After Sync** | Pass `--delete` to `aws s3 sync` (disabled if S3 Sync is off) |

> **Note:** For most setups, per-profile `zip: true` is sufficient. The **Compress Backups** option is an additional sweep and is only needed for specific S3 workflows.

### Info View (`[I]`)

Press **I** to toggle what is shown under each profile:
- **Sources** (default): shows source folders (with `*` for recursive) or database names
- **Destinations**: shows `destinationFolder` and `altDestinationFolder` for each profile

---

## 5. Understanding the Screen During Backup

Once you press **B** or **Enter**, the backup begins. The display has three fixed sections:

| Section | Position | Content |
|---------|----------|---------|
| **Header** | Top 5 rows | Title, version, action bar, separator |
| **Scroll area** | Middle | Live progress output |
| **Footer** | Bottom 3 rows | Keyboard shortcut legend, copyright |

### Action Bar

The header's action bar shows the status of each backup phase:

```
 ✓ Backup Files | ▶ Backup Databases | ○ Zipping | ○ AWS S3 Upload | ○ Complete
```

| Symbol | Meaning |
|--------|---------|
| `✓` (green) | Phase completed successfully |
| `❌` (red) | Phase completed with errors |
| `▶` (yellow) | Currently running |
| `○` (dim) | Not yet started |

### Interrupting a Backup

Press **ESC** at any time. The current job completes (backups are never cut mid-file), then the script stops and shows the cleanup prompt:

```
=================================================================================
 Backup42 v3.23  [Interrupted]
=================================================================================

  Backup was interrupted. The following output was created this run:

    ~/…/backupAshCode2026/2026-03-28_BackupAllFiles.zip
    ~/…/backupAshDB2026/2026-03-28_BPAMySQL_BPACMSDB1.sql.zip

=================================================================================
  [Enter] Clean Up Partial Backups   [E] Exit Without Cleanup
=================================================================================
```

- **Enter** — deletes all listed output, logs each deletion, then exits
- **E** — exits immediately, leaving files on disk

---

## 6. The Backup Report

When all jobs finish, the script pauses and displays the **Backup Report**:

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
    ✅  docInfo
    ✅  AgentFirst
    ✅  SQLAssist
    ✅  Zipped

────────────────────────────────────────
  Duration:  0:04:22
  Start:     Mar 28, 2026  10:12 am
  End:       Mar 28, 2026  10:16 am
────────────────────────────────────────
```

### Report Icons

| Icon | Meaning |
|------|---------|
| ✅ | Succeeded |
| ❌ | Failed or not found |
| ⍉ | Disabled / not applicable |

Press **Enter** to exit after reviewing the report.

---

## 7. Folder Backup Profiles

Defined in the `"folderProfiles"` array in `backup42Config.json`.

```json
{
  "profileId":            "BackupAllFiles",
  "destinationFolder":    "~/Library/CloudStorage/GoogleDrive-.../My Drive/backup/...",
  "altDestinationFolder": "/Volumes/CB9_SSK/backup/backupAshCode2026",
  "sourceFolders": [
    { "path": "~/Documents/script",   "recursive": 1 },
    { "path": "~/Documents/sites",    "recursive": 1 },
    { "path": "~/", "recursive": 0, "extensions": [".json", ".yaml", ".md", ".txt"] }
  ],
  "zip":              true,
  "deleteAfterZip":   true,
  "checkedByDefault": true
}
```

### Profile Fields

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `profileId` | string | — | Unique identifier |
| `destinationFolder` | string | — | Primary backup destination |
| `altDestinationFolder` | string | `""` | Fallback if primary is unavailable |
| `sourceFolders` | array | — | List of source folder objects (see below) |
| `zip` | bool/int | `false` | Compress output folder to `.zip` after copying |
| `deleteAfterZip` | bool/int | `false` | Delete the unzipped folder after compressing |
| `checkedByDefault` | bool | `false` | Pre-check this profile in the selection menu |

### Source Folder Object Fields

| Field | Type | Description |
|-------|------|-------------|
| `path` | string | Source directory (supports `~`) |
| `recursive` | int | `1` = include all subfolders; `0` = top-level files only |
| `extensions` | array | Optional — if set, only copy files with these extensions |

### Output Folder Naming

Each run creates a timestamped folder in the destination:

```
~/…/backupAshCode2026/
  2026-03-28_1012_BackupAllFiles/    ← copied files (deleted if deleteAfterZip=true)
  2026-03-28_1012_BackupAllFiles.zip ← zip archive (if zip=true)
```

> **Fallback:** If `destinationFolder` does not exist, the script uses `altDestinationFolder`.

---

## 8. MySQL Backup Profiles

Defined in the `"mysqlProfiles"` array.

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

### Profile Fields

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `profileId` | string | — | Unique identifier |
| `name` | string | — | Display name shown in menu and during backup |
| `connectionName` | string | — | Looks up host/port/username/password from the matching `connectionData[]` entry in `~/.secureSettings.json`. Preferred — keeps credentials out of this config file. |
| `databaseHost` | string | `"localhost"` | MySQL server hostname or IP — legacy fallback used only when `connectionName` is not set |
| `port` | int | `3306` | MySQL port — legacy fallback (also resolved from the `connectionName` entry when present) |
| `user` | string | — | MySQL username — legacy fallback used only when `connectionName` is not set |
| `password` | string | — | MySQL password — legacy fallback used only when `connectionName` is not set |
| `databaseList` | array | — | Database names to export. If left empty, `excludeDatabases` is used instead. |
| `excludeDatabases` | array | — | Only used when `databaseList` is empty. The script runs `SHOW DATABASES` on the resolved connection and backs up everything except these names — new databases are picked up automatically on future runs. |
| `extraArgs` | array | `["--single-transaction","--routines","--triggers"]` | Additional `mysqldump` flags |
| `destinationFolder` | string | — | Primary output folder |
| `altDestinationFolder` | string | `""` | Fallback output folder |
| `zip` | int | `1` | `1` = compress each `.sql` to `.sql.zip` |
| `checkedByDefault` | bool | `false` | Pre-check this profile in the selection menu |

### Output Naming

```
~/…/backupAshDB2026/
  2026-03-28_1012_BPAMySQL_DB/         ← folder (removed if all files zipped)
  2026-03-28_1012_BPAMySQL_BPACMSDB1.sql.zip
  2026-03-28_1012_BPAMySQL_docInfo.sql.zip
  ...
```

### Connection Test

Before dumping, the script runs `mysqladmin ping`. If the host is unreachable the job fails immediately and (if `continueOnError = true`) the script moves on.

### Zero-Byte Alert

If a `.sql` file is 0 bytes after the dump, the script logs an `ALERT`, deletes the file, and marks that database failed.

---

## 9. Global Settings

```json
"settings": {
  "continueOnError": true,
  "showSummary":     true,
  "pauseOnComplete": true
}
```

| Setting | Type | Default | Description |
|---------|------|---------|-------------|
| `continueOnError` | bool | `true` | If `true`, a failed job does not stop remaining jobs |
| `showSummary` | bool | `true` | Display the Backup Report after completion |
| `pauseOnComplete` | bool | `true` | Wait for Enter keypress before exiting |

> **Note:** `compressFiles` and `deleteFolderAfterCompressed` have been removed from settings. Per-profile `zip` and `deleteAfterZip` handle compression for each job. The **Compress Backups** option in the selection menu is a separate post-run sweep only needed for S3-prep workflows.

---

## 10. AWS S3 Sync

S3 sync uploads `.zip` files from your backup destinations to an S3 bucket.

### Configuration

```json
"s3Sync": {
  "enabled":         false,
  "credentialsFile": "~/.AWS_CB9.json",
  "syncAfterBackup": true,
  "deleteRemoved":   true,
  "syncPaths": [
    "/Volumes/CB9_SSK/backup/backupAshCode2026",
    "/Volumes/CB9_SSK/backup/backupAshDB2026"
  ]
}
```

| Setting | Type | Description |
|---------|------|-------------|
| `enabled` | bool | Base default; overridden by the **S3 Sync** toggle in the selection menu |
| `credentialsFile` | string | Path to AWS credentials JSON |
| `syncAfterBackup` | bool | Auto-sync after all backup jobs finish |
| `deleteRemoved` | bool | Base default for `--delete` flag; overridden by **Clean Up After Sync** toggle |
| `syncPaths` | array | Local directories to sync to S3 |

### AWS Credentials File

```json
{
  "aws_access_key_id":     "YOUR_KEY",
  "aws_secret_access_key": "YOUR_SECRET",
  "bucket":                "cb9-09",
  "folder":                "backup",
  "region":                "us-east-1"
}
```

```bash
chmod 600 ~/.AWS_CB9.json
```

---

## 11. Log File

All job output is written to a single log file:

```
~/Documents/log/backup42.log
```

Configured via `"logFile"` in `backup42Config.json`.

### Viewing the Log

```bash
tail -f ~/Documents/log/backup42.log      # Live tail
grep "ALERT\|ERROR\|FAIL" ~/Documents/log/backup42.log
```

---

## 12. Using Alternate Config Files

```bash
python3 ~/Documents/script/backup42/backup42.py --config backup42ConfigShort.json
python3 ~/Documents/script/backup42/backup42.py -c backup42ConfigTest.json
python3 ~/Documents/script/backup42/backup42.py --config /path/to/myConfig.json
```

### Config Files

| Config | Use case |
|--------|----------|
| `backup42Config.json` | Full production backup — all profiles |
| `backup42ConfigShort.json` | Quick backup — subset of profiles |
| `backup42ConfigTest.json` | Safe testing — small/local targets only |
| `backup42Config_BPA5.json` | BPA5 server-specific jobs |

---

## 13. S3 Sync Without a Backup

```bash
python3 ~/Documents/script/backup42/backup42.py sync
```

Accepted commands: `sync`, `s3`, `upload` (all identical).

---

## 14. Adding a New Profile

### Add a Folder Backup Profile

Add an entry to `folderProfiles` in `backup42Config.json`:

```json
{
  "profileId":            "MyNewBackup",
  "destinationFolder":    "~/Library/CloudStorage/.../My Drive/backup/myData",
  "altDestinationFolder": "/Volumes/CB9_SSK/backup/myData",
  "sourceFolders": [
    { "path": "~/Documents/myProject", "recursive": 1 }
  ],
  "zip":              true,
  "deleteAfterZip":   true,
  "checkedByDefault": false
}
```

The profile will appear in the selection menu on next launch. Set `"checkedByDefault": true` to pre-check it.

### Add a MySQL Backup Profile

Add a matching entry to `~/.secureSettings.json`'s `connectionData[]` first:

```json
{
  "connectionName": "MyDB01-MySQL",
  "connectionType": "MySQL",
  "host":           "localhost",
  "port":           3306,
  "username":       "backupUser",
  "password":       "password"
}
```

Then reference it by `connectionName` in `backup42Config.json` — no credentials live here:

```json
{
  "profileId":            "MyDB01",
  "name":                 "My Database Backup",
  "connectionName":       "MyDB01-MySQL",
  "databaseList":         ["myDatabase"],
  "extraArgs":            ["--single-transaction"],
  "destinationFolder":    "~/Library/CloudStorage/.../My Drive/backup/myDBBackup",
  "altDestinationFolder": "",
  "zip":              1,
  "checkedByDefault": false
}
```

> To back up every database on the server instead of naming them one at a time, set `"databaseList": []` and add `"excludeDatabases": [...]` with the names to skip (e.g. `information_schema`, `performance_schema`, `sys`).

If you'd rather skip `~/.secureSettings.json` for a one-off profile, `databaseHost`/`port`/`user`/`password` can still be set directly on the profile instead of `connectionName`.

---

## 15. Disabling a Profile by Default

Set `"checkedByDefault": false` on the profile. It will appear unchecked in the selection menu but can be toggled on manually for any run.

```json
{
  "profileId":        "BackupAllFilesShort",
  ...
  "checkedByDefault": false
}
```

---

## 16. Troubleshooting

### Config validation error

```bash
python3 -c "import json; json.load(open('backup42Config.json'))"
```

### Source folder skipped

If a source folder doesn't exist it is logged and skipped. Check the log:
```bash
grep "not found\|skipped" ~/Documents/log/backup42.log
```

### MySQL dump is 0 bytes

Common causes: wrong database name, insufficient privileges, or host/port unreachable. Check for `ALERT` entries in the log.

### S3 credentials error

```bash
ls -la ~/.AWS_CB9.json
python3 -c "import json, os; json.load(open(os.path.expanduser('~/.AWS_CB9.json')))"
```

### Destination folder not found

If both `destinationFolder` and `altDestinationFolder` are unavailable the job fails. Verify the external drive is mounted:
```bash
ls /Volumes/
```

### Log file growing too large

```bash
mv ~/Documents/log/backup42.log ~/Documents/log/backup42_$(date +%Y%m%d).log
```

---

*For technical implementation details, see [TECHNICAL_REFERENCE.md](TECHNICAL_REFERENCE.md).*
