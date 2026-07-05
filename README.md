# Backup42

**One command backs up your files *and* your MySQL databases, then syncs everything to AWS S3.**

Backup42 is a standalone, JSON-driven master backup tool. It runs a list of enabled **jobs** — each either a file/folder backup or a MySQL database backup — one after another, optionally zips the results, and can push the finished archives to Amazon S3. All functionality is embedded in a single script with no external script dependencies (CB9Lib is bundled).

---

## Table of Contents

1. [Overview](#overview)
2. [Features](#features)
3. [Requirements](#requirements)
4. [Installation](#installation)
5. [Alias Setup — Run From Anywhere](#alias-setup--run-from-anywhere)
6. [Configuration](#configuration)
7. [Usage & Examples](#usage--examples)
8. [Troubleshooting](#troubleshooting)
9. [Documentation](#documentation)
10. [License / Copyright](#license--copyright)

---

## Overview

Define your backup jobs once in `backup42Config.json`, then run `backup42.py`. It executes every enabled job in sequence, shows live progress and a per-phase status bar, and continues to the next job even if one fails (configurable). Perfect for a nightly cron that protects both a document tree and a set of databases in a single pass.

---

## Features

- **Files *and* databases in one run** — mix `folder` and `mysql` jobs freely.
- **Sequential job runner** — each job enabled/disabled with a single flag.
- **Fault tolerant** — a failed job doesn't stop the rest (configurable).
- **Compression** — optionally zip each backup subfolder, and delete the raw folder after zipping.
- **AWS S3 sync** — push archives to S3 after backups complete; `sync`-only mode available.
- **Fallback destinations** — `altDestinationFolder` used when the primary isn't mounted.
- **Live status dashboard** — per-phase ✓ / ❌ indicators (File Copy, Zipping, AWS S3, Cleanup).

---

## Requirements

| Requirement | Notes |
|-------------|-------|
| **macOS / Linux** | TUI/status display uses a Unix terminal. |
| **Python 3.10+** | CB9Lib is **bundled** (`CB9Lib/` beside the script) — no separate install. |
| **mysqldump / mysql client** | Only needed for `mysql` jobs. |
| **AWS CLI** | Only needed if you enable S3 sync. |

---

## Installation

```bash
git clone <REPOSITORY_URL> Backup42
cd Backup42
python3 backup42.py help
```

No `pip install` step — everything is standard library plus the bundled `CB9Lib/`.

---

## Alias Setup — Run From Anywhere

Launch from any directory by typing `backup42`.

### macOS / Linux (zsh or bash)

Add to `~/.zshrc` or `~/.bashrc`:

```bash
alias backup42='python3 ~/path/to/Backup42/backup42.py'
```

Reload and run:

```bash
source ~/.zshrc
backup42
```

**Alternative — symlink onto your `PATH`:**

```bash
chmod +x ~/path/to/Backup42/backup42.py
ln -s ~/path/to/Backup42/backup42.py /usr/local/bin/backup42
```

> **Windows:** not supported natively (Unix terminal + shell tooling). Use **WSL** and follow the Linux instructions.

---

## Configuration

Edit **`backup42Config.json`**. Sample configs are included (`backup42Config_new.json`, `backup42ConfigShort.json`, `backup42ConfigTest.json`).

```json
{
  "jobs": [
    { "enabled": true, "type": "folder", "profile": "docs",  "name": "Documents" },
    { "enabled": true, "type": "mysql",  "profile": "appDb", "name": "App Database" }
  ],
  "folderProfiles": [
    {
      "profileId": "docs",
      "destinationFolder": "/Volumes/Backup/docs",
      "altDestinationFolder": "~/Backups/docs",
      "sourceFolders": [ { "path": "~/Documents", "recursive": true, "extensions": [] } ],
      "zip": 1,
      "deleteAfterZip": 1
    }
  ],
  "mysqlProfiles": [
    {
      "profileId": "appDb",
      "name": "App Database",
      "databaseHost": "127.0.0.1",
      "port": 3306,
      "user": "backup",
      "password": ""
    }
  ]
}
```

| Section | Purpose |
|---------|---------|
| `jobs[]` | Ordered list of what to run: `enabled`, `type` (`folder`/`mysql`), `profile`, `name`. |
| `folderProfiles[]` | File backups: destinations, `sourceFolders[]`, `zip`, `deleteAfterZip`. |
| `mysqlProfiles[]` | Database backups: host/port/user/password and databases. |

> **Never hard-code secrets in a committed config.** Use a restricted DB user and keep real configs out of version control.

---

## Usage & Examples

```bash
python3 backup42.py          # Run all enabled backups + S3 sync
python3 backup42.py sync     # S3 sync only (skip backups)
python3 backup42.py help     # Usage information
```

**Cron example — nightly at 1 AM:**

```cron
0 1 * * * /usr/bin/python3 ~/path/to/Backup42/backup42.py >> ~/Documents/log/backup42.log 2>&1
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Destination "not accessible" | Mount the drive or rely on `altDestinationFolder`. |
| MySQL job fails to connect | Verify host/port/user/password; confirm `mysqldump` is on `PATH`. |
| S3 sync skipped/fails | Ensure the AWS CLI is installed and credentials are configured. |
| Status bar / colors look broken | Run in a real terminal (TTY); avoid piping the interactive run. |

---

## Documentation

| File | Contents |
|------|----------|
| `USER_MANUAL.md` | Full walkthrough |
| `TECHNICAL_REFERENCE.md` | Internals and architecture |
| `CHANGE_LOG.md` | Version history |

---

## License / Copyright

---
**Version:** 3.29
**Author:** Cloud Box 9 Inc.
**Maintainer / Owner:** Cloud Box 9 Inc.
**Last Updated:** Jul 5, 2026

Copyright © 2026 Cloud Box 9 Inc. All rights reserved.
