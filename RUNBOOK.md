# RUNBOOK

## 1. Local Setup (Windows)
```powershell
cd "C:\Users\181\Documents\New project"
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e .
playwright install chromium
copy .env.example .env
copy .\configs\app.example.yaml .\configs\app.yaml
```

Edit `.env` and set:
```env
OPENROUTER_API_KEY=your_key_here
```

## 2. Run App
```powershell
python -m control_center.main
```

## 3. Build EXE
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1
```
Output:
- `dist\ThreadsControlCenter.exe`

## 4. Daily Workflow
1. Start app.
2. Select account cabinet.
3. Check/update connection profile:
   - custom proxy
   - session JSON import if needed
4. Connect account (if not connected).
5. Configure scheduling and filters.
6. Run jobs and monitor `Jobs Queue`.

## 5. Add Account
1. Click `+ Add account`.
2. Fill account fields (id/UA/viewport/proxy).
3. Optional: import session JSON.
4. Optional: connect now.

## 6. Delete Account
1. In account card click `Delete`.
2. Confirm in modal dialog.
3. Account is removed from:
   - `configs/app.yaml`
   - cabinets DB/files
   - local session JSON

## 7. Important Files
- `configs/app.yaml` - app/account/proxy config
- `configs/app.example.yaml` - clean template for Git
- `PROJECT_STATUS.md` - project state snapshot
- `data/account_cabinets.json` - per-account cabinet data
- `src/control_center/ui.py` - main desktop UI
- `src/control_center/services/platform_gateway.py` - browser flow
- `src/control_center/services/oauth_flow.py` - robust OAuth popup logic

## 8. Troubleshooting
- `ModuleNotFoundError: control_center`:
  - run `pip install -e .`
- `No module named yaml`:
  - run `pip install -e .` (installs dependencies)
- Browser does not start:
  - run `playwright install chromium`
- LLM check fails:
  - verify `.env` and valid `OPENROUTER_API_KEY`

## 9. Continue On Mac
```bash
git clone <repo_url>
cd <repo_name>
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e .
playwright install chromium
cp .env.example .env
python -m control_center.main
```

## 10. End-of-Session Ritual
1. Update `PROJECT_STATUS.md`:
   - what changed
   - what is next
2. Commit changes:
```powershell
git add .
git commit -m "Describe completed work"
git push
```
