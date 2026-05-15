# Project Status

## Snapshot Date
- 2026-05-16 (Europe/Moscow)

## Current Goal
- Build a desktop control center for multi-account Threads workflows using Playwright.
- Keep per-account "cabinet" data (proxy, session, assets, schedules, filters).

## What Is Already Done
- Desktop UI built with `customtkinter`.
- Account cabinets sidebar with:
  - add account wizard
  - open account
  - delete account with confirmation
- Per-account dashboard:
  - connect status
  - KPI metrics
  - performance chart
- Per-account connection profile:
  - custom proxy toggle and fields
  - cookies/session JSON import
- Session handling:
  - save/load storage state JSON per account
- OAuth popup flow hardening:
  - popup capture via `page.expect_popup()`
  - wait manual interaction
  - wait popup close
  - save state with retries
- LLM integration switched to OpenRouter:
  - `OPENROUTER_API_KEY` from `.env`
  - model config from `configs/app.yaml`
- Jobs queue tab with statuses:
  - `queued`, `running`, `done`, `failed`
- Media and captions upload per account.
- Tone-of-voice file upload per account.
- Scheduling tab with timer/task entries.
- Neurocomment filter persistence:
  - min likes
  - min comments

## In Progress / Recently Added
- Neurocomment filter UI block added to Scheduling tab.
- Filter persistence added in cabinet store.
- Needs runtime validation in the app UI.

## Next Priorities
1. Validate neurocomment filter block in UI and save flow.
2. Wire filters into real post selection/parsing pipeline.
3. Implement neurocomment execution job (5-10/day) with randomization.
4. Add per-account IP check button (verify active proxy).
5. Add schedule edit/delete/toggle controls.
6. Prepare Linux server mode (`api + worker + redis`) and keep desktop as control panel.

## Risks / Notes
- Proxy changes apply on next browser launch, not to already-open browser.
- Keep `.env` local only, never commit real keys.
- Rotate leaked API keys immediately.

## Key Data Paths
- Config: `configs/app.yaml`
- Cabinets DB: `data/account_cabinets.json`
- Account cabinet files: `data/cabinets/<account_id>/...`
- Sessions: `data/sessions/<account_id>.json`

## Quick Resume Checklist
1. Open `RUNBOOK.md`.
2. Start app locally.
3. Verify selected account proxy/session settings.
4. Continue from "Next Priorities" item 1.
