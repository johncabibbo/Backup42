#!/opt/homebrew/opt/python@3.12/libexec/bin/python3
# =============================================================================
# Filename: backup42.py
# Project: Backup42
# Version: 3.33
# Last Modified Date: 2026-07-28
# Category: Backup
# OS: Mac
# Maintainer: Cloud Box 9
# -----------------------------------------------------------------------------
# Description:
#   Standalone master backup script that handles both file/folder backups
#   and MySQL database backups. All functionality is embedded - no external
#   script dependencies.
#
# Usage:
#   python3 backup42.py          # Run all backups + S3 sync
#   python3 backup42.py sync     # S3 sync only (skip backups)
#   python3 backup42.py help     # Show usage information
#
# Features:
#   • Runs all enabled backup jobs sequentially
#   • Displays progress and status for each backup
#   • Continues to next backup even if one fails (configurable)
#   • Jobs can be enabled/disabled in the config file
#   • Supports both file/folder backups and MySQL database backups
#   • Optional compression of backup subfolders
#   • Optional AWS S3 sync after backups complete
#
# Config File Structure (backup42Config.json):
#   jobs[] - List of backup jobs to run
#     • enabled: true/false
#     • type: "folder" or "mysql"
#     • profile: profileId to use from folderProfiles or mysqlProfiles
#     • name: Display name for the job
#
#   folderProfiles[] - File/folder backup profiles
#     • profileId: Unique identifier
#     • destinationFolder: Primary backup destination
#     • altDestinationFolder: Fallback if primary unavailable
#     • sourceFolders[]: Array of {path, recursive, extensions}
#     • zip: 1 to create ZIP archive
#     • deleteAfterZip: 1 to remove folder after zipping
#     • s3Sync{}: Optional per-profile override — see s3Sync{} below.
#         Only meaningful when the global s3Sync.enabled is false; if the
#         global setting is true it overrides every profile's own setting.
#
#   mysqlProfiles[] - MySQL database backup profiles
#     • profileId: Unique identifier
#     • name: Display name (shown during backup)
#     • connectionName: Looks up host/port/username/password from the
#         connectionData[] entry with this connectionName in
#         ~/.secureSettings.json (see loadSecureConnection()). Preferred —
#         keeps credentials out of this config file.
#     • databaseHost, port, user, password: Connection details, used only
#         as a legacy fallback when connectionName is not set on the profile.
#     • databaseList[]: Databases to back up (explicit list)
#     • excludeDatabases[]: Alternative to databaseList — if databaseList is
#         empty/omitted and this is set, the script queries SHOW DATABASES
#         on the server and backs up everything except the names listed here
#         (e.g. ["performance_schema", "sample", "sys"]). databaseList always
#         wins if both are present.
#     • extraArgs[]: Additional mysqldump arguments
#     • destinationFolder, altDestinationFolder: Backup destinations
#     • zip: 1 to compress SQL dumps
#     • s3Sync{}: Optional per-profile override — see s3Sync{} below.
#
#   settings{} - Global settings
#     • continueOnError, showSummary, pauseOnComplete
#     • compressFiles, deleteFolderAfterCompressed
#
#   s3Sync{} - AWS S3 sync configuration. Runs once, after all selected
#   backup jobs finish, uploading zipped backups to the S3 bucket named in
#   credentialsFile (see loadAwsCredentials()).
#     • enabled: Master switch. When true, ALL configured syncPaths[] are
#       synced regardless of any per-profile s3Sync.enabled setting — the
#       global switch overrides the profiles. When false, no global sync
#       runs, but any selected folderProfiles/mysqlProfiles entry with its
#       own s3Sync.enabled = true still gets its altDestinationFolder (or
#       destinationFolder if no alt is set) synced individually.
#     • credentialsFile: Path to the AWS credentials JSON (bucket, folder,
#       region, aws_access_key_id, aws_secret_access_key).
#     • syncAfterBackup: If false, skip the S3 phase entirely for this run
#       even if enabled is true (used by the `sync`-only CLI mode instead).
#     • deleteRemoved: Passes `--delete` to `aws s3 sync`. Since the sync
#       command runs with `--exclude "*" --include "*.zip"`, this makes AWS
#       delete any *.zip file that exists in the destination S3 folder but
#       no longer exists in the corresponding local sync path — i.e. it
#       prunes stale/rotated backup zips from S3 so the bucket mirrors
#       exactly what's on disk locally. It does NOT touch non-zip objects
#       and does NOT delete anything locally. Can be set globally and/or
#       per-profile; a profile's own deleteRemoved falls back to the global
#       value when the profile doesn't specify one.
#     • syncPaths[]: Local paths to sync when the global override (enabled)
#       is true. Each entry is a plain path string, or {"path", "deleteRemoved"}
#       to override deleteRemoved for that one path.
#
# -----------------------------------------------------------------------------
# Revision History:
# -----------------------------------------------------------------------------
# v3.33 (2026-07-28)
#   • Selection menu / preview screen: a source folder's extension filter now
#     reads "~/ - Limited to ".cnf", ".conf", ..." instead of the old
#     bracketed "~/ [".cnf", ".conf", ...]" — clearer at a glance.
# v3.32 (2026-07-28)
#   • mysqlProfiles can now use connectionName instead of storing
#     databaseHost/user/password directly in the config file. Credentials
#     are looked up by connectionName in ~/.secureSettings.json's
#     connectionData[] (added loadSecureConnection() and
#     resolveConnectionCredentials()). databaseHost/user/password still
#     work as a legacy fallback for any profile without a connectionName.
#     port now also resolves from the secureSettings entry (falls back to
#     3306).
# v3.31 (2026-07-28)
#   • mysqlProfiles can now use excludeDatabases[] instead of listing every
#     database individually. When databaseList[] is empty, the script runs
#     SHOW DATABASES on the server and backs up everything except the names
#     in excludeDatabases[]. Added resolveDatabaseList() (used at backup
#     time) and databaseListForDisplay() (used by the preview/menu screens,
#     which never hit the network).
# v3.30 (2026-07-16)
#   • folderProfiles/mysqlProfiles entries can now carry their own optional
#     s3Sync{enabled, deleteRemoved} object. When the global s3Sync.enabled
#     is false, any selected profile with its own s3Sync.enabled=true gets
#     its altDestinationFolder (or destinationFolder) synced to S3 at the
#     same final AWS Sync phase — the global setting still overrides/forces
#     sync for everything when it's true.
#   • New _collectProfileS3Targets() helper builds the per-profile sync
#     target list; syncToS3() now accepts syncPaths entries as either plain
#     path strings or {"path","deleteRemoved"} dicts.
#   • Zipping phase now reads syncPaths from the raw config s3Sync section
#     (not the run's resolved s3Config) so folder discovery for compression
#     is unaffected by which profiles opted into S3 sync this run.
# v3.29 (2026-06-20)
#   • Added a 3-second startup countdown after profile selection: once the
#     user presses Enter/B to begin, the execution header/footer is drawn and
#     large ASCII-art digits (3..2..1) count down in the scroll region before
#     the backup starts.
#   • During the countdown the user may press ESC or Q to cancel — this aborts
#     the run and shows the normal exit screen (Start Time begins only after
#     the countdown completes).
#   • New _show_startup_countdown() helper and _COUNTDOWN_GLYPHS block-digit
#     glyphs; bumped displayed VERSION to v3.29 to match header.
# v3.28 (2026-04-19)
#   • Added error event notifications: _notify_docinfo(error) now fires per
#     failed job (folder and MySQL loops) and on unhandled crashes via
#     except Exception in the entry point.
#   • Added _global_config module-level var so crash handler can reach config.
# v3.27 (2026-04-18)
#   • Fixed zipSqlFile(): replaced subprocess call to `zip` binary with
#     Python's zipfile module — `zip` is not installed on BPA5 (Linux).
# v3.26 (2026-04-18)
#   • Added _notify_docinfo() helper to POST start/end events to DocInfo
#     serverJobLogAdd XHR endpoint using config keys: docInfoXhrUrl,
#     serverJobId, docInfoSharedSecret. Network failures are silently ignored.
#   • Added urllib.request / urllib.parse imports.
#   • Called _notify_docinfo() after BACKUP42 STARTED and BACKUP42 COMPLETED
#     log lines in main().
# v3.25 (2026-03-28)
#   • Header condensed from 9 rows to 7: profile name moved onto the title row
#     (row 2: " Backup42 v3.25 [backup42Config]"); Start Time and End Time
#     combined onto one line (row 4); Run Time on row 5; action bar on row 6.
#   • HEADER_LINES 9→7, MIN_HEIGHT 16→14.
#   • _update_time_rows() and _update_action_row() updated to match new rows.
# v3.24 (2026-03-28)
#   • Fixed freeze: added timeout=10 to mysqlPing() subprocess.run so it
#     returns False instead of hanging when the DB host is unreachable.
#   • Fixed freeze: added timeout=300 to syncToS3() subprocess.run; added
#     subprocess.TimeoutExpired handler to report and continue cleanly.
#   • New 9-row header: added Executing, Start Time, Run Time (counting up),
#     and End Time rows between the title bar and the action bar.
#   • HEADER_LINES 5→9, MIN_HEIGHT 12→16.
#   • New module globals: _run_start_time, _run_end_time, _current_profile,
#     _timer_thread, _timer_stop.
#   • New functions: _update_time_rows(), _timer_loop(), _start_timer(),
#     _stop_timer() — background thread updates Run Time row every second.
#   • _update_action_row() now writes to row 8 (was row 4).
#   • main() and runSyncOnly() set timing globals and start/stop timer.
# v3.23 (2026-03-27)
#   • Added interactive profile selection menu (full-screen, ↑↓/Space/B/Q).
#   • Config format: jobs[] section removed; uses folderProfiles/mysqlProfiles
#     with checkedByDefault flag directly.
#   • Added --no-menu CLI flag: skips selection, runs checkedByDefault profiles.
#   • Options section: Compress, Clean Up Folders, Git Push, S3 Sync,
#     Clean Up After Sync — with dependency rules (clean up disabled when
#     parent is off).
#   • main() now accepts no_menu parameter; goes directly to running state
#     after selection (no idle wait loop).
# v3.22 (2026-03-28)
#   • Header: removed "Action:" label from action bar.
#   • Header row 5 (bottom separator) changed from - to =.
#   • Footer top row (first separator) changed from - to =.
#   • Exit screen: removed first blank line and blank lines above/below title.
# v3.21 (2026-03-28)
#   • Status bar shows ✓ (green) for phases that completed successfully and
#     ❌ (red) for phases that failed, matching SyncDocs pattern.
#   • Added _done_actions / _failed_actions module globals.
#   • Added _mark_action(action, success) helper.
#   • _build_action_bar() updated: ✓ done | ❌ failed | ▶ current | ○ pending.
#   • Per-phase tracking inserted after Backup Files, Backup Databases,
#     Zipping, and AWS S3 Upload phases.
#   • Globals reset to [] at start of each backup run.
# v3.20 (2026-03-26)
#   • Fixed header dashes (row 5) being overwritten by "Starting..." text when
#     backup phase begins: switched _save_cur()/_rest_cur() from ANSI SCO codes
#     (\033[s/u) to DEC DECSC/DECRC (\0337/\0338). ANSI SCO restore fails to
#     reposition correctly when the cursor moves outside the scroll region (to
#     row 4) and back, leaving cursor at row 4; the leading \n then lands on row 5.
# v3.19 (2026-03-26)
#   • Fixed footer dashes being overwritten during backup: replaced ensure_folder()
#     in copyFolder's recursive walk with os.makedirs(exist_ok=True) — the flood
#     of long [Created] path prints was auto-wrapping past the ANSI scroll region
#     boundary and landing on the footer row
#   • Added _print_line() helper: truncates to terminal width-1 before printing
#     to prevent any status line from wrapping into the footer
#   • "Copying …" status lines now use _print_line()
# v3.18 (2026-03-25)
#   • Added 'complete' legend state: footer changes to "Backups Complete.
#     Press Enter to Continue..." (bright green, bold) when backup finishes
#   • Removed separate pause("Backups complete. Continue...") line — the
#     updated legend is now the prompt; waits silently with input("")
# v3.17 (2026-03-24)
#   • HEADER_LINES 6→5: removed blank row between dashes and scroll region so
#     scroll content starts immediately below the dashes separator on row 5
#   • Scroll region now row 6 to (rows-3); header dashes on row 5 are always
#     stationary and never overwritten by scroll content
#   • Running state: only ESC quits; removed Q as a quit key while running
#   • Running legend updated: [Q/ESC] → [ESC]
# v3.16 (2026-03-24)
#   • Replaced print()-based startup summary with _draw_startup_content() which
#     uses absolute row positions — "Target Folders" now always anchored at top
#     of scroll region and never scrolls off; both labels and items at consistent
#     indentation (labels 2 spaces, items 4 spaces)
#   • Stored startup data at module level so SIGWINCH (terminal resize) redraws
#     the full startup content correctly
# v3.15 (2026-03-24)
#   • Startup summary: moved indent outside color_text so "Target Folders" label
#     renders with correct 2-space indent; fixed DIM+WHITE ANSI concatenation that
#     was corrupting terminal state and dropping leading spaces on the next line
#   • Folders and database names now indent at the same 4-space level
# v3.14 (2026-03-24)
#   • Action bar: changed separator from ", " to " | "
#   • Startup summary: shows Target Folders (with * for recursive) and Target Databases
#   • Config: added welcomeMessage and byeMessage fields
#   • welcomeMessage shown below header at startup; byeMessage shown on exit
# v3.13 (2026-03-22)
#   • After all backup phases, run gitPushAll.py --auto "Backup42" if
#     gitPushAll.enabled=true in backup42Config.json
#   • New "Git Push All" action row shown while running
#   • gitPushAll block in config: enabled, scriptPath, commitMessage
# v3.12 (2026-03-22)
#   • Added writeLogSeparator(); called after log_footer() for both folder and
#     MySQL backup jobs to write a plain dash separator line between jobs in the log
# -----------------------------------------------------------------------------
# v3.11 (2026-03-22)
#   • Renamed [V] View Log → [L] Log in legend (idle and running states)
#   • Updated KeyboardListener._dispatch to fire view_log_event on 'l'/'L'
# -----------------------------------------------------------------------------
# v3.10 (2026-03-19)
#   • Added successAudio/failureAudio support via config file
#   • Reads sound paths from backup42Config.json; falls back to audio/ defaults
#   • Plays success/failure sound on completion via CB9Lib play_sound()
# -----------------------------------------------------------------------------
# v3.09 (2026-03-15)
#   • Compression: log each syncPath searched and folders found (easier to diagnose)
#   • Compression: "no folder found" returns True (skip, not error) — only real failures count
#   • Report: "Delete After Zip" uses ✅/o instead of ⚠️/! — it's informational, not a warning
# -----------------------------------------------------------------------------
# v3.08 (2026-03-15)
#   • After backups complete, do not clear screen; show "Backups complete. Continue"
#   • Report displays after Enter is pressed (not before)
#   • Exit screen: add === line after copyright
# -----------------------------------------------------------------------------
# v3.07 (2026-03-15)
#   • Fix: expand ~ in logFile path before passing to log_header/log_footer
#   • writeLog: strip trailing whitespace from all log messages
#   • writeLog: use exist_ok=True when creating log directory
# -----------------------------------------------------------------------------
# v3.06 (2026-03-15)
#   • All output consolidated to single logFile (backup42.log)
#   • Removed per-profile log files (backup-{id}.log, backupMySQL-{id}.log)
#   • Log viewer [V] opens single log directly (no menu); renamed to [L] in v3.11
# -----------------------------------------------------------------------------
# v3.05 (2026-03-15)
#   • Optional config file arg: backup42.py [--config name.json] [sync]
#   • getS3BucketSize(): measure S3 bucket before/after sync
#   • runFolderBackup/runMySQLBackup return detail dicts for per-item report
#   • _print_detailed_report() replaces _print_summary() with per-job emoji status,
#     bucket size before/after/diff; written to terminal + log file
# -----------------------------------------------------------------------------
# v3.04 (2026-03-15)
#   • Get S3 bucket size before/after backups (when s3Sync enabled)
#   • New _print_detailed_report(): per-job emoji report (✅ ❌ ⍉ ⚠️)
#     Shows each source folder / DB with pass/fail, zip, s3Sync,
#     bucket size before/after, and backup size diff
#   • Report written to both terminal and log file
# -----------------------------------------------------------------------------
# v3.03 (2026-03-14)
#   • AWS S3 sync now pushes only .zip files (--exclude "*" --include "*.zip")
#   • Action bar: added "Complete" label at end of action steps
#   • Header: added dashes separator row below action bar (HEADER_LINES 5→6)
# -----------------------------------------------------------------------------
# v3.02 (2026-03-14)
#   • True stationary header+footer using ANSI scroll regions (DECSTBM)
#   • Header (rows 1-5) and footer (bottom 3 rows) fixed; output scrolls between
#   • KeyboardListener class: background thread reads stdin in cbreak mode
#     - Idle state: [B/Enter] Begin Backup, [V] View Log, [Q] Quit
#     - Running state: [P]/[V] grayed+ignored, [Q/Enter] quit
#   • Pre-flight [B/Enter] prompt before backup starts
#   • Log viewer: 3 options (master, folder, MySQL), opens via macOS 'open'
#   • SIGWINCH handler: full redraw on terminal resize
#   • Minimum terminal height guard (MIN_HEIGHT = 11 rows)
#   • All backup functions (runFolderBackup, runMySQLBackup, etc.) unchanged
# v3.01 (2026-03-14)
#   • Startup: clear screen, show header with action bar, pause 1.5s
#   • Stationary header+footer pattern (like File Activity): _header(phase)
#     clears screen and redraws header with current phase highlighted
#   • Action bar shows all phases; current phase is bold + bright yellow
#   • Footer legend ([P] Pause [V] View Log [Q/Enter] Quit + copyright) drawn
#     as part of every _header() call
#   • On completion: terminal alert bell + "Continue..." pause
#   • Closing screen: header + summary, then press Enter shows exit text below
#   • Phase-based job execution: folder jobs → DB jobs → Zipping → S3 Upload
#   • Updated __main__ to use new _header() for help/error display
# v3.0 (2026-02-20)
#   • Made standalone - no longer depends on external backup.py/backupMySQL.py
#   • Embedded all folder backup functionality
#   • Embedded all MySQL backup functionality
#   • Updated config structure with embedded profiles
#   • Single config file contains all backup definitions
#   • Removed unused config fields (jobId, description, desc, folderProfiles.name)
# v2.3 (2026-02-13)
#   • Added post-backup compression of subfolders
#   • New settings: compressFiles, deleteFolderAfterCompressed
#   • Compresses each subfolder in backup directory to .zip
#   • Optionally deletes original folder after compression
# v2.2 (2026-02-13)
#   • Added "sync" command to run S3 sync only (skip backups)
#   • Usage: backup42.py sync
#   • Useful for retrying S3 upload if it failed after backups completed
# v2.1 (2026-02-13)
#   • Added optional AWS S3 sync after backups complete
#   • Credentials stored in hidden file (~/.backup42_aws)
#   • Configurable via s3Sync section in config file
#   • Syncs specified local paths to S3 bucket/folder
# v2.0 (2026-02-13)
#   • Moved to dedicated backup42 subfolder
#   • Added config file support (backup42Config.json)
#   • Jobs are now configurable via config file
#   • Added enabled/disabled flag for jobs
#   • Added settings for continueOnError, showSummary, pauseOnComplete
# v1.01 (2026-01-14)
#   • Added logging to ~/Documents/log/backup42.log
#   • Logs start/end times, job results, and summary
# v1.0 (2026-01-14)
#   • Initial release
#   • Runs backup and backupMySQL profiles in sequence
# =============================================================================

import os
import sys
import json
import time
import shutil
import subprocess
import zipfile
import tty
import termios
import select
import signal
import threading
import glob
import urllib.request
import urllib.parse
from datetime import datetime
from pathlib import Path

# CB9Lib imports
sys.path.insert(0, os.path.expanduser("~/Documents/script/CB9Lib"))
from CB9Lib import (
    clear_screen, header, color_text, pause, get_width,
    RED, GREEN, YELLOW, CYAN, MAGENTA, WHITE, BOLD, DIM, RESET,
    BRIGHT_YELLOW, BRIGHT_GREEN,
    scriptStart, scriptEnd, ensure_folder, folder_exists, file_exists,
    get_timestamp, log_header, log_footer,
    get_project_sound, play_sound
)

# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------
VERSION     = "v3.30"
SCRIPT_NAME = "Backup42"
SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "backup42Config.json")

_DEFAULT_SOUND_SUCCESS = os.path.join(SCRIPT_DIR, "audio", "success.mp3")
_DEFAULT_SOUND_FAILURE = os.path.join(SCRIPT_DIR, "audio", "failure.wav")

# Ordered list of backup phases shown in the action bar
ACTIONS = ['Backup Files', 'Backup Databases', 'Zipping', 'Clean Up', 'AWS S3 Upload']

# Display layout constants
HEADER_LINES = 7    # rows 1-7:  ===, title+profile, ===, Start+End, RunTime, action bar, ===
FOOTER_LINES = 3    # bottom 3:  separator, legend, copyright
MIN_HEIGHT   = 14   # minimum terminal rows (7 header + 3 footer + 4 scroll)

# Module-level state (updated by _setup_display; read by SIGWINCH handler)
_term_cols      = 80
_term_rows      = 24
_current_action = ''
_current_state  = 'idle'
_done_actions   = []   # Phases that completed successfully (show ✓)
_failed_actions = []   # Phases that completed with errors  (show ❌)
_global_config  = {}   # Set early in main() so the crash handler can reach it

# Timer/header state (set in main before run begins)
_run_start_time  = None   # datetime when backup run started
_run_end_time    = None   # datetime when backup run ended (None while running)
_current_profile = ''     # config/profile name shown in Executing row
_timer_thread    = None   # background thread updating Run Time every second
_timer_stop      = None   # threading.Event to signal timer thread to exit

# Startup content — stored for SIGWINCH redraws
_startup_config     = None
_startup_jobs       = []
_startup_welcome    = ''
_startup_total_jobs = 0


# =============================================================================
# ANSI Escape Helpers
# =============================================================================

def _mv(row, col=1):
    """Move cursor to absolute row/col (1-indexed)."""
    return f"\033[{row};{col}H"

def _el():
    """Erase entire current line."""
    return "\033[2K"

def _set_sr(top, bottom):
    """Set ANSI scroll region (DECSTBM)."""
    return f"\033[{top};{bottom}r"

def _rst_sr():
    """Reset scroll region to full screen."""
    return "\033[r"

def _clr():
    """Clear entire screen (does not move cursor)."""
    return "\033[2J"

def _hide_cur():
    """Hide cursor."""
    return "\033[?25l"

def _show_cur():
    """Show cursor."""
    return "\033[?25h"

def _save_cur():
    """Save cursor position (DEC DECSC — more reliable than ANSI SCO with scroll regions)."""
    return "\0337"

def _rest_cur():
    """Restore saved cursor position (DEC DECRC — more reliable than ANSI SCO with scroll regions)."""
    return "\0338"


# =============================================================================
# KeyboardListener — background thread for key input during backup
# =============================================================================

class KeyboardListener:
    """
    Background thread that reads stdin in cbreak mode and fires threading.Events.

    States:
      'idle'    — [B/Enter] → start_event; [L] → view_log_event; [Q/Esc] → quit_event
      'running' — [P]/[L] ignored (grayed); [Q/ESC] → quit_event

    Usage:
      kb = KeyboardListener()
      kb.start()
      # ... wait on kb.start_event / kb.quit_event ...
      kb.set_state('running')
      # ... run backup jobs, check kb.quit_event between jobs ...
      kb.stop()   # joins thread, restores terminal settings
    """

    def __init__(self):
        self.start_event    = threading.Event()
        self.quit_event     = threading.Event()
        self.view_log_event = threading.Event()
        self._state         = 'idle'
        self._thread        = None
        self._stop_flag     = threading.Event()
        self._old_settings  = None
        self._lock          = threading.Lock()

    def set_state(self, state):
        with self._lock:
            self._state = state

    def get_state(self):
        with self._lock:
            return self._state

    def start(self):
        self._stop_flag.clear()
        self.start_event.clear()
        self.view_log_event.clear()
        # Note: do NOT clear quit_event — it may have been set before start()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """Signal the thread to stop, join it, and restore terminal settings."""
        self._stop_flag.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._restore_terminal()

    def _set_cbreak(self):
        """Switch stdin to cbreak mode (preserves OPOST so print() works)."""
        fd = sys.stdin.fileno()
        self._old_settings = termios.tcgetattr(fd)
        tty.setcbreak(fd)

    def _restore_terminal(self):
        """Restore stdin terminal settings saved by _set_cbreak()."""
        if self._old_settings is not None:
            try:
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._old_settings)
            except Exception:
                pass
            self._old_settings = None

    def _run(self):
        """Thread body: read characters from stdin and dispatch events."""
        self._set_cbreak()
        fd = sys.stdin.fileno()
        try:
            while not self._stop_flag.is_set():
                ready, _, _ = select.select([fd], [], [], 0.1)
                if not ready:
                    continue
                ch = sys.stdin.read(1)
                if ch:
                    self._dispatch(ch, fd)
        finally:
            self._restore_terminal()

    def _dispatch(self, ch, fd):
        """Map a keypress to an event based on current state."""
        # Handle escape sequences (arrow keys, etc.) — swallow them
        if ch == '\x1b':
            ready, _, _ = select.select([fd], [], [], 0.05)
            if ready:
                ch2 = sys.stdin.read(1)
                if ch2 == '[':
                    ready2, _, _ = select.select([fd], [], [], 0.05)
                    if ready2:
                        sys.stdin.read(1)   # discard arrow key byte
                return  # ESC sequence consumed — do not quit
            else:
                # Plain ESC keypress → quit
                self.quit_event.set()
                return

        state = self.get_state()

        if state == 'idle':
            if ch in ('\r', '\n', 'b', 'B'):
                self.start_event.set()
            elif ch in ('l', 'L'):
                self.view_log_event.set()
            elif ch in ('q', 'Q'):
                self.quit_event.set()

        else:  # 'running' — only ESC quits (handled above); all other keys ignored
            pass


# =============================================================================
# Display Functions — stationary header/footer via ANSI scroll regions
# =============================================================================

def _build_action_bar(current_action):
    """Return the formatted action bar string."""
    parts = []
    for action in ACTIONS:
        if action in _done_actions:
            parts.append(f"{GREEN}✓ {action}{RESET}")
        elif action in _failed_actions:
            parts.append(f"{RED}❌ {action}{RESET}")
        elif action == current_action:
            parts.append(f"{BOLD}{BRIGHT_YELLOW}▶ {action}{RESET}")
        else:
            parts.append(f"{DIM}{WHITE}○ {action}{RESET}")
    parts.append(f"{DIM}{WHITE}Complete{RESET}")
    return f" {' | '.join(parts)}"


def _build_legend(state):
    """Return the footer legend string for the given state."""
    if state == 'idle':
        return color_text(
            " [B/Enter] Begin Backup  [L] Log  [Q] Quit",
            fg=BRIGHT_YELLOW
        )
    elif state == 'complete':
        return color_text(
            "  Backups Complete. Press Enter to Continue...",
            fg=BRIGHT_GREEN, style=BOLD
        )
    else:
        return (
            f" {DIM}{WHITE}[P] Pause  [L] Log{RESET}"
            f"  {BRIGHT_YELLOW}[ESC] Quit{RESET}"
        )


def _setup_display(current_action, state='idle'):
    """
    Clear the screen, draw the stationary header and footer, set the ANSI
    scroll region to the rows between them, and leave the cursor at the
    top of the scroll region.

    Updates module-level _term_cols, _term_rows, _current_action, _current_state.
    """
    global _term_cols, _term_rows, _current_action, _current_state
    _current_action = current_action
    _current_state  = state

    size       = shutil.get_terminal_size()
    cols, rows = size.columns, size.lines
    _term_cols = cols
    _term_rows = rows

    if rows < MIN_HEIGHT:
        sys.stdout.write(f"\033[2J\033[1;1H")
        sys.stdout.write(
            color_text(
                f" Terminal too small — need at least {MIN_HEIGHT} rows (current: {rows}).",
                fg=YELLOW
            ) + "\r\n"
        )
        sys.stdout.flush()
        return

    w = cols
    out = []

    # Reset any existing scroll region, then clear screen
    out.append(_rst_sr())
    out.append(_clr())
    out.append(_hide_cur())

    # ── Header rows 1–7 ────────────────────────────────────────────────────
    profile_disp = _current_profile or os.path.splitext(os.path.basename(CONFIG_FILE))[0]
    out.append(_mv(1) + _el() + "=" * w)
    out.append(_mv(2) + _el() + f" {BOLD}{CYAN}{SCRIPT_NAME}{RESET} {MAGENTA}{VERSION}{RESET}"
                                f"  {DIM}{WHITE}[{profile_disp}]{RESET}")
    out.append(_mv(3) + _el() + "=" * w)

    # Rows 4-5: timing info (drawn from current module globals)
    if _run_start_time:
        start_disp = _run_start_time.strftime('%I:%M:%S %p').lstrip('0')
        elapsed    = ((_run_end_time or datetime.now()) - _run_start_time).total_seconds()
        h = int(elapsed // 3600); m = int((elapsed % 3600) // 60); s = int(elapsed % 60)
        run_disp   = f"{h:02d}:{m:02d}:{s:02d}"
        end_disp   = _run_end_time.strftime('%I:%M:%S %p').lstrip('0') if _run_end_time else 'Running...'
    else:
        start_disp = '--:--:--'
        run_disp   = '00:00:00'
        end_disp   = '--'
    out.append(_mv(4) + _el() + f" Start Time: {WHITE}{start_disp}{RESET}"
                                f"   End Time  : {WHITE}{end_disp}{RESET}")
    out.append(_mv(5) + _el() + f" Run Time  : {BRIGHT_YELLOW}{run_disp}{RESET}")

    out.append(_mv(6) + _el() + _build_action_bar(current_action))
    out.append(_mv(7) + _el() + "=" * w)   # = separator — scroll region starts below

    # ── Footer rows (last 3) ───────────────────────────────────────────────
    footer_top = rows - FOOTER_LINES + 1   # rows - 2
    out.append(_mv(footer_top)     + _el() + "=" * w)
    out.append(_mv(footer_top + 1) + _el() + _build_legend(state))
    out.append(_mv(footer_top + 2) + _el() +
               f" {DIM}{WHITE}Copyright \u00a9 2026 Cloud Box 9 Inc. All rights reserved.{RESET}")

    # ── Set scroll region and move cursor to its top ───────────────────────
    scroll_top    = HEADER_LINES + 1           # row 8 — first row below the === separator
    scroll_bottom = rows - FOOTER_LINES        # last row before footer dashes
    out.append(_set_sr(scroll_top, scroll_bottom))
    out.append(_mv(scroll_top))

    sys.stdout.write("".join(out))
    sys.stdout.flush()


# =============================================================================
# Startup Countdown — large ASCII digits before the backup begins
# =============================================================================

# 5-row block glyphs (each row 6 cols wide) for the countdown digits.
_COUNTDOWN_GLYPHS = {
    '3': [
        "██████",
        "     █",
        " █████",
        "     █",
        "██████",
    ],
    '2': [
        "██████",
        "     █",
        "██████",
        "█     ",
        "██████",
    ],
    '1': [
        "   ██ ",
        " ████ ",
        "   ██ ",
        "   ██ ",
        " █████",
    ],
}
_COUNTDOWN_GLYPH_H = 5


def _show_startup_countdown(seconds=3):
    """
    Display a large ASCII-art countdown (3..2..1) centered in the scroll
    region of the execution header/footer (already drawn by _setup_display
    in the 'running' state).  During the countdown the user may press ESC or
    Q to cancel.

    Returns True if the countdown completed (proceed with backup), or False
    if the user cancelled.

    Assumes _setup_display('', 'running') has already drawn the stationary
    header/footer, set the scroll region, and hidden the cursor.
    """
    w             = _term_cols
    rows          = _term_rows
    scroll_top    = HEADER_LINES + 1
    scroll_bottom = rows - FOOTER_LINES
    region_h      = scroll_bottom - scroll_top + 1

    # Vertically center the glyph block plus two caption lines.
    block_h   = _COUNTDOWN_GLYPH_H + 3
    start_row = scroll_top + max(0, (region_h - block_h) // 2)

    cap1 = "Starting backup..."
    cap2 = "Press [ESC] or [Q] to cancel"

    def _clear_region():
        return "".join(_mv(r) + _el() for r in range(scroll_top, scroll_bottom + 1))

    fd  = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    tty.setcbreak(fd)
    try:
        for n in range(seconds, 0, -1):
            glyph = _COUNTDOWN_GLYPHS.get(str(n), _COUNTDOWN_GLYPHS['1'])
            out = [_clear_region()]
            for i, line in enumerate(glyph):
                col = max(0, (w - len(line)) // 2) + 1
                out.append(_mv(start_row + i, col) + f"{BOLD}{BRIGHT_GREEN}{line}{RESET}")
            out.append(_mv(start_row + _COUNTDOWN_GLYPH_H + 1,
                           max(0, (w - len(cap1)) // 2) + 1)
                       + f"{BOLD}{WHITE}{cap1}{RESET}")
            out.append(_mv(start_row + _COUNTDOWN_GLYPH_H + 2,
                           max(0, (w - len(cap2)) // 2) + 1)
                       + f"{DIM}{BRIGHT_YELLOW}{cap2}{RESET}")
            sys.stdout.write("".join(out))
            sys.stdout.flush()

            # Hold this digit for ~1 second, polling for a cancel key.
            deadline = time.monotonic() + 1.0
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                ready, _, _ = select.select([fd], [], [], remaining)
                if not ready:
                    continue
                ch = sys.stdin.read(1)
                if ch == '\x1b':
                    # Distinguish a bare ESC (cancel) from an escape sequence
                    # such as an arrow key (ignored).
                    seq, _, _ = select.select([fd], [], [], 0.05)
                    if seq:
                        sys.stdin.read(1)               # '[' or 'O'
                        seq2, _, _ = select.select([fd], [], [], 0.05)
                        if seq2:
                            sys.stdin.read(1)           # final byte
                        continue                        # arrow/other seq — ignore
                    return False                        # bare ESC — cancel
                if ch in ('q', 'Q'):
                    return False
                # Any other key is ignored during the countdown.
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)

    # Wipe the countdown so backup output starts at the top of the scroll region.
    sys.stdout.write(_clear_region() + _mv(scroll_top))
    sys.stdout.flush()
    return True


def _update_action_row(current_action):
    """
    In-place update of the action bar (row 6) without disturbing
    the scroll region or cursor position in the scroll area.
    """
    global _current_action
    _current_action = current_action
    out = (
        _save_cur()
        + _mv(6) + _el() + _build_action_bar(current_action)
        + _rest_cur()
    )
    sys.stdout.write(out)
    sys.stdout.flush()


def _update_time_rows():
    """
    In-place update of the timing rows (4-5: Start+End Time, Run Time)
    without disturbing the scroll region or cursor position.
    Called every second by the background timer thread.
    """
    if _run_start_time:
        start_disp = _run_start_time.strftime('%I:%M:%S %p').lstrip('0')
        elapsed    = ((_run_end_time or datetime.now()) - _run_start_time).total_seconds()
        h = int(elapsed // 3600); m = int((elapsed % 3600) // 60); s = int(elapsed % 60)
        run_disp   = f"{h:02d}:{m:02d}:{s:02d}"
        end_disp   = _run_end_time.strftime('%I:%M:%S %p').lstrip('0') if _run_end_time else 'Running...'
    else:
        start_disp = '--:--:--'
        run_disp   = '00:00:00'
        end_disp   = '--'
    out = (
        _save_cur()
        + _mv(4) + _el() + f" Start Time: {WHITE}{start_disp}{RESET}"
                           f"   End Time  : {WHITE}{end_disp}{RESET}"
        + _mv(5) + _el() + f" Run Time  : {BRIGHT_YELLOW}{run_disp}{RESET}"
        + _rest_cur()
    )
    sys.stdout.write(out)
    sys.stdout.flush()


def _timer_loop():
    """Background loop: update Run Time row every second until stopped."""
    while _timer_stop and not _timer_stop.is_set():
        _update_time_rows()
        time.sleep(1.0)


def _start_timer():
    """Start the background timer thread."""
    global _timer_thread, _timer_stop
    _timer_stop   = threading.Event()
    _timer_thread = threading.Thread(target=_timer_loop, daemon=True)
    _timer_thread.start()


def _stop_timer():
    """Stop the background timer thread and do one final time-row update."""
    global _timer_thread, _timer_stop
    if _timer_stop:
        _timer_stop.set()
    if _timer_thread and _timer_thread.is_alive():
        _timer_thread.join(timeout=2.0)
    _timer_thread = None
    _timer_stop   = None
    _update_time_rows()   # freeze the display at the final elapsed time


def _update_footer(state):
    """
    In-place update of the footer legend row without disturbing
    the scroll region or cursor position in the scroll area.
    """
    global _current_state
    _current_state = state
    legend_row = _term_rows - FOOTER_LINES + 2   # footer_top + 1
    out = (
        _save_cur()
        + _mv(legend_row) + _el() + _build_legend(state)
        + _rest_cur()
    )
    sys.stdout.write(out)
    sys.stdout.flush()


def _mark_action(action, success):
    """
    Mark an action as done (✓) or failed (❌).
    The next _update_action_row() call will redraw the bar with the new state.
    """
    global _done_actions, _failed_actions
    if success:
        if action not in _done_actions:
            _done_actions.append(action)
    else:
        if action not in _failed_actions:
            _failed_actions.append(action)


def _cleanup_display():
    """
    Reset the scroll region, show the cursor, and move to the bottom
    of the screen so subsequent print() calls appear after the backup area.
    """
    out = (
        _rst_sr()
        + _show_cur()
        + _mv(_term_rows)
        + "\r\n"
    )
    sys.stdout.write(out)
    sys.stdout.flush()


# =============================================================================
# Startup Summary
# =============================================================================

def _draw_startup_content(config=None, enabledJobs=None, welcome_message=None, total_jobs=None):
    """
    Draw welcome message + Target Folders + Target Databases using absolute row
    positions so the content is always anchored at the top of the scroll region
    and never scrolls off screen.  Also draws the 'Ready to run' prompt.

    Pass all args on first call (from main).  On SIGWINCH redraws, call with no
    args — the function reuses the stored module-level values.

    Returns the row number of the 'Ready to run' line.
    """
    global _startup_config, _startup_jobs, _startup_welcome, _startup_total_jobs

    if config        is not None: _startup_config     = config
    if enabledJobs   is not None: _startup_jobs       = enabledJobs
    if welcome_message is not None: _startup_welcome  = welcome_message
    if total_jobs    is not None: _startup_total_jobs = total_jobs

    cfg         = _startup_config  or {}
    jobs        = _startup_jobs    or []
    welcome     = _startup_welcome
    n_jobs      = _startup_total_jobs

    scroll_top    = HEADER_LINES + 1
    scroll_bottom = _term_rows - FOOTER_LINES

    row = scroll_top
    out = []

    def add(text=''):
        nonlocal row
        if row > scroll_bottom:
            return
        out.append(_mv(row) + _el() + text)
        row += 1

    # ── Welcome message ───────────────────────────────────────────────────
    if welcome:
        add(f"  {color_text(welcome, fg=BRIGHT_YELLOW)}")
        add()

    folderProfiles = {p['profileId']: p for p in cfg.get('folderProfiles', [])}
    mysqlProfiles  = {p['profileId']: p for p in cfg.get('mysqlProfiles', [])}
    folderJobs     = [j for j in jobs if j.get('type', 'folder') == 'folder']
    mysqlJobs      = [j for j in jobs if j.get('type') == 'mysql']

    # ── Target Folders ────────────────────────────────────────────────────
    if folderJobs:
        add(f"  {color_text('Target Folders', fg=CYAN, style=BOLD)}")
        for job in folderJobs:
            profile = folderProfiles.get(job.get('profile', ''))
            if not profile:
                continue
            for src in profile.get('sourceFolders', []):
                path = src.get('path', '')
                star = '*' if src.get('recursive', 0) else ''
                exts = src.get('extensions', [])
                if exts:
                    ext_str = 'Limited to ' + ', '.join(f'"{e}"' for e in exts)
                    add(f"    {color_text(path + star, fg=WHITE)} {DIM}{WHITE}- {ext_str}{RESET}")
                else:
                    add(f"    {color_text(path + star, fg=WHITE)}")

    # ── Target Databases ──────────────────────────────────────────────────
    if mysqlJobs:
        if folderJobs:
            add()
        add(f"  {color_text('Target Databases', fg=CYAN, style=BOLD)}")
        seen_dbs = []
        for job in mysqlJobs:
            profile = mysqlProfiles.get(job.get('profile', ''))
            if not profile:
                continue
            for db in databaseListForDisplay(profile):
                if db not in seen_dbs:
                    seen_dbs.append(db)
                    add(f"    {color_text(db, fg=WHITE)}")

    # ── Ready to run prompt ───────────────────────────────────────────────
    add()
    ready_row = row
    add(f"  {color_text(f'Ready to run {n_jobs} job(s).  Press [B/Enter] to begin.', fg=WHITE)}")

    sys.stdout.write(''.join(out))
    sys.stdout.flush()
    return ready_row


# =============================================================================
# Selection Menu — interactive profile/option selection
# =============================================================================

def _build_selection_items(config):
    """Build the unified list of items for the selection menu."""
    items = []

    folder_profiles = config.get('folderProfiles', [])
    if folder_profiles:
        items.append({'type': 'header', 'label': 'Folder Profiles'})
        for p in folder_profiles:
            checked = bool(p.get('checkedByDefault', False))
            sources = []
            for src in p.get('sourceFolders', []):
                path = src.get('path', '')
                star = '*' if src.get('recursive', 0) else ''
                exts = src.get('extensions', [])
                if exts:
                    ext_str = ' - Limited to ' + ', '.join(f'"{e}"' for e in exts)
                    sources.append(path + star + ext_str)
                else:
                    sources.append(path + star)
            items.append({
                'type':         'profile',
                'kind':         'folder',
                'profileId':    p['profileId'],
                'label':        p['profileId'],
                'checked':      checked,
                'sources':      sources,
                'destinations': [d for d in [
                    p.get('destinationFolder', ''),
                    p.get('altDestinationFolder', ''),
                ] if d],
            })

    mysql_profiles = config.get('mysqlProfiles', [])
    if mysql_profiles:
        items.append({'type': 'header', 'label': 'MySQL Profiles'})
        for p in mysql_profiles:
            checked = bool(p.get('checkedByDefault', False))
            items.append({
                'type':         'profile',
                'kind':         'mysql',
                'profileId':    p['profileId'],
                'label':        p.get('name', p['profileId']),
                'checked':      checked,
                'sources':      databaseListForDisplay(p),
                'destinations': [d for d in [
                    p.get('destinationFolder', ''),
                    p.get('altDestinationFolder', ''),
                ] if d],
            })

    settings = config.get('settings', {})
    git_cfg  = config.get('gitPushAll', {})
    s3_cfg   = config.get('s3Sync', {})

    compress = bool(settings.get('compressFiles', False))
    cleanup  = bool(settings.get('deleteFolderAfterCompressed', False))
    git_push = bool(git_cfg.get('enabled', False))
    s3_sync  = bool(s3_cfg.get('enabled', False))
    s3_del   = bool(s3_cfg.get('deleteRemoved', False))

    items.append({'type': 'header', 'label': 'Options'})
    items.append({'type': 'option', 'key': 'compressFiles',               'label': 'Compress Backups',    'checked': compress,  'disabled': False,        'indent': 0})
    items.append({'type': 'option', 'key': 'deleteFolderAfterCompressed', 'label': 'Clean Up Folders',    'checked': cleanup,   'disabled': not compress,  'indent': 1})
    items.append({'type': 'option', 'key': 'gitPushAll',                  'label': 'Git Push',            'checked': git_push,  'disabled': False,         'indent': 0})
    items.append({'type': 'option', 'key': 's3Sync',                      'label': 'S3 Sync',             'checked': s3_sync,   'disabled': False,         'indent': 0})
    items.append({'type': 'option', 'key': 'deleteRemoved',               'label': 'Clean Up After Sync', 'checked': s3_del,    'disabled': not s3_sync,   'indent': 1})

    return items


def _apply_option_dependencies(items):
    """Update disabled states (and force-uncheck disabled children) based on parent options."""
    compress = False
    s3_sync  = False
    for item in items:
        if item['type'] != 'option':
            continue
        if item['key'] == 'compressFiles':
            compress = item['checked']
        elif item['key'] == 's3Sync':
            s3_sync = item['checked']
        elif item['key'] == 'deleteFolderAfterCompressed':
            item['disabled'] = not compress
            if item['disabled']:
                item['checked'] = False
        elif item['key'] == 'deleteRemoved':
            item['disabled'] = not s3_sync
            if item['disabled']:
                item['checked'] = False


def _navigable_indices(items):
    """Return list of indices that the cursor can land on (non-header items)."""
    return [i for i, it in enumerate(items) if it['type'] != 'header']


def _draw_selection_screen(items, cursor_idx, show_dest=False):
    """Render the full selection screen (clear + full repaint)."""
    width = get_width()
    lines = []

    view_label = "Destinations" if show_dest else "Sources"
    lines.append("=" * width)
    lines.append(f" {BOLD}{CYAN}{SCRIPT_NAME}{RESET} {MAGENTA}{VERSION}{RESET}"
                 f"  {DIM}[Profile Selection — {view_label}]{RESET}")
    lines.append("=" * width)
    lines.append("")

    for i, item in enumerate(items):
        is_cursor = (i == cursor_idx)
        arrow     = f"{BOLD}{BRIGHT_YELLOW}▶{RESET}" if is_cursor else " "

        if item['type'] == 'header':
            lines.append(f"  {BOLD}{WHITE}{item['label']}{RESET}")
            lines.append(f"  {DIM}{'─' * min(40, width - 4)}{RESET}")

        elif item['type'] in ('profile', 'option'):
            checked  = item.get('checked', False)
            disabled = item.get('disabled', False)
            indent   = "  " * item.get('indent', 0)

            if disabled:
                box_str   = f"{DIM}[~]{RESET}"
                label_str = f"{DIM}{item['label']}{RESET}"
            elif checked:
                box_str   = f"{GREEN}[✓]{RESET}"
                label_str = (f"{BOLD}{WHITE}{item['label']}{RESET}"
                             if is_cursor else f"{WHITE}{item['label']}{RESET}")
            else:
                box_str   = f"{DIM}[ ]{RESET}"
                label_str = (f"{WHITE}{item['label']}{RESET}"
                             if is_cursor else f"{DIM}{WHITE}{item['label']}{RESET}")

            lines.append(f" {arrow} {indent}{box_str} {label_str}")

            # Detail lines (sources/databases or destinations)
            if item['type'] == 'profile':
                detail_prefix = "       " + indent
                if show_dest:
                    for dest in item.get('destinations', []):
                        lines.append(f"{detail_prefix}{DIM}{WHITE}{dest}{RESET}")
                else:
                    sources = item.get('sources', [])
                    if sources:
                        if item.get('kind') == 'mysql':
                            db_line = ', '.join(sources)
                            lines.append(f"{detail_prefix}{DIM}{WHITE}Databases: {db_line}{RESET}")
                        else:
                            for src in sources:
                                lines.append(f"{detail_prefix}{DIM}{WHITE}{src}{RESET}")

    lines.append("")
    lines.append("=" * width)
    lines.append(
        f" {BRIGHT_YELLOW}[↑↓]{RESET} Navigate  "
        f"{BRIGHT_YELLOW}[Space]{RESET} Toggle  "
        f"{BRIGHT_YELLOW}[I]{RESET} {'Sources' if show_dest else 'Destinations'}  "
        f"{BRIGHT_YELLOW}[B/Enter]{RESET} Begin  "
        f"{BRIGHT_YELLOW}[Q/ESC]{RESET} Quit"
    )
    lines.append("=" * width)

    sys.stdout.write("\033[H\033[2J")
    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()


def _read_key_menu():
    """Read a single key (or escape sequence) from stdin. Called while in cbreak mode.

    Uses os.read() on the raw fd (not sys.stdin) so that select.select() and
    the reads share the same buffer — otherwise Python's stdio layer consumes
    all three bytes of an arrow sequence on the first read, leaving the OS
    buffer empty and causing select to report "not ready".
    """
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
                    if ch3 == 'A':
                        return 'UP'
                    if ch3 == 'B':
                        return 'DOWN'
                return 'ESC_SEQ'
            return 'ESC_SEQ'
        return 'ESC'
    return ch


def _run_selection_menu(config):
    """
    Full-screen interactive profile/option selection.

    Returns:
        dict with keys 'folderProfileIds', 'mysqlProfileIds', 'options'  — user pressed B/Enter
        None  — user pressed Q/ESC
    """
    items = _build_selection_items(config)
    nav   = _navigable_indices(items)
    if not nav:
        return None

    cursor_idx   = nav[0]
    show_dest    = False
    fd           = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    tty.setcbreak(fd)

    try:
        while True:
            _draw_selection_screen(items, cursor_idx, show_dest)
            key = _read_key_menu()

            if key == 'UP':
                pos = nav.index(cursor_idx) if cursor_idx in nav else 0
                if pos > 0:
                    cursor_idx = nav[pos - 1]

            elif key == 'DOWN':
                pos = nav.index(cursor_idx) if cursor_idx in nav else 0
                if pos < len(nav) - 1:
                    cursor_idx = nav[pos + 1]

            elif key == ' ':
                item = items[cursor_idx]
                if not item.get('disabled', False):
                    item['checked'] = not item['checked']
                    _apply_option_dependencies(items)

            elif key in ('i', 'I'):
                show_dest = not show_dest

            elif key in ('\r', '\n', 'b', 'B'):
                break   # begin backup

            elif key in ('q', 'Q', 'ESC'):
                return None

    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)

    selected_folder_ids = [
        it['profileId'] for it in items
        if it['type'] == 'profile' and it.get('kind') == 'folder' and it.get('checked')
    ]
    selected_mysql_ids = [
        it['profileId'] for it in items
        if it['type'] == 'profile' and it.get('kind') == 'mysql' and it.get('checked')
    ]
    options = {
        it['key']: (it['checked'] and not it.get('disabled', False))
        for it in items if it['type'] == 'option'
    }

    return {
        'folderProfileIds': selected_folder_ids,
        'mysqlProfileIds':  selected_mysql_ids,
        'options':          options,
    }


# =============================================================================
# Interrupt Cleanup Prompt
# =============================================================================

def _show_interrupt_prompt(cleanup_paths, logFile):
    """
    After an ESC interrupt, show a full-screen prompt offering:
      [Enter]  Clean Up Partial Backups  (default)
      [E]      Exit Without Cleanup

    Returns True if cleanup was performed, False if user skipped it.
    """
    width = get_width()

    def _draw(status_line=''):
        sys.stdout.write("\033[H\033[2J")
        lines = []
        lines.append("=" * width)
        lines.append(f" {BOLD}{CYAN}{SCRIPT_NAME}{RESET} {MAGENTA}{VERSION}{RESET}"
                     f"  {BOLD}{BRIGHT_YELLOW}[Interrupted]{RESET}")
        lines.append("=" * width)
        lines.append("")
        lines.append(f"  {BRIGHT_YELLOW}Backup was interrupted.{RESET}"
                     "  The following output was created this run:")
        lines.append("")
        for p in cleanup_paths:
            lines.append(f"    {DIM}{WHITE}{p}{RESET}")
        lines.append("")
        if status_line:
            lines.append(f"  {status_line}")
            lines.append("")
        lines.append("=" * width)
        lines.append(
            f"  {BOLD}{BRIGHT_YELLOW}[Enter]{RESET} Clean Up Partial Backups  "
            f"{DIM}[E]{RESET} Exit Without Cleanup"
        )
        lines.append("=" * width)
        sys.stdout.write("\n".join(lines) + "\n")
        sys.stdout.flush()

    if not cleanup_paths:
        return False

    fd           = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    tty.setcbreak(fd)

    try:
        while True:
            _draw()
            key = _read_key_menu()

            if key in ('\r', '\n'):
                # Perform cleanup
                _draw(color_text("Cleaning up...", fg=YELLOW))
                deleted = []
                errors  = []
                for p in cleanup_paths:
                    try:
                        if os.path.isdir(p):
                            shutil.rmtree(p)
                        elif os.path.isfile(p):
                            os.remove(p)
                        else:
                            continue   # already gone
                        deleted.append(p)
                        writeLog(logFile, f"CLEANUP: Deleted {p}")
                    except Exception as e:
                        errors.append(p)
                        writeLog(logFile, f"CLEANUP ERROR: {p} — {e}")

                summary = (f"{color_text(f'{len(deleted)} item(s) deleted.', fg=GREEN)}"
                           + (f"  {color_text(f'{len(errors)} error(s).', fg=RED)}" if errors else ""))
                _draw(summary)
                time.sleep(1.5)
                return True

            elif key in ('e', 'E'):
                writeLog(logFile, "CLEANUP: Skipped by user")
                return False

    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)


# =============================================================================
# Log Viewer
# =============================================================================

def _show_log_menu(config, kb):
    """Open the single backup log file."""
    global _current_action, _current_state

    kb.stop()
    _cleanup_display()
    clear_screen()

    logFile = expandPath(config.get("logFile", "~/Documents/log/backup42.log"))

    if os.path.exists(logFile):
        subprocess.run(['open', logFile])
    else:
        w = get_width()
        print("=" * w)
        print(f"  {BOLD}{CYAN}View Log{RESET}")
        print("=" * w)
        print(color_text(f"\n  Log file not found: {logFile}", fg=YELLOW))
        time.sleep(1.5)

    # Restore stationary display and restart keyboard listener
    _setup_display(_current_action, _current_state)
    kb.start()


# =============================================================================
# Remaining UI Helpers
# =============================================================================

def _alert_sound():
    """Sound the terminal alert bell."""
    print('\a', end='', flush=True)


def _print_summary(total_jobs, success_count, failed_jobs,
                   compress_files, compress_success,
                   s3_enabled, s3_sync_success,
                   duration, start_time, end_time):
    """Print the backup summary block."""
    width = get_width()
    print()
    print(color_text(" BACKUP SUMMARY", fg=CYAN, style=BOLD))
    print("-" * width)
    print(f"  Total jobs:    {total_jobs}")
    print(f"  Successful:    {color_text(str(success_count), fg=GREEN)}")
    print(f"  Failed:        {color_text(str(len(failed_jobs)), fg=RED if failed_jobs else GREEN)}")

    if compress_files:
        if compress_success is True:
            print(f"  Compression:   {color_text('Success', fg=GREEN)}")
        elif compress_success is False:
            print(f"  Compression:   {color_text('Failed', fg=RED)}")
        else:
            print(f"  Compression:   {color_text('Skipped', fg=YELLOW)}")
    else:
        print(f"  Compression:   {color_text('Disabled', fg=DIM)}")

    if s3_enabled:
        if s3_sync_success is True:
            print(f"  S3 Sync:       {color_text('Success', fg=GREEN)}")
        elif s3_sync_success is False:
            print(f"  S3 Sync:       {color_text('Failed', fg=RED)}")
        else:
            print(f"  S3 Sync:       {color_text('Skipped', fg=YELLOW)}")
    else:
        print(f"  S3 Sync:       {color_text('Disabled', fg=DIM)}")

    print(f"  Duration:      {duration}")
    print(f"  Start time:    {start_time.strftime('%b %d, %Y %I:%M %p').lower()}")
    print(f"  End time:      {end_time.strftime('%b %d, %Y %I:%M %p').lower()}")

    if failed_jobs:
        print()
        print(color_text("  Failed jobs:", fg=RED))
        for job in failed_jobs:
            print(f"    \u2022 {job}")

    print("-" * width)



def _print_detailed_report(jobDetails, s3Enabled, s3SyncSuccess,
                            bucketSizeBefore, bucketSizeAfter,
                            duration, startTime, endTime, logFile):
    """Print and log a detailed per-job backup report."""
    width = get_width()
    lines_plain = []  # plain-text lines for log

    def emit(display_line, plain_line=None):
        print(display_line)
        lines_plain.append(plain_line if plain_line is not None else display_line)

    emit("")
    emit(color_text(" BACKUP REPORT", fg=CYAN, style=BOLD), " BACKUP REPORT")
    emit("-" * width, "-" * width)

    for job in jobDetails:
        name     = job.get('name', 'Unknown')
        jtype    = job.get('type', 'folder')
        detail   = job.get('detail', {})
        success  = detail.get('success', job.get('success', False))

        icon     = "\U0001f4c2" if jtype == "folder" else "\U0001f4ca"  # 📂 📊
        emit("")
        emit(f" {icon} {color_text(name, fg=WHITE, style=BOLD)}", f" {icon} {name}")

        if jtype == "folder":
            for src in detail.get('sourceFolderResults', []):
                mark  = "\u2705" if src['found'] else "\u274c"  # ✅ ❌
                path  = src['path']
                emit(f"    {mark}  {path}")

            zipEnabled = detail.get('zipEnabled', False)
            zipSuccess = detail.get('zipSuccess', None)
            if zipEnabled:
                if zipSuccess is True:
                    emit(f"    \u2705  Zipped")
                elif zipSuccess is False:
                    emit(f"    \u274c  Zipped")
                else:
                    emit(f"    \u2705  Zipped")
            else:
                emit(f"    \u29f9  Zip Disabled", f"    o  Zip Disabled")

            if detail.get('deleteAfterZip', False):
                emit(f"    \u2705  Delete After Zip", f"    +  Delete After Zip (folder deleted)")
            else:
                emit(f"    \u29f9  Delete After Zip Disabled", f"    o  Delete After Zip Disabled")

        else:  # mysql
            for db in detail.get('dbResults', []):
                mark = "\u2705" if db['success'] else "\u274c"
                emit(f"    {mark}  {db['db']}")

            zipEnabled = detail.get('zipEnabled', False)
            if zipEnabled:
                allDbOk = all(d['success'] for d in detail.get('dbResults', []))
                mark = "\u2705" if allDbOk else "\u274c"
                emit(f"    {mark}  Zipped")
            else:
                emit(f"    \u29f9  Zip Disabled", f"    o  Zip Disabled")

    emit("")
    emit("-" * width, "-" * width)

    # S3 Sync
    if s3Enabled:
        if s3SyncSuccess is True:
            s3_disp = color_text("\u2705  Synced", fg=GREEN)
            s3_plain = "✅  Synced"
        elif s3SyncSuccess is False:
            s3_disp = color_text("\u274c  Failed", fg=RED)
            s3_plain = "❌  Failed"
        else:
            s3_disp = color_text("\u29f9  Skipped", fg=YELLOW)
            s3_plain = "⍉  Skipped"
    else:
        s3_disp  = color_text("\u29f9  Disabled", fg=DIM)
        s3_plain = "⍉  Disabled"
    emit(f"  S3 Sync:       {s3_disp}", f"  S3 Sync:       {s3_plain}")

    # Bucket sizes
    if s3Enabled and (bucketSizeBefore is not None or bucketSizeAfter is not None):
        before_str = _formatBytes(bucketSizeBefore)
        after_str  = _formatBytes(bucketSizeAfter)
        emit(f"  Bucket Before: {color_text(before_str, fg=CYAN)}", f"  Bucket Before: {before_str}")
        emit(f"  Bucket After:  {color_text(after_str, fg=CYAN)}", f"  Bucket After:  {after_str}")
        if bucketSizeBefore is not None and bucketSizeAfter is not None:
            diff = bucketSizeAfter - bucketSizeBefore
            sign = "+" if diff >= 0 else ""
            diff_str = f"{sign}{_formatBytes(abs(diff))}"
            diff_color = GREEN if diff >= 0 else YELLOW
            emit(f"  Backup Size:   {color_text(diff_str, fg=diff_color)}", f"  Backup Size:   {diff_str}")

    emit("")
    run_str   = str(duration).split('.')[0]
    start_str = startTime.strftime('%b %-d, %Y %-I:%M %p').lower()
    end_str   = endTime.strftime('%b %-d, %Y %-I:%M %p').lower()
    emit(f"  Start Time:    {start_str}")
    emit(f"  End Time:      {end_str}")
    emit(f"  Run Time:      {run_str}")
    emit("-" * width, "-" * width)

    # Write plain text to log
    for line in lines_plain:
        writeLog(logFile, line)


def _show_exit_text(bye_message=""):
    """Print the closing exit screen (clears screen first)."""
    clear_screen()
    width = get_width()
    print("=" * width)
    print(f" {BOLD}{CYAN}{SCRIPT_NAME}{RESET} {MAGENTA}{VERSION}{RESET}")
    print("=" * width)
    print()
    print(f"  {SCRIPT_NAME} exiting...")
    if bye_message:
        print()
        print(color_text(f"  {bye_message}", fg=BRIGHT_YELLOW))
    print()
    print("  Copyright \u00a9 2026 Cloud Box 9 Inc. All rights reserved.")
    print("=" * width)
    print()


# =============================================================================
# Utility Functions
# =============================================================================

def loadConfig():
    """Load configuration from JSON file."""
    if not os.path.exists(CONFIG_FILE):
        print(color_text(f"Error: Config file not found: {CONFIG_FILE}", fg=RED))
        sys.exit(1)

    try:
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(color_text(f"Error: Invalid JSON in config file: {e}", fg=RED))
        sys.exit(1)
    except Exception as e:
        print(color_text(f"Error: Could not load config file: {e}", fg=RED))
        sys.exit(1)


def expandPath(path):
    """Expand ~ and environment variables in path."""
    return os.path.expanduser(os.path.expandvars(path))


def writeLog(logFile, message):
    """Write a message to the log file with timestamp."""
    try:
        logPath = expandPath(logFile)
        logDir  = os.path.dirname(logPath)
        if logDir and not os.path.exists(logDir):
            os.makedirs(logDir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(logPath, "a") as f:
            f.write(f"[{timestamp}] {message.rstrip()}\n")
    except Exception as e:
        print(color_text(f"Warning: Could not write to log: {e}", fg=YELLOW))


def _notify_docinfo(config, event_type, text, full_text='', summary_data=None):
    """POST a start/end/error event to the DocInfo serverJobLogAdd XHR endpoint."""
    url        = config.get('docInfoXhrUrl', '')
    job_id     = config.get('serverJobId', '')
    secret     = config.get('docInfoSharedSecret', '')
    if not url or not job_id or not secret:
        return
    try:
        payload = {
            'serverJobId':      str(job_id),
            'serverJobText':    text,
            'serverJobTextFull': full_text or text,
            'sharedSecret':     secret,
            'eventType':        event_type,
        }
        if summary_data is not None:
            payload['summaryData'] = json.dumps(summary_data)
        data = urllib.parse.urlencode(payload).encode('utf-8')
        req  = urllib.request.Request(url, data=data, method='POST')
        with urllib.request.urlopen(req, timeout=10):
            pass
    except Exception:
        pass  # Never let a notification failure interrupt the backup


def writeLogSeparator(logFile):
    """Write a blank line + dash separator + blank line between jobs."""
    try:
        logPath = expandPath(logFile)
        with open(logPath, "a") as f:
            f.write("\n" + "-" * 80 + "\n\n")
    except Exception:
        pass


def timestampedFolderName(profileId, suffix=""):
    """Generate timestamped folder name."""
    ts = get_timestamp().replace("-", "_").replace("_", "-", 2)
    if suffix:
        return f"{ts}_{profileId}_{suffix}"
    return f"{ts}_{profileId}"


def sanitizeSourcePath(sourcePath):
    """Convert source path to a safe folder name by replacing special chars."""
    expanded  = os.path.expanduser(sourcePath)
    sanitized = expanded.lstrip('/').replace('/', '_')
    return sanitized


# =============================================================================
# File/Folder Backup Functions
# =============================================================================

def fileMatchesExtensions(filename, extensions):
    """Check if filename matches any of the specified extensions."""
    if not extensions:
        return True
    return any(filename.lower().endswith(ext.lower()) for ext in extensions)


def _print_line(text):
    """Print text truncated to terminal width - 1 to prevent line-wrapping into the footer."""
    w = get_width()
    # Strip ANSI codes to measure visible length, then truncate the raw string
    import re as _re
    ansi_escape = _re.compile(r'\033\[[0-9;]*m')
    visible = ansi_escape.sub('', text)
    if len(visible) > w - 1:
        # Truncate plain text; rebuild with ellipsis (no color codes to preserve here)
        print(text[:w - 4] + '...')
    else:
        print(text)


def copyFolder(sourceFolder, destFolder, ignoreFiles, logFile,
               subfolderName=None, recursive=False, extensions=None):
    """Copy folder contents with ignore list."""
    if subfolderName:
        destFolder = os.path.join(destFolder, subfolderName)

    ensure_folder(destFolder)

    if recursive:
        for root, dirs, files in os.walk(sourceFolder):
            dirs[:] = [d for d in dirs if d not in ignoreFiles]
            relPath = os.path.relpath(root, sourceFolder)
            destDir = os.path.join(destFolder, relPath) if relPath != '.' else destFolder
            os.makedirs(destDir, exist_ok=True)  # silent — avoid long-path prints wrapping into footer

            for fileName in files:
                if fileName in ignoreFiles:
                    continue
                if not fileMatchesExtensions(fileName, extensions):
                    continue
                srcFile = os.path.join(root, fileName)
                dstFile = os.path.join(destDir, fileName)
                try:
                    shutil.copy(srcFile, dstFile)
                except Exception as e:
                    writeLog(logFile, f"[SKIPPED] {srcFile} \u2192 {dstFile} ({e})")
    else:
        try:
            items = os.listdir(sourceFolder)
        except Exception as e:
            writeLog(logFile, f"[ERROR] Cannot read source folder {sourceFolder}: {e}")
            return

        for itemName in items:
            if itemName in ignoreFiles:
                continue
            srcPath = os.path.join(sourceFolder, itemName)
            dstPath = os.path.join(destFolder, itemName)
            if os.path.isfile(srcPath):
                if not fileMatchesExtensions(itemName, extensions):
                    continue
                try:
                    shutil.copy(srcPath, dstPath)
                except Exception as e:
                    writeLog(logFile, f"[SKIPPED] {srcPath} \u2192 {dstPath} ({e})")


def zipFolder(folderPath, zipName, logFile=None):
    """Create a ZIP archive of a folder."""
    try:
        shutil.make_archive(zipName, 'zip', folderPath)
        return f"{zipName}.zip"
    except Exception as e:
        errorMsg = f"[ERROR] Failed to create ZIP {zipName}.zip: {e}"
        print(color_text(f"       {errorMsg}", fg=RED))
        if logFile:
            writeLog(logFile, errorMsg)
        return None


def deleteFolder(folderPath, logFile=None):
    """Delete a folder and its contents.

    Retries + a `rm -rf` fallback (2026-08-31) - shutil.rmtree() was seen
    failing with ENOENT on /Volumes/CB9-01 (a network volume) immediately
    after a successful zip of that same folder, walking into a subfolder
    that "wasn't there" (transient directory-listing lag on the network
    mount right after a large recursive copy - the zip that had just read
    the same tree seconds earlier succeeded, so the folder was real). Same
    class of this-Mac flakiness as the write-throttle case in memory, where
    shell tools succeeded moments after a Python file op failed - so `rm -rf`
    is the last resort here rather than giving up after rmtree alone.
    """
    lastError = None
    for attempt in range(3):
        try:
            shutil.rmtree(folderPath)
            return True
        except Exception as e:
            lastError = e
            if attempt < 2:
                time.sleep(2)

    try:
        result = subprocess.run(['rm', '-rf', folderPath], capture_output=True, text=True)
        if result.returncode == 0 and not os.path.exists(folderPath):
            return True
        lastError = result.stderr.strip() or lastError
    except Exception as e:
        lastError = e

    errorMsg = f"[ERROR] Unable to delete folder {folderPath}: {lastError}"
    print(color_text(f"       {errorMsg}", fg=YELLOW))
    if logFile:
        writeLog(logFile, errorMsg)
    return False


def runFolderBackup(profile, ignoreFiles, logFile):
    """Run file/folder backup for a profile."""
    profileId      = profile["profileId"]
    sourceFolders  = profile["sourceFolders"]
    destFolder     = expandPath(profile["destinationFolder"])
    altFolder      = expandPath(profile["altDestinationFolder"])
    zipEnabled     = profile.get("zip", 0)
    deleteAfterZip = profile.get("deleteAfterZip", 0)
    profileRecursive = profile.get("recursive", 0)

    log_header(f"Backup {profileId}", VERSION, logFile)

    activeDest = destFolder if folder_exists(destFolder) else altFolder
    writeLog(logFile, f"Starting backup for {profileId} \u2192 {activeDest}")
    print(color_text("     Backup Started", fg=YELLOW, style=BOLD))
    print(f"     {profileId} \u2192 {activeDest}")

    backupName = timestampedFolderName(profileId)
    outputPath = os.path.join(activeDest, backupName)
    ensure_folder(outputPath)

    useSubfolders = len(sourceFolders) > 1
    sourceFolderResults = []

    for sourceItem in sourceFolders:
        if isinstance(sourceItem, str):
            sourcePath       = sourceItem
            sourceRecursive  = profileRecursive
            sourceExtensions = None
        else:
            sourcePath       = sourceItem.get("path", sourceItem.get("sourcePath", ""))
            sourceRecursive  = sourceItem.get("recursive", profileRecursive)
            sourceExtensions = sourceItem.get("extensions", None)

        expandedSource = expandPath(sourcePath)

        if not folder_exists(expandedSource):
            writeLog(logFile, f"Source folder not found: {sourcePath}")
            sourceFolderResults.append({'path': sourcePath, 'found': False})
            continue

        mode    = "recursive" if sourceRecursive else "non-recursive"
        extInfo = f" [{', '.join(sourceExtensions)}]" if sourceExtensions else ""

        if useSubfolders:
            subfolderName = sanitizeSourcePath(sourcePath)
            writeLog(logFile, f"Backing up {sourcePath} ({mode}{extInfo}) \u2192 {subfolderName}/")
            _print_line(f"       Copying {sourcePath} ({mode}{extInfo})")
            copyFolder(expandedSource, outputPath, ignoreFiles, logFile,
                       subfolderName, sourceRecursive, sourceExtensions)
        else:
            writeLog(logFile, f"Backing up {sourcePath} ({mode}{extInfo})")
            _print_line(f"       Copying {sourcePath} ({mode}{extInfo})")
            copyFolder(expandedSource, outputPath, ignoreFiles, logFile,
                       None, sourceRecursive, sourceExtensions)
        sourceFolderResults.append({'path': sourcePath, 'found': True})

    zipSuccess = None
    if zipEnabled:
        zipPath = os.path.join(activeDest, backupName)
        zipFile = zipFolder(outputPath, zipPath, logFile)
        if zipFile:
            zipSuccess = True
            writeLog(logFile, f"Zipped backup to {zipFile}")
            print(color_text(f"       Created ZIP: {os.path.basename(zipFile)}", fg=GREEN))
            if deleteAfterZip:
                if deleteFolder(outputPath, logFile):
                    writeLog(logFile, f"Deleted backup folder after zip: {outputPath}")
                    print(color_text("       Deleted backup folder after zip", fg=GREEN))
        else:
            zipSuccess = False

    allFound = all(r['found'] for r in sourceFolderResults) if sourceFolderResults else True

    # Collect paths created this run so an interrupted backup can clean up
    cleanupPaths = []
    if zipFile:
        cleanupPaths.append(str(zipFile))
    if os.path.exists(str(outputPath)):
        cleanupPaths.append(str(outputPath))

    writeLog(logFile, f"Backup completed for {profileId}\n")
    log_footer(f"Backup {profileId}", VERSION, logFile)
    writeLogSeparator(logFile)
    return {
        'success':             allFound,
        'sourceFolderResults': sourceFolderResults,
        'zipEnabled':          bool(zipEnabled),
        'zipSuccess':          zipSuccess,
        'deleteAfterZip':      bool(deleteAfterZip),
        'cleanupPaths':        cleanupPaths,
    }


# =============================================================================
# MySQL Backup Functions
# =============================================================================

def nowStamp(fmt="%Y-%m-%d_%H%M"):
    """Generate timestamp string."""
    return datetime.now().strftime(fmt)


def chooseDestination(primary, alternate, logFile):
    """Use primary if we can create/access it; otherwise use alternate."""
    primaryPath = Path(expandPath(primary))
    altPath     = Path(expandPath(alternate))
    try:
        primaryPath.mkdir(parents=True, exist_ok=True)
        writeLog(logFile, f"Destination selected: {primaryPath}")
        return primaryPath
    except Exception as e:
        writeLog(logFile, f"Primary destination unavailable ({e}); using alt: {altPath}")
        altPath.mkdir(parents=True, exist_ok=True)
        return altPath


def makeOutputFolder(baseDest, profileId):
    """Create timestamped output folder."""
    folderName = f"{nowStamp()}_{profileId}_DB"
    out = baseDest / folderName
    out.mkdir(parents=True, exist_ok=True)
    return out


def zipSqlFile(sqlPath, zipEach, zipDest, logFile):
    """Zip a SQL dump file. Returns the zip Path on success, None otherwise."""
    if not zipEach:
        return None
    zipFilename = sqlPath.stem + ".sql.zip"
    zipTarget   = zipDest / zipFilename
    try:
        with zipfile.ZipFile(str(zipTarget), 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(str(sqlPath), arcname=sqlPath.name)
        sqlPath.unlink(missing_ok=True)
        writeLog(logFile, f"Zipped and removed {sqlPath.name} \u2192 {zipTarget}")
        return zipTarget
    except Exception as e:
        writeLog(logFile, f"ZIP failed for {sqlPath.name}: {e}")
        return None


def mysqlPing(host, port, user, password):
    """Simple connection test via mysqladmin ping."""
    env = os.environ.copy()
    if password:
        env["MYSQL_PWD"] = password
    try:
        subprocess.run(
            ["mysqladmin", "-h", host, "-P", str(port), "-u", user, "ping"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=10
        )
        return True
    except Exception:
        return False


def loadSecureConnection(connectionName, logFile=None):
    """Look up a connection entry by connectionName in ~/.secureSettings.json.
    Returns the connectionData dict, or None if the file/entry is missing."""
    secureSettingsPath = os.path.expanduser("~/.secureSettings.json")

    try:
        with open(secureSettingsPath, "r") as f:
            secureSettings = json.load(f)
    except Exception as e:
        msg = f"ERROR reading {secureSettingsPath}: {e}"
        if logFile:
            writeLog(logFile, msg)
        else:
            print(color_text(f"     {msg}", fg=RED))
        return None

    for conn in secureSettings.get("connectionData", []):
        if conn.get("connectionName") == connectionName:
            return conn

    msg = f"ERROR: connectionName '{connectionName}' not found in {secureSettingsPath}"
    if logFile:
        writeLog(logFile, msg)
    else:
        print(color_text(f"     {msg}", fg=RED))
    return None


def resolveConnectionCredentials(profile, logFile=None):
    """Return (host, port, user, password) for a mysqlProfile.

    If the profile has a connectionName, credentials are looked up in
    ~/.secureSettings.json (connectionData[].connectionName). Otherwise
    falls back to databaseHost/port/user/password stored directly on the
    profile (legacy, kept for profiles not yet migrated).
    """
    connectionName = profile.get("connectionName")
    if connectionName:
        conn = loadSecureConnection(connectionName, logFile)
        if conn:
            return (
                conn.get("host", "localhost"),
                int(conn.get("port", 3306)),
                conn.get("username", ""),
                conn.get("password", ""),
            )

    return (
        profile.get("databaseHost", "localhost"),
        int(profile.get("port", 3306)),
        profile.get("user", ""),
        profile.get("password", ""),
    )


def resolveDatabaseList(profile, logFile=None):
    """Return the list of databases to back up for this profile.

    databaseList[] wins if non-empty (explicit mode). Otherwise, if
    excludeDatabases[] is set, queries SHOW DATABASES on the server and
    returns everything except those names.
    """
    explicit = profile.get("databaseList", [])
    if explicit:
        return explicit

    excludeList = profile.get("excludeDatabases", [])
    if not excludeList:
        return []

    host, port, user, password = resolveConnectionCredentials(profile, logFile)

    env = os.environ.copy()
    if password:
        env["MYSQL_PWD"] = password

    try:
        result = subprocess.run(
            ["mysql", "-h", host, "-P", str(port), "-u", user, "-N", "-e", "SHOW DATABASES"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            timeout=15
        )
        allDbs = [line.strip() for line in result.stdout.decode(errors='ignore').splitlines() if line.strip()]
        return [db for db in allDbs if db not in excludeList]
    except Exception as e:
        if logFile:
            writeLog(logFile, f"ERROR fetching database list for exclude mode ({profile.get('profileId', 'UNKNOWN')}): {e}")
        return []


def databaseListForDisplay(profile):
    """List of database names/summary strings for preview & menu screens.

    Never hits the network — explicit databaseList[] is shown as-is; in
    exclude mode, shows a one-line summary instead of querying the server.
    """
    explicit = profile.get("databaseList", [])
    if explicit:
        return explicit

    excludeList = profile.get("excludeDatabases", [])
    if excludeList:
        return [f"(all databases except: {', '.join(excludeList)})"]

    return []


def runMySQLBackup(profile, logFile):
    """Execute mysqldump for each DB in profile['databaseList'] (or the
    resolved excludeDatabases[] set)."""
    pid        = profile.get("profileId", "UNKNOWN")
    name       = profile.get("name", "")
    host, port, user, password = resolveConnectionCredentials(profile, logFile)
    dbList     = resolveDatabaseList(profile, logFile)
    extraArgs  = profile.get("extraArgs", ["--single-transaction", "--routines", "--triggers"])
    destPrimary = profile.get("destinationFolder", "~/Documents/log")
    destAlt     = profile.get("altDestinationFolder", "~/Documents/log")
    doZip       = int(profile.get("zip", 1)) == 1

    log_header(f"MySQL Backup {pid}", VERSION, logFile)

    writeLog(logFile, f"=== Begin MySQL backup: {pid} | {name} ===")
    print(color_text("     MySQL Backup Started", fg=YELLOW, style=BOLD))
    print(f"     {name} ({host})")

    baseDest  = chooseDestination(destPrimary, destAlt, logFile)
    outFolder = makeOutputFolder(baseDest, pid)

    env = os.environ.copy()
    if password:
        env["MYSQL_PWD"] = password

    successCount  = 0
    failedCount   = 0
    dbResults     = []
    createdZips   = []   # zip files created this run (for cleanup on interrupt)

    for db in dbList:
        sqlName = f"{nowStamp()}_{pid}_{db}.sql"
        sqlPath = outFolder / sqlName
        cmd = [
            "mysqldump",
            "-h", host,
            "-P", str(port),
            "-u", user,
            "--databases", db,
            "--default-character-set=utf8mb4",
            "--skip-lock-tables",
        ] + extraArgs

        writeLog(logFile, f"Dumping DB: {db} \u2192 {sqlName}")
        print(f"       \u2192 {db}")

        try:
            with sqlPath.open("wb") as outF:
                result = subprocess.run(cmd, env=env, stdout=outF, stderr=subprocess.PIPE, check=True)

            fileSize = sqlPath.stat().st_size
            if fileSize == 0:
                writeLog(logFile, f"ALERT: 0-byte file detected for {db} - dump may have failed!")
                print(color_text(f"         \u26a0 ALERT: {db} dump is 0 bytes - backup failed!", fg=RED))
                sqlPath.unlink(missing_ok=True)
                dbResults.append({'db': db, 'success': False})
                failedCount += 1
                continue

            if result.stderr:
                stderrMsg = result.stderr.decode(errors='ignore').strip()
                if stderrMsg:
                    writeLog(logFile, f"Warning for {db}: {stderrMsg[:500]}")

            writeLog(logFile, f"Success: {db} \u2192 {sqlPath.name} ({fileSize:,} bytes)")
            zipResult = zipSqlFile(sqlPath, doZip, baseDest, logFile)
            if zipResult:
                createdZips.append(str(zipResult))
            dbResults.append({'db': db, 'success': True})
            successCount += 1

        except subprocess.CalledProcessError as e:
            writeLog(logFile, f"ERROR dumping {db}: {e.stderr.decode(errors='ignore')[:500]}")
            print(color_text(f"         \u2717 ERROR: {db} dump failed!", fg=RED))
            if sqlPath.exists():
                sqlPath.unlink(missing_ok=True)
                writeLog(logFile, f"Removed failed dump file: {sqlPath.name}")
            dbResults.append({'db': db, 'success': False})
            failedCount += 1

    if doZip and outFolder.exists() and not any(outFolder.iterdir()):
        outFolder.rmdir()
        writeLog(logFile, f"Removed empty folder: {outFolder}")

    totalDbs = len(dbList)
    if failedCount > 0:
        print(color_text(f"       \u26a0 {successCount}/{totalDbs} succeeded, {failedCount} FAILED", fg=RED))
        writeLog(logFile, f"ALERT: Backup completed with failures - {successCount}/{totalDbs} succeeded")
    else:
        print(color_text(f"       \u2713 {successCount}/{totalDbs} databases backed up", fg=GREEN))

    writeLog(logFile, f"Completed backup for {pid}. Output: {outFolder}")
    writeLog(logFile, f"=== End MySQL backup: {pid} ===")
    log_footer(f"MySQL Backup {pid}", VERSION, logFile)
    writeLogSeparator(logFile)
    # Collect paths created this run so an interrupted backup can clean up
    cleanupPaths = createdZips[:]
    if outFolder.exists():
        cleanupPaths.append(str(outFolder))

    return {
        'success':      failedCount == 0,
        'dbResults':    dbResults,
        'zipEnabled':   doZip,
        'cleanupPaths': cleanupPaths,
    }


# =============================================================================
# AWS S3 Sync Functions
# =============================================================================

def loadAwsCredentials(credentialsFile):
    """Load AWS credentials from the hidden credentials file."""
    credPath = expandPath(credentialsFile)
    if not os.path.exists(credPath):
        return None
    try:
        with open(credPath, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(color_text(f"Warning: Could not load AWS credentials: {e}", fg=YELLOW))
        return None


def syncToS3(s3Config, logFile):
    """Sync backup folders to AWS S3 bucket."""
    credentialsFile = s3Config.get("credentialsFile", "~/.backup42_aws")
    rawSyncPaths    = s3Config.get("syncPaths", [])
    defaultDelete   = s3Config.get("deleteRemoved", False)

    # Each entry is either a plain path string (uses the default deleteRemoved)
    # or a {"path", "deleteRemoved"} dict (per-path override, e.g. built from
    # a profile's own s3Sync object by _collectProfileS3Targets()).
    syncTargets = []
    for entry in rawSyncPaths:
        if isinstance(entry, dict):
            syncTargets.append((entry.get("path", ""), bool(entry.get("deleteRemoved", defaultDelete))))
        else:
            syncTargets.append((entry, defaultDelete))

    if not syncTargets:
        print(color_text("     No sync paths configured", fg=YELLOW))
        return False

    creds = loadAwsCredentials(credentialsFile)
    if not creds:
        print(color_text("     AWS credentials not found or invalid", fg=RED))
        writeLog(logFile, "S3 SYNC FAILED: AWS credentials not found")
        return False

    bucket    = creds.get("bucket", "")
    folder    = creds.get("folder", "")
    region    = creds.get("region", "us-east-1")
    accessKey = creds.get("aws_access_key_id", "")
    secretKey = creds.get("aws_secret_access_key", "")

    if not bucket or not accessKey or not secretKey:
        print(color_text("     AWS credentials incomplete", fg=RED))
        writeLog(logFile, "S3 SYNC FAILED: AWS credentials incomplete")
        return False

    env = os.environ.copy()
    env["AWS_ACCESS_KEY_ID"]     = accessKey
    env["AWS_SECRET_ACCESS_KEY"] = secretKey
    env["AWS_DEFAULT_REGION"]    = region

    s3Destination = f"s3://{bucket}/{folder}" if folder else f"s3://{bucket}"
    allSuccess    = True

    for localPath, deleteRemoved in syncTargets:
        expandedPath = expandPath(localPath)

        if not os.path.exists(expandedPath):
            print(color_text(f"     Skipping (not found): {localPath}", fg=YELLOW))
            writeLog(logFile, f"S3 SYNC SKIPPED: Path not found - {localPath}")
            continue

        folderName = os.path.basename(expandedPath)
        targetS3   = f"{s3Destination}/{folderName}"

        print(f"     Syncing: {color_text(folderName, fg=CYAN)}")
        print(f"     To:      {color_text(targetS3, fg=DIM)}")

        cmd = ["aws", "s3", "sync", expandedPath, targetS3,
               "--exclude", "*", "--include", "*.zip"]
        if deleteRemoved:
            cmd.append("--delete")

        try:
            result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=300)

            if result.returncode == 0:
                print(color_text(f"     \u2713 {folderName} synced successfully", fg=GREEN))
                writeLog(logFile, f"S3 SYNC SUCCESS: {folderName} -> {targetS3}")
            else:
                print(color_text(f"     \u2717 {folderName} sync failed", fg=RED))
                if result.stderr:
                    print(color_text(f"       {result.stderr.strip()}", fg=RED))
                writeLog(logFile, f"S3 SYNC FAILED: {folderName} - {result.stderr.strip()}")
                allSuccess = False

        except subprocess.TimeoutExpired:
            print(color_text(f"     \u2717 {folderName} sync timed out (exceeded 5 minutes)", fg=RED))
            writeLog(logFile, f"S3 SYNC FAILED: {folderName} - timed out after 300s")
            allSuccess = False
        except FileNotFoundError:
            print(color_text("     \u2717 AWS CLI not found. Install with: brew install awscli", fg=RED))
            writeLog(logFile, "S3 SYNC FAILED: AWS CLI not installed")
            return False
        except Exception as e:
            print(color_text(f"     \u2717 Error: {e}", fg=RED))
            writeLog(logFile, f"S3 SYNC FAILED: {e}")
            allSuccess = False

    return allSuccess


# =============================================================================
# S3 Bucket Size
# =============================================================================

def _formatBytes(b):
    """Format a byte count as a human-readable string."""
    if b is None:
        return "unknown"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(b) < 1024.0 or unit == "TB":
            return f"{b:.1f} {unit}"
        b /= 1024.0


def getS3BucketSize(s3Config):
    """Return total bytes in the S3 bucket/folder, or None on failure."""
    credentialsFile = s3Config.get("credentialsFile", "~/.backup42_aws")
    creds = loadAwsCredentials(credentialsFile)
    if not creds:
        return None

    bucket    = creds.get("bucket", "")
    folder    = creds.get("folder", "")
    region    = creds.get("region", "us-east-1")
    accessKey = creds.get("aws_access_key_id", "")
    secretKey = creds.get("aws_secret_access_key", "")

    if not bucket or not accessKey or not secretKey:
        return None

    env = os.environ.copy()
    env["AWS_ACCESS_KEY_ID"]     = accessKey
    env["AWS_SECRET_ACCESS_KEY"] = secretKey
    env["AWS_DEFAULT_REGION"]    = region

    s3Path = f"s3://{bucket}/{folder}" if folder else f"s3://{bucket}"

    try:
        result = subprocess.run(
            ["aws", "s3", "ls", s3Path, "--recursive"],
            env=env, capture_output=True, text=True, timeout=60
        )
        if result.returncode != 0:
            return None
        total = 0
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 3:
                try:
                    total += int(parts[2])
                except ValueError:
                    pass
        return total
    except Exception:
        return None


# =============================================================================
# Compression Functions
# =============================================================================

def findLatestBackupFolder(syncPaths):
    """Find the most recent Backup42 folder in the sync paths."""
    latestFolder = None
    latestTime   = None

    for syncPath in syncPaths:
        expandedPath = expandPath(syncPath)
        if not os.path.exists(expandedPath):
            continue

        for item in os.listdir(expandedPath):
            itemPath = os.path.join(expandedPath, item)
            if os.path.isdir(itemPath) and "_Backup42" in item:
                try:
                    modTime = os.path.getmtime(itemPath)
                    if latestTime is None or modTime > latestTime:
                        latestTime   = modTime
                        latestFolder = itemPath
                except Exception:
                    continue

    return latestFolder


def compressBackupSubfolders(syncPaths, deleteAfterCompress, logFile):
    """Compress subfolders in the latest backup folder."""
    # Log each path being searched so failures are easy to diagnose
    for sp in syncPaths:
        expanded = expandPath(sp)
        exists   = os.path.exists(expanded)
        if exists:
            found = [item for item in os.listdir(expanded)
                     if os.path.isdir(os.path.join(expanded, item)) and "_Backup42" in item]
            if found:
                writeLog(logFile, f"COMPRESS: Searching {expanded} — found: {', '.join(found)}")
            else:
                writeLog(logFile, f"COMPRESS: Searching {expanded} — no _Backup42 folder found")
        else:
            writeLog(logFile, f"COMPRESS: Path does not exist: {expanded}")

    latestFolder = findLatestBackupFolder(syncPaths)

    if not latestFolder:
        print(color_text("     No Backup42 folder found to compress — skipping", fg=YELLOW))
        writeLog(logFile, "COMPRESS: No Backup42 folder found — skipping compression")
        return True  # Not a failure; nothing to compress

    print(f"     Backup folder: {color_text(os.path.basename(latestFolder), fg=CYAN)}")

    subfolders = [
        os.path.join(latestFolder, item)
        for item in os.listdir(latestFolder)
        if os.path.isdir(os.path.join(latestFolder, item)) and not item.startswith('.')
    ]

    if not subfolders:
        print(color_text("     No subfolders to compress", fg=YELLOW))
        writeLog(logFile, "COMPRESS: No subfolders found")
        return True

    allSuccess      = True
    compressedCount = 0

    for subfolder in subfolders:
        folderName = os.path.basename(subfolder)
        zipPath    = subfolder + ".zip"

        if os.path.exists(zipPath):
            print(f"     Skipping (already exists): {color_text(folderName + '.zip', fg=DIM)}")
            continue

        print(f"     Compressing: {color_text(folderName, fg=CYAN)}", end="", flush=True)

        try:
            with zipfile.ZipFile(zipPath, 'w', zipfile.ZIP_DEFLATED) as zf:
                for root, dirs, files in os.walk(subfolder):
                    for file in files:
                        filePath = os.path.join(root, file)
                        arcName  = os.path.relpath(filePath, subfolder)
                        zf.write(filePath, arcName)

            originalSize = sum(
                os.path.getsize(os.path.join(root, f))
                for root, dirs, files in os.walk(subfolder)
                for f in files
            )
            compressedSize = os.path.getsize(zipPath)

            if originalSize > 0:
                ratio    = (1 - compressedSize / originalSize) * 100
                sizeInfo = f" ({compressedSize // (1024*1024)}MB, {ratio:.1f}% smaller)"
            else:
                sizeInfo = ""

            print(color_text(f" \u2713{sizeInfo}", fg=GREEN))
            writeLog(logFile, f"COMPRESS SUCCESS: {folderName} -> {folderName}.zip")
            compressedCount += 1

            if deleteAfterCompress:
                try:
                    shutil.rmtree(subfolder)
                    writeLog(logFile, f"DELETED: {folderName}")
                except Exception as e:
                    print(color_text(f"     Warning: Could not delete {folderName}: {e}", fg=YELLOW))
                    writeLog(logFile, f"DELETE FAILED: {folderName} - {e}")

        except Exception as e:
            print(color_text(f" \u2717 Error: {e}", fg=RED))
            writeLog(logFile, f"COMPRESS FAILED: {folderName} - {e}")
            allSuccess = False

    print(f"     Compressed {color_text(str(compressedCount), fg=GREEN)} subfolder(s)")
    return allSuccess


# =============================================================================
# Job Runner
# =============================================================================

def runBackupJob(job, config, jobNumber, totalJobs, logFile):
    """Run a single backup job and return success status."""
    jobType   = job.get("type", "folder")
    profileId = job.get("profile", "")
    name      = job.get("name", f"Job {jobNumber}")

    profiles = config.get("folderProfiles", []) if jobType == "folder" \
               else config.get("mysqlProfiles", [])

    profile = next((p for p in profiles
                    if p.get("profileId", "").lower() == profileId.lower()), None)

    if not profile:
        print(color_text(f"     Error: Profile not found: {profileId}", fg=RED))
        writeLog(logFile, f"FAILED: {name} ({profileId}) - profile not found")
        return False

    width = get_width()
    print(f"\n{color_text(f'[{jobNumber}/{totalJobs}]', fg=CYAN, style=BOLD)} "
          f"{color_text(name, fg=WHITE, style=BOLD)}")
    print(f"     Profile: {color_text(profileId, fg=YELLOW)} ({jobType})")
    print("-" * min(60, width))

    try:
        if jobType == "folder":
            ignoreFiles = config.get("ignoreFiles", [".DS_Store", ".git", ".localized"])
            jobDetail   = runFolderBackup(profile, ignoreFiles, logFile)
        else:
            jobDetail = runMySQLBackup(profile, logFile)

        success = jobDetail.get('success', False) if isinstance(jobDetail, dict) else bool(jobDetail)
        detail  = {
            'name':     name,
            'type':     jobType,
            'profileId':profileId,
            'detail':   jobDetail if isinstance(jobDetail, dict) else {},
        }

        if success:
            print(color_text(f"     \u2713 {name} completed successfully", fg=GREEN))
            writeLog(logFile, f"SUCCESS: {name} ({profileId})")
        else:
            print(color_text(f"     \u2717 {name} completed with errors", fg=YELLOW))
            writeLog(logFile, f"PARTIAL: {name} ({profileId}) - completed with errors")
        return success, detail

    except Exception as e:
        print(color_text(f"     \u2717 Error: {e}", fg=RED))
        writeLog(logFile, f"FAILED: {name} ({profileId}) - {e}")
        return False, {'name': name, 'type': jobType, 'profileId': profileId, 'detail': {}}


# =============================================================================
# Main Functions
# =============================================================================

def runSyncOnly():
    """Run S3 sync only, skipping backup jobs."""
    scriptStart(SCRIPT_NAME)

    config          = loadConfig()
    logFile         = expandPath(config.get("logFile", "~/Documents/log/backup42.log"))
    s3Config        = config.get("s3Sync", {})
    s3Enabled       = s3Config.get("enabled", False)
    settings        = config.get("settings", {})
    pauseOnComplete = settings.get("pauseOnComplete", True)
    _s = config.get('successAudio', _DEFAULT_SOUND_SUCCESS)
    sound_success = _s if _s.startswith('http') else os.path.expanduser(_s)
    _f = config.get('failureAudio', _DEFAULT_SOUND_FAILURE)
    sound_failure = _f if _f.startswith('http') else os.path.expanduser(_f)

    # ── Init timing globals ────────────────────────────────────────────────
    global _run_start_time, _run_end_time, _current_profile
    _current_profile = os.path.splitext(os.path.basename(CONFIG_FILE))[0]
    _run_start_time  = None
    _run_end_time    = None

    # Setup stationary display — start running immediately (no pre-flight prompt)
    _setup_display('AWS S3 Upload', 'running')

    def _sigwinch(signum, frame):
        size = shutil.get_terminal_size()
        if size.lines >= MIN_HEIGHT:
            _setup_display(_current_action, _current_state)

    signal.signal(signal.SIGWINCH, _sigwinch)

    if not s3Enabled:
        print(color_text("\n  S3 sync is disabled in configuration.", fg=YELLOW))
        print(color_text("  Enable it by setting s3Sync.enabled = true in backup42Config.json", fg=DIM))
        _cleanup_display()
        pause("  Press Enter to exit...")
        return

    startTime       = datetime.now()
    _run_start_time = startTime
    _start_timer()

    print(color_text("  Running S3 sync only (skipping backups)...", fg=YELLOW, style=BOLD))
    print()

    writeLog(logFile, "=" * 50)
    writeLog(logFile, "BACKUP42 S3 SYNC ONLY")
    writeLog(logFile, "S3 SYNC STARTED")

    s3SyncSuccess = syncToS3(s3Config, logFile)

    endTime       = datetime.now()
    _run_end_time = endTime
    duration      = endTime - startTime
    _stop_timer()

    if s3SyncSuccess:
        writeLog(logFile, "S3 SYNC COMPLETED SUCCESSFULLY")
    else:
        writeLog(logFile, "S3 SYNC COMPLETED WITH ERRORS")

    writeLog(logFile, f"BACKUP42 S3 SYNC ONLY COMPLETED - duration: {duration}")
    writeLog(logFile, "=" * 50)

    if not pauseOnComplete:
        _cleanup_display()
        return

    # ── Alert, clean up display, then show closing screen ─────────────────
    _cleanup_display()
    clear_screen()
    if s3SyncSuccess:
        play_sound(get_project_sound(SCRIPT_NAME, 'successAudio', sound_success))
    else:
        play_sound(get_project_sound(SCRIPT_NAME, 'failureAudio', sound_failure))
    pause("  Continue...")

    # Closing screen: simple header + summary
    width = get_width()
    print("=" * width)
    print(f" {BOLD}{CYAN}{SCRIPT_NAME}{RESET} {MAGENTA}{VERSION}{RESET}")
    print("=" * width)

    _print_summary(
        total_jobs=0,
        success_count=0,
        failed_jobs=[],
        compress_files=False,
        compress_success=None,
        s3_enabled=s3Enabled,
        s3_sync_success=s3SyncSuccess,
        duration=duration,
        start_time=startTime,
        end_time=endTime,
    )

    pause("  Press Enter to exit...")
    _show_exit_text(byeMessage)


def _collectProfileS3Targets(profilesById, selectedIds, defaultDeleteRemoved):
    """Build syncToS3() targets from profiles that opt into S3 sync individually.

    Only used when the global s3Sync.enabled is false. Each selected profile's
    own s3Sync.enabled flag decides whether its backup destination gets synced;
    a profile's deleteRemoved falls back to the global default when unset.
    """
    targets = []
    for pid in selectedIds:
        profile = profilesById.get(pid)
        if not profile:
            continue
        profileS3 = profile.get('s3Sync', {})
        if not profileS3.get('enabled', False):
            continue
        path = profile.get('altDestinationFolder') or profile.get('destinationFolder')
        if not path:
            continue
        targets.append({
            'path':          path,
            'deleteRemoved': bool(profileS3.get('deleteRemoved', defaultDeleteRemoved)),
        })
    return targets


def main(no_menu=False):
    """Main function to run all backup jobs."""
    global _global_config
    scriptStart(SCRIPT_NAME)

    config   = loadConfig()
    _global_config = config
    settings = config.get("settings", {})
    logFile  = expandPath(config.get("logFile", "~/Documents/log/backup42.log"))
    _s = config.get('successAudio', _DEFAULT_SOUND_SUCCESS)
    sound_success = _s if _s.startswith('http') else os.path.expanduser(_s)
    _f = config.get('failureAudio', _DEFAULT_SOUND_FAILURE)
    sound_failure = _f if _f.startswith('http') else os.path.expanduser(_f)

    continueOnError = settings.get("continueOnError", True)
    showSummary     = settings.get("showSummary", True)
    pauseOnComplete = settings.get("pauseOnComplete", True)

    welcomeMessage = config.get("welcomeMessage", "")
    byeMessage     = config.get("byeMessage", "")

    # ── Profile selection (or use defaults if --no-menu) ──────────────────
    if no_menu:
        selected_folder_ids = [
            p['profileId'] for p in config.get('folderProfiles', [])
            if p.get('checkedByDefault', False)
        ]
        selected_mysql_ids = [
            p['profileId'] for p in config.get('mysqlProfiles', [])
            if p.get('checkedByDefault', False)
        ]
        menu_options = {
            'compressFiles':               settings.get('compressFiles', False),
            'deleteFolderAfterCompressed': settings.get('deleteFolderAfterCompressed', False),
            'gitPushAll':                  config.get('gitPushAll', {}).get('enabled', False),
            's3Sync':                      config.get('s3Sync', {}).get('enabled', False),
            'deleteRemoved':               config.get('s3Sync', {}).get('deleteRemoved', False),
        }
    else:
        result = _run_selection_menu(config)
        if result is None:
            clear_screen()
            _show_exit_text(byeMessage)
            return
        selected_folder_ids = result['folderProfileIds']
        selected_mysql_ids  = result['mysqlProfileIds']
        menu_options        = result['options']

    # ── Build synthetic job dicts from selected profiles ──────────────────
    all_folder_profiles = {p['profileId']: p for p in config.get('folderProfiles', [])}
    all_mysql_profiles  = {p['profileId']: p for p in config.get('mysqlProfiles', [])}

    folderJobs = [
        {'type': 'folder', 'profile': pid, 'name': pid, 'enabled': True}
        for pid in selected_folder_ids
        if pid in all_folder_profiles
    ]
    mysqlJobs = [
        {'type': 'mysql', 'profile': pid,
         'name': all_mysql_profiles[pid].get('name', pid), 'enabled': True}
        for pid in selected_mysql_ids
        if pid in all_mysql_profiles
    ]
    totalJobs = len(folderJobs) + len(mysqlJobs)

    # ── Apply option overrides from menu ───────────────────────────────────
    compressFiles               = menu_options.get('compressFiles', False)
    deleteFolderAfterCompressed = menu_options.get('deleteFolderAfterCompressed', False)
    gitEnabled                  = menu_options.get('gitPushAll', False)
    globalS3Enabled             = menu_options.get('s3Sync', False)
    globalDeleteRemoved         = menu_options.get('deleteRemoved', False)

    s3Config = dict(config.get('s3Sync', {}))
    s3Config['deleteRemoved'] = globalDeleteRemoved

    if globalS3Enabled:
        # Global switch is on — it overrides every profile's own s3Sync
        # setting, so the configured syncPaths[] is used as-is.
        s3Config['enabled'] = True
    else:
        # Global switch is off — fall back to profiles that opted in
        # individually via their own s3Sync.enabled.
        profileTargets = (
            _collectProfileS3Targets(all_folder_profiles, selected_folder_ids, globalDeleteRemoved) +
            _collectProfileS3Targets(all_mysql_profiles,  selected_mysql_ids,  globalDeleteRemoved)
        )
        s3Config['enabled']   = bool(profileTargets)
        s3Config['syncPaths'] = profileTargets

    s3Enabled         = s3Config['enabled']
    s3SyncAfterBackup = s3Config.get('syncAfterBackup', True)

    gitCfg       = config.get('gitPushAll', {})
    gitScriptRaw = gitCfg.get('scriptPath', '~/Documents/script/gitPushAll/gitPushAll.py')
    gitMessage   = gitCfg.get('commitMessage', 'Backup42')
    gitScript    = os.path.expanduser(gitScriptRaw)

    if totalJobs == 0:
        clear_screen()
        width = get_width()
        print("=" * width)
        print(f" {BOLD}{CYAN}{SCRIPT_NAME}{RESET} {MAGENTA}{VERSION}{RESET}")
        print("=" * width)
        print(color_text("\n  No profiles selected.", fg=YELLOW))
        print()
        pause("  Press Enter to exit...")
        _show_exit_text(byeMessage)
        return

    # ── Init timing globals before display setup ──────────────────────────
    global _run_start_time, _run_end_time, _current_profile
    _current_profile = os.path.splitext(os.path.basename(CONFIG_FILE))[0]
    _run_start_time  = None
    _run_end_time    = None

    # ── Set up display (running state — selection menu already confirmed) ──
    _setup_display('', 'running')

    # ── 3-second countdown before backup begins (ESC/Q cancels) ────────────
    if not _show_startup_countdown(3):
        sys.stdout.write(_rst_sr() + _show_cur())
        sys.stdout.flush()
        clear_screen()
        _show_exit_text(byeMessage)
        return

    # ── SIGWINCH: full redraw on terminal resize ───────────────────────────
    def _sigwinch(signum, frame):
        size = shutil.get_terminal_size()
        if size.lines >= MIN_HEIGHT:
            _setup_display(_current_action, _current_state)

    signal.signal(signal.SIGWINCH, _sigwinch)

    # ── Start keyboard listener in running state ───────────────────────────
    kb = KeyboardListener()
    kb.start()
    kb.set_state('running')
    _update_footer('running')

    startTime        = datetime.now()
    _run_start_time  = startTime
    _start_timer()

    successCount     = 0
    failedJobs       = []
    jobDetails       = []
    interrupted      = False
    all_cleanup_paths = []

    # Reset phase status tracking for this run
    global _done_actions, _failed_actions
    _done_actions  = []
    _failed_actions = []

    bucketSizeBefore = getS3BucketSize(s3Config) if s3Enabled else None

    writeLog(logFile, "=" * 50)
    writeLog(logFile, f"BACKUP42 STARTED - {totalJobs} jobs")
    _notify_docinfo(config, 'start', f'Backup42 started — {totalJobs} jobs')

    # ── Phase: Backup Files ───────────────────────────────────────────────
    _files_fail_start = len(failedJobs)
    if folderJobs and not kb.quit_event.is_set():
        _update_action_row('Backup Files')
        print(color_text(f"\n  Starting {len(folderJobs)} file backup job(s)...", fg=YELLOW, style=BOLD))
        print(f"  Start time: {startTime.strftime('%b %d, %Y %I:%M %p').lower()}")
        print()
        for i, job in enumerate(folderJobs, start=1):
            if kb.quit_event.is_set():
                interrupted = True
                break
            success, jobDetail = runBackupJob(job, config, i, len(folderJobs), logFile)
            jobDetails.append(jobDetail)
            if success:
                successCount += 1
            else:
                job_name = job.get("name", f"File Job {i}")
                failedJobs.append(job_name)
                _notify_docinfo(config, 'error', f'Backup job failed: {job_name}')
                if not continueOnError:
                    break
        _mark_action('Backup Files', len(failedJobs) == _files_fail_start)
        _update_action_row(_current_action)

    # ── Phase: Backup Databases ───────────────────────────────────────────
    _dbs_fail_start = len(failedJobs)
    if mysqlJobs and not kb.quit_event.is_set():
        _update_action_row('Backup Databases')
        print(color_text(f"\n  Starting {len(mysqlJobs)} database backup job(s)...", fg=YELLOW, style=BOLD))
        print()
        for i, job in enumerate(mysqlJobs, start=1):
            if kb.quit_event.is_set():
                interrupted = True
                break
            success, jobDetail = runBackupJob(job, config, i, len(mysqlJobs), logFile)
            jobDetails.append(jobDetail)
            if success:
                successCount += 1
            else:
                job_name = job.get("name", f"DB Job {i}")
                failedJobs.append(job_name)
                _notify_docinfo(config, 'error', f'Backup job failed: {job_name}')
                if not continueOnError:
                    break
        _mark_action('Backup Databases', len(failedJobs) == _dbs_fail_start)
        _update_action_row(_current_action)

    # ── Phase: Zipping ────────────────────────────────────────────────────
    compressSuccess = None
    if compressFiles and not kb.quit_event.is_set():
        # Folder discovery for zipping always looks at the raw configured
        # syncPaths (all known backup destinations), independent of which
        # profiles opted into S3 sync for this particular run.
        syncPaths = config.get("s3Sync", {}).get("syncPaths", [])
        if syncPaths:
            _update_action_row('Zipping')
            print(color_text("\n  Compressing backup folders...", fg=YELLOW, style=BOLD))
            print()
            writeLog(logFile, "COMPRESSION STARTED")
            compressSuccess = compressBackupSubfolders(syncPaths, deleteFolderAfterCompressed, logFile)
            if compressSuccess:
                writeLog(logFile, "COMPRESSION COMPLETED SUCCESSFULLY")
            else:
                writeLog(logFile, "COMPRESSION COMPLETED WITH ERRORS")
            _mark_action('Zipping', compressSuccess)
            _update_action_row(_current_action)

    # ── Phase: AWS S3 Upload ──────────────────────────────────────────────
    s3SyncSuccess = None
    if s3Enabled and s3SyncAfterBackup and not kb.quit_event.is_set():
        _update_action_row('AWS S3 Upload')
        print(color_text("\n  Uploading to AWS S3...", fg=YELLOW, style=BOLD))
        print()
        writeLog(logFile, "S3 SYNC STARTED")
        s3SyncSuccess = syncToS3(s3Config, logFile)
        if s3SyncSuccess:
            print(color_text("\n     S3 sync completed successfully", fg=GREEN))
            writeLog(logFile, "S3 SYNC COMPLETED SUCCESSFULLY")
        else:
            print(color_text("\n     S3 sync completed with errors", fg=YELLOW))
            writeLog(logFile, "S3 SYNC COMPLETED WITH ERRORS")
        _mark_action('AWS S3 Upload', s3SyncSuccess)
        _update_action_row(_current_action)
    bucketSizeAfter = getS3BucketSize(s3Config) if (s3Enabled and s3SyncAfterBackup) else None

    if interrupted or kb.quit_event.is_set():
        writeLog(logFile, "BACKUP42 INTERRUPTED BY USER")

        # ── Collect output paths created this run ─────────────────────────
        all_cleanup_paths = []
        for jd in jobDetails:
            all_cleanup_paths.extend(jd.get('detail', {}).get('cleanupPaths', []))
        # De-duplicate while preserving order
        seen = set()
        all_cleanup_paths = [p for p in all_cleanup_paths
                             if not (p in seen or seen.add(p))]

    # ── Phase: Git Push All ───────────────────────────────────────────────
    if gitEnabled and not interrupted and not kb.quit_event.is_set():
        _update_action_row('Git Push All')
        print(color_text("\n  Running Git Push All...", fg=YELLOW, style=BOLD))
        print()
        writeLog(logFile, "GIT PUSH ALL STARTED")
        try:
            git_result = subprocess.run(
                [sys.executable, gitScript, '--auto', gitMessage],
                timeout=120
            )
            git_exit = git_result.returncode
        except Exception as e:
            print(color_text(f"  Git Push All error: {e}", fg=RED))
            git_exit = 1
        if git_exit == 0:
            writeLog(logFile, "GIT PUSH ALL COMPLETED SUCCESSFULLY")
        else:
            writeLog(logFile, "GIT PUSH ALL COMPLETED WITH ERRORS")

    # ── Wrap up ───────────────────────────────────────────────────────────
    endTime        = datetime.now()
    _run_end_time  = endTime
    duration       = endTime - startTime
    _stop_timer()

    writeLog(logFile, f"BACKUP42 COMPLETED - {successCount}/{totalJobs} successful, duration: {duration}")
    _notify_docinfo(
        config, 'end',
        f'Backup42 completed — {successCount}/{totalJobs} successful',
        f'Duration: {duration}' + (f' | Failed: {", ".join(failedJobs)}' if failedJobs else ''),
        {'summary': f'{successCount}/{totalJobs} jobs succeeded',
         'warnings': 0,
         'errors': len(failedJobs)}
    )
    if failedJobs:
        writeLog(logFile, f"Failed jobs: {', '.join(failedJobs)}")
    writeLog(logFile, "=" * 50)

    # Stop keyboard listener and restore terminal
    kb.stop()
    _cleanup_display()

    # ── Interrupt cleanup prompt ───────────────────────────────────────────
    if (interrupted or kb.quit_event.is_set()) and all_cleanup_paths:
        _show_interrupt_prompt(all_cleanup_paths, logFile)

    if not pauseOnComplete:
        return

    # ── Update legend, play sound, wait for Enter ──────────────────────────
    _update_footer('complete')
    if failedJobs:
        play_sound(get_project_sound(SCRIPT_NAME, 'failureAudio', sound_failure))
    else:
        play_sound(get_project_sound(SCRIPT_NAME, 'successAudio', sound_success))
    input("")   # Legend is the prompt — wait silently for Enter

    # ── Report summary ─────────────────────────────────────────────────────
    if showSummary:
        _print_detailed_report(
            jobDetails=jobDetails,
            s3Enabled=s3Enabled,
            s3SyncSuccess=s3SyncSuccess,
            bucketSizeBefore=bucketSizeBefore,
            bucketSizeAfter=bucketSizeAfter,
            duration=duration,
            startTime=startTime,
            endTime=endTime,
            logFile=logFile,
        )

    pause("  Press Enter to exit...")
    _show_exit_text(byeMessage)


def showUsage():
    """Display usage information."""
    print(color_text("\n  Usage:", fg=CYAN, style=BOLD))
    print(f"    {os.path.basename(__file__)}                       Show profile selection menu, then run")
    print(f"    {os.path.basename(__file__)} --no-menu             Run defaults (checkedByDefault), no menu")
    print(f"    {os.path.basename(__file__)} sync                  S3 sync only (skip backups)")
    print(f"    {os.path.basename(__file__)} --config NAME.json    Use alternate config file")
    print(f"    {os.path.basename(__file__)} help                  Show this help message")
    print()


# =============================================================================
# Entry Point
# =============================================================================

if __name__ == "__main__":
    mode    = "full"
    no_menu = False
    args    = list(sys.argv[1:])

    # Optional config file: --config NAME.json  or  NAME.json  or  -c NAME.json
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--config", "-c") and i + 1 < len(args):
            cfg_arg = args[i + 1]
            CONFIG_FILE = cfg_arg if os.path.isabs(cfg_arg) else os.path.join(SCRIPT_DIR, cfg_arg)
            args = args[:i] + args[i + 2:]
            break
        elif a.lower().endswith(".json"):
            CONFIG_FILE = a if os.path.isabs(a) else os.path.join(SCRIPT_DIR, a)
            args = args[:i] + args[i + 1:]
            break
        i += 1

    # --no-menu flag
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--no-menu":
            no_menu = True
            args = args[:i] + args[i + 1:]
            break
        i += 1

    if args:
        arg = args[0].lower()
        if arg in ["sync", "s3", "upload"]:
            mode = "sync"
        elif arg in ["help", "-h", "--help", "?"]:
            clear_screen()
            width = get_width()
            print("=" * width)
            print(f" {BOLD}{CYAN}{SCRIPT_NAME}{RESET} {MAGENTA}{VERSION}{RESET}")
            print("=" * width)
            showUsage()
            sys.exit(0)
        else:
            clear_screen()
            width = get_width()
            print("=" * width)
            print(f" {BOLD}{CYAN}{SCRIPT_NAME}{RESET} {MAGENTA}{VERSION}{RESET}")
            print("=" * width)
            print(color_text(f"\n  Unknown command: {args[0]}", fg=RED))
            showUsage()
            sys.exit(1)

    try:
        if mode == "sync":
            runSyncOnly()
        else:
            main(no_menu=no_menu)
    except KeyboardInterrupt:
        # Ensure terminal is always restored on Ctrl+C
        try:
            _cleanup_display()
        except Exception:
            pass
        clear_screen()
        width = get_width()
        print("=" * width)
        print(f" {BOLD}{CYAN}{SCRIPT_NAME}{RESET} {MAGENTA}{VERSION}{RESET}")
        print("=" * width)
        print(color_text("\n  Backup interrupted by user.", fg=YELLOW))
        print()
        _show_exit_text(byeMessage)
    except Exception as e:
        # Unhandled crash — restore terminal and notify DocInfo
        try:
            _cleanup_display()
        except Exception:
            pass
        if _global_config:
            _notify_docinfo(_global_config, 'error',
                            f'Backup42 crashed: {type(e).__name__}',
                            str(e))
        raise
    finally:
        scriptEnd(SCRIPT_NAME)
