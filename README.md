# Threads Control Center (Scaffold)

This repository is a starter for a server-oriented automation stack with a desktop operator panel.

It includes:
- account and proxy config loading
- isolated browser context template (Playwright)
- session state save/load (`storage_state` JSON)
- robust OAuth popup flow handling (`page.expect_popup`)
- OpenRouter LLM client
- media pre-processing helper
- task scheduler with bounded concurrency
- desktop UI (CustomTkinter) that can be packed as `.exe`

## Quick start

```powershell
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e .
copy .env.example .env
# put OPENROUTER_API_KEY into .env
copy .\configs\app.example.yaml .\configs\app.yaml
playwright install chromium
python -m control_center.main
```

## Build EXE (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1
```

Output:
- `dist\ThreadsControlCenter.exe`

## Notes

- This project is designed so heavy processing and browser workloads can run on Linux server workers.
- The `.exe` acts as an operator panel/launcher and can call backend services.
- Project continuity docs:
  - `PROJECT_STATUS.md`
  - `RUNBOOK.md`
