# D-drive project and media migration plan

**Goal:** Move the blog/homepage development workspace and blog media off C: while keeping existing automation usable and rewriting persistent path references to D:.

**Destinations:**
- `C:\workspace` -> `D:\workspace`
- `C:\Users\kknuh\Desktop\블로그사진` -> `D:\BlogMedia`

**Safety model:** Copy first, compare all regular files by relative path and size, stop writers, perform a final delta copy, switch runtime/config paths, then remove the verified C: payloads. Leave directory junctions at the former paths as compatibility fallbacks; these consume negligible C: space. Do not delete OneDrive cloud data.

### Task 1: Inventory and collision gates
- Confirm D: capacity, destination absence, source counts/sizes, active writers, scheduled tasks, and exact path-reference forms.
- Red test: a D-migration verifier must fail before copies and path changes.

### Task 2: Stage copies on D:
- Copy `C:\workspace` to `D:\workspace` and blog media to `D:\BlogMedia` without deleting sources.
- Compare source and destination regular files by relative path and size.

### Task 3: Stop writers and perform final delta copy
- Stop the development server/task tree and blog/browser automation processes using the two source trees.
- Re-copy deltas and repeat comparison until no missing or size-mismatched files remain.

### Task 4: Rewrite persistent paths and integrations
- Rewrite text/config/source path forms:
  - `C:\workspace`, `C:/workspace`, `/mnt/c/workspace` to D: equivalents.
  - local Desktop `블로그사진` paths to `D:\BlogMedia`, `D:/BlogMedia`, `/mnt/d/BlogMedia`.
- Preserve file encodings and back up every rewritten file.
- Update the `AutoBlogServer` scheduled-task action to `D:\workspace\scripts\run-auto-blog-server.ps1`.

### Task 5: Switch storage roots
- Rename the exact verified C: source directories, create compatibility junctions pointing to D:, validate access through both paths, then remove only the renamed C: payload directories.
- Never remove the OneDrive copy while an account is still linked.

### Task 6: Restart and verify
- Start the blog automation from D:, confirm the scheduled task, port 3000 HTTP response, root lint, homepage lint/tests/build, source syntax, D-path scans, junction targets, and C: space reclaimed.
- Complete the supported OneDrive UI unlink and disable OneDrive auto-start only after account disconnection is confirmed.
