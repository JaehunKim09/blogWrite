# C Drive Cleanup and WSL Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reclaim safe-to-recover space on C: and move every registered WSL distribution to D: without losing data or breaking distribution-based launch paths.

**Architecture:** Record exact pre-change state, create VHD backups on D:, remove only regenerable caches and obsolete VS Code payloads, then use WSL's supported move operation. Validate registry base paths, VHD presence, distro boot, the Hermes scheduled task, and absence of persistent references to the old WSL storage paths.

**Tech Stack:** Windows PowerShell, WSL 2.7.8, NTFS, Windows Task Scheduler

**Spec:** Direct user request in the 2026-10-24 session; no separate spec file.

## Global Constraints

- Preserve Downloads, project source, Chrome profile data, current VS Code 1.143.1, `hiberfil.sys`, and `pagefile.sys`.
- Back up all five WSL distributions to `D:\migration-backups\wsl-before-move-20261024` before moving them.
- Place live distributions under `D:\WSL\<distribution-name>`.
- Never delete an old WSL source directory until the supported move command succeeds and the new VHD exists.
- Restart and verify the `Hermes Personal Gateway` scheduled task after the move.

## Review Focus

- An active WSL process must not make the VHD backup inconsistent.
- Distribution names containing punctuation must map to distinct D: directories.
- Registry `BasePath` values must all point to D: after moving.
- Linux-internal paths and scheduled-task `-d Ubuntu` references must remain valid.
- Locked cache files must be reported rather than treated as removed.

---

### Task 1: Capture state and create rollback backups

**Files:**
- Create: `D:\migration-backups\wsl-before-move-20261024\*.vhdx`

- [ ] Record C: and D: free space, WSL names, registry base paths, and source VHD sizes.
- [ ] Stop all WSL distributions with `wsl --shutdown`.
- [ ] Export each distribution as a VHD to the backup directory.
- [ ] Verify five non-empty backup VHD files exist before moving anything.

### Task 2: Remove regenerable data

**Files:**
- Remove contents of: `C:\Users\kknuh\AppData\Local\NVIDIA\DXCache`
- Remove contents of: `C:\ProgramData\NVIDIA Corporation\NVIDIA App\UpdateFramework\ota-artifacts`
- Remove obsolete VS Code version directories except `e646868227` (1.143.1).
- Remove contents of: `C:\Users\kknuh\AppData\Roaming\Code\CachedExtensionVSIXs`
- Remove contents of: `C:\Users\kknuh\AppData\Local\CrashDumps`
- Remove removable contents of: `C:\Users\kknuh\AppData\Local\Temp`
- Clean npm's configured cache through `npm cache clean --force`.

- [ ] Reconfirm the current VS Code version and exact obsolete directory list.
- [ ] Remove only the targets above, skipping locked files.
- [ ] Measure every target afterward and record remaining bytes.

### Task 3: Move WSL and verify dependent paths

**Files:**
- Create: `D:\WSL\Ubuntu`
- Create: `D:\WSL\Ubuntu-24.04`
- Create: `D:\WSL\Ubuntu-Hermes`
- Create: `D:\WSL\HermesUbuntu`
- Create: `D:\WSL\HermesUbuntuUser`

- [ ] Move each distribution with WSL's supported `--manage <name> --move <path>` operation.
- [ ] Verify every registry `BasePath` points below `D:\WSL` and every new `ext4.vhdx` exists.
- [ ] Boot each distribution and verify its name plus `/home` access.
- [ ] Search scheduled tasks, process command lines, environment variables, startup commands, and relevant text configuration for old C: WSL storage paths.
- [ ] Restart `Hermes Personal Gateway` and verify it is running against the `Ubuntu` distribution.
- [ ] Shut down verification-only distributions while leaving the Hermes-backed Ubuntu state required by the scheduled task.
- [ ] Record final C: and D: free space and all validation results.
