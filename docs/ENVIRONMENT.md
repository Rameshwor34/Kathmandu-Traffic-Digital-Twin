# Environment (directive v2, M10)

Measured on the owner machine (Windows, repo in
`C:\Users\LENOVO\Desktop\Kathmandu-Traffic-Digital-Twin`). Update at every
milestone with actuals; never record an install as present without a path
+ version probe.

| Tool | Required | Status (2026-12-11) | Evidence |
|---|---|---|---|
| Python venv (`.venv`) | yes | PRESENT | `.\.venv\Scripts\python.exe` 3.12.10; eclipse-sumo 1.29.0, pyarrow 26.0.1, pytest 9.2.0 (see `pip list` at M9) |
| SUMO 1.29.0 (pip wheel) | yes | PRESENT | `.venv\Lib\site-packages\sumo\bin\sumo.exe` via `find_sumo_executable()`; `ktdt.build_all` stage `sumo_verify` |
| Node | viewer only | PRESENT | v24.17.0 (M9 syntax check) |
| .NET SDK 8 | yes (M10) | INSTALLING (bg `bgp_26522e1a9001n0sCTAd8zb3jxk`) | winget `Microsoft.DotNet.SDK.8` 8.0.428 downloading/verifying; `C:\Program Files\dotnet\dotnet.exe` not yet present at last probe |
| Unity Hub | yes | BROKEN via winget | winget reports installed (4.0.3.65535) but no `Unity Hub.exe` anywhere on disk (searched Program Files, (x86), LOCALAPPDATA\Programs, registry uninstall keys) after install + uninstall/reinstall cycle — installer does not materialize silently here. Fallback: direct editor installer (below) |
| Unity Editor 6000.0.86f1 LTS | yes (M10) | DOWNLOADING/INSTALLING (bg `bgp_265299640001aRMGxELO5yazsC`) | Official archive: version `6000.0.86f1`, changeset `08914fffc5c2`, installer `https://download.unity3d.com/download_unity/08914fffc5c2/Windows64EditorInstaller/UnitySetup64-6000.0.86f1.exe` |
| Unity Windows IL2CPP module | yes | PENDING editor | Install via Hub headless once Hub/editor present, or module installer from the same download_unity changeset dir |
| Unity licence (Personal) | yes | **OWNER STEP (only human step)** | See checklist below; polled every milestone by batchmode compile |
| ffmpeg | renders (M19) | not yet probed | install at M19 |

## Owner licence checklist (directive §3 — the only human step)

When the editor is installed, the owner does this once (interactive Unity
account action; credentials are never entered in chat/scripts/repo):

1. Open Unity Hub
2. Sign in
3. Manage Licenses → Add → Get a free personal licence
4. Tell the agent: `unity licensed`

Until then: batchmode compile is polled each milestone
(`Unity.exe -batchmode -nographics -quit -projectPath unity\KTDT -logFile logs\unity_compile.log`)
and all non-Unity work continues without waiting.

## Disk

- C: free at M10 start: 124,399,607,808 B (measured `Get-PSDrive C`).
- Directive transient allowance: up to 140 GB; guard: ≥80 GB free must
  remain after each job's projected output (§6). Counted corpus target
  56 GB (band 50–60 GB, hard stop 60 GB) — see `docs/STORAGE_REPORT.md`.
