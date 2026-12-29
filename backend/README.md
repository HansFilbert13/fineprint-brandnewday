# Backend: Goal-Based Due Diligence Agent

A FastAPI server that plans, researches, calculates and writes a cited due diligence report for three goals: lender, listed equity and start-up. The [PRD](../PRD_Goal_Based_Due_Diligence_Agent.md) says what it does, the [technical specification](../TECH_SPEC.md) how the parts fit, and the [finance reference](../due_diligence_agent_finance_reference_1.md) holds every formula (Rule Version 5).

> Every verdict is a **draft recommendation. Not advice. A person decides.** The warning levels are **draft levels, not yet reviewed**.

## Start it

You need Python 3.13. Run these from the `backend` folder, one at a time.

The environment goes in a short path in your home folder. Inside a deeply nested project folder, Windows can't load one of the compiled packages ("The filename or extension is too long").

```powershell
py -3.13 -m venv $HOME\.venvs\finerint
```

```powershell
& $HOME\.venvs\finerint\Scripts\python -m pip install -r requirements-dev.txt
```

```powershell
Copy-Item .env.example .env
```

Fill in `.env`, then start the server:

```powershell
& $HOME\.venvs\finerint\Scripts\python -m uvicorn app.main:app --port 8000
```

The server is at <http://localhost:8000>, and its description is at `/docs` and `/openapi.json`. Without the master key in `.env`, no owner's data can be read, so keep a copy of it somewhere safe.

## Test it

```powershell
& $HOME\.venvs\finerint\Scripts\python -m pytest
```

These tests need no network. The live ones call the model platform, SEC EDGAR, GLEIF and Tavily, and cost model credit:

```powershell
& $HOME\.venvs\finerint\Scripts\python -m pytest -m live -s
```

To check only the four models:

```powershell
& $HOME\.venvs\finerint\Scripts\python -m app.agents.smoke
```

## Where things are

| Folder | What it holds |
|---|---|
| `config` | `settings.yaml` has every threshold, limit and model name. `figures.yaml` lists the figure names, `events.yaml` the warning events, `checklists` the questions |
| `app/data` | Encryption, the owner database, logins and sessions, the document reader, search and guarded web access |
| `app/rules` | The calculators and the decision table. Exact decimals, no AI |
| `app/tools` | The 22 tools, and which agent gets which |
| `app/agents` | The model client, the prompts, each agent's step and the LangGraph run order |
| `app/api`, `app/export` | The routes, live progress, and PDF and Word export |

## How a run goes

1. `POST /api/cases`, then upload any files, then `POST /api/cases/{id}/runs`.
2. Follow `GET /api/cases/{id}/progress`. At `awaiting_approval`, confirm the company with `PUT /plan` and call `POST /plan/approve`.
3. At `needs_person`, settle a split or unclear result with `POST /decide` and a reason.
4. At `awaiting_review`, read `GET /report`, add reviews, and call `POST /reviews/finish`. Exports are marked as drafts until then.

The stage is saved after every step. After a server restart, a run continues when its owner next logs in, because only then can their key be unlocked.

## Models in use

| Role | Specified | In use | Why |
|---|---|---|---|
| `research` | Qwen3.8-Flash | Qwen3.8-Flash | Passes every check |
| `check` | Qwen3.8-Max | DeepSeek-V4.1-Flash-1017 | The key isn't authorised for Qwen3.8-Max (HTTP 430) |
| `decide` | Kimi-K3.1-Pro | DeepSeek-V4.1-Flash-1017 | The key isn't authorised for Kimi-K3.1-Pro (HTTP 430) |
| `write` | DeepSeek-V4.1-Flash-1017 | DeepSeek-V4.1-Flash-1017 | Passes every check |

If the platform authorises the other two, change the two lines in `config/settings.yaml` and run the smoke test.

## Safeguards added after live runs

Real models on real filings made mistakes that no offline test had shown. Code now handles each of them:

- **Debt** is added up from its parts and checked against the company's stated total, so a line for "borrowings" alone can't hide leases or bonds.
- **Standard figures** that the researchers missed are filled in from the company's XBRL data at the SEC, each with its page and quote.
- **One date for the balance sheet.** Figures from two dates are never mixed, and one stray figure can't change which year the accounts are for.
- **Covenants** count only while their loan is shown to be outstanding.
- **Warning events** are read by a second model before they count. A risk factor or "in compliance" isn't an event.
- **A percentage** is never saved as an amount, and an unfinished note is never saved as a fact.
- **A record with a different name**, such as a parent company, never replaces the company the user typed.

## Known limits

- A live run takes about 10 to 16 minutes. Research differs a little each time, so the wording, the sources and some gaps differ too. The rules, levels and limits don't.
- The checker and the decision agent now use the same model, because two of the four specified models aren't available to this key.
- L7, L12 and L14 often show "Not found" for GDS, because the figures weren't found or don't exist. They are never guessed.
- Listed equity needs a share price and either target prices or enough history for the default DCF. Without them the result is "Hold" or worse.

## Choices made where the documents were open

- **Critical questions** are counted by their number in A2.3, so COM-1 and LEN-7 are one question. COM-4 isn't critical for a start-up, because A2.3 doesn't list it.
- **A missing core ratio** (L16 or L17 can't be calculated) gives "Need more information". A2.4 has no row for it, so this follows the rule in A2.6.
- **Warnings in K4 and K8** count towards "three families", because the finance reference puts no asterisk on those columns.
- **A missing cost of equity** uses the 8% floor as a labelled estimate, and the result can't be Buy.
- **The verdict line, coverage table and source list** are written by code, so the writer can't change them.
- **Figures in a sentence** are checked by code against the cited evidence before a model reads it.
- **Not in version 1:** comparing runs (R13), custom templates (R15), Traditional Chinese reports, later goals and the round 3 proposals (#63 to #67).
