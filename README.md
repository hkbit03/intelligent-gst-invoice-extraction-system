# GST Invoice Verification Workbench

A Streamlit app that reads an Indian GST invoice (PDF or image) with a vision language model, checks the values with fixed rules, and lets a person correct and approve them before export.

**Core idea:** the model only *reads*. Plain Python code *verifies*. A person decides on anything doubtful.

## Contents
1. [Features](#features)
   - [Live website vs. running locally](#live-website-vs-running-locally)
2. [How it works](#how-it-works)
3. [Installation](#installation)
4. [Local AI with Ollama](#local-ai-with-ollama)
5. [Using the app](#using-the-app)
6. [The checks](#the-checks)
7. [Developer notes](#developer-notes)
8. [Limitations](#limitations)
9. [Interview questions](#interview-questions)

## Features
- Accepts PDF, PNG, JPG and JPEG, up to 5 pages
- Two backends: local Ollama, or a hosted OpenAI-compatible API
- Returns 12 invoice fields, an SEZ flag, unreadable fields and notes
- GSTIN, tax type and total checks with three outcomes: Pass, Fail, Couldn't Check
- Editable fields, with checks re-run on every change
- Correction log, CSV export and JSON export

## Live website vs. running locally

| Where you run it | Hosted Free Tier | Local Ollama |
|---|---|---|
| Live website | Works | **Does not work** |
| Your own computer | Works, with your own API key | Works |

**On the live website, choose Hosted Free Tier.** The website runs on a remote server that has no Ollama installed, and it cannot reach the Ollama on your computer. The uploaded invoice is sent to a third-party AI service, so do not upload confidential invoices.

**To try Local Ollama, clone the repository and run it on your own computer:**

```bash
git clone https://github.com/hkbit03/intelligent-gst-invoice-extraction-system.git
cd intelligent-gst-invoice-extraction-system
```

Then follow [Installation](#installation) and [Local AI with Ollama](#local-ai-with-ollama).

## How it works

![alt text](/images/architecture_flow.png)

### One extraction, step by step

![alt text](/images/extraction_sequence.png)

## Installation

Requirements: Python 3.10 or newer, [uv](https://docs.astral.sh/uv/) and, for local use, [Ollama](https://ollama.com/download).

Open a terminal in the project folder. If it already has a `pyproject.toml`:

```bash
uv sync
```

If it does not:

```bash
uv init
uv add streamlit python-dotenv pymupdf pillow requests pydantic
```

Create your settings file (PowerShell: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), then run:

```bash
uv run streamlit run app.py
```

Add `.env` and `discrepancies.jsonl` to `.gitignore`.

## Local AI with Ollama

Ollama runs the model on your own computer. The app talks to it over HTTP at `localhost:11434`, so invoices stay on your machine when this backend is selected.

![alt text](/images/ollama_setup.png)

1. Install Ollama and check it with `ollama --version`.
2. Download one model:

| Hardware (rough guide) | Command | Download |
|---|---|---|
| >=16 GB RAM | `ollama pull qwen2.5vl:7b` | about 6 GB |
| 8 GB RAM | `ollama pull qwen3.5:4b` | about 3.4 GB |

3. Confirm with `ollama list`.
4. Put the same model name in `OLLAMA_MODEL` in `.env`.
5. In the app, choose **Local Ollama** as the backend.

What `OllamaExtractor` sends:

| Setting | Value | Why |
|---|---|---|
| `stream` | `false` | Get one complete reply |
| `format` | JSON schema of `InvoiceData` | Constrain the reply's structure |
| `temperature` | `0` | Reduce variation between runs |
| `num_ctx` | `16384` | Room for the prompt and page images |
| timeout | 300 seconds | Local models can be slow |

### Troubleshooting

| Problem | What to try |
|---|---|
| `ollama` is not recognised | Reinstall, then open a new terminal |
| Could not get a response | Check Ollama is running, or use a smaller model |
| HTTP 404 from the backend | The model in `.env` is not downloaded |
| Invalid JSON with `qwen3.5` | Add `"think": False` beside `"stream": False` in `extractors.py` |

## Using the app
1. Upload an invoice and pick a backend.
2. Click **Extract & Verify**.
3. Compare the image with the fields. Edit anything wrong.
4. Read the check table.
5. If the status is NEEDS_REVIEW, tick **I checked this against the document**.
6. Download CSV or JSON.

**Save Corrections** logs the current values. **Flag as Unreadable** logs them and disables export.

## The checks

| Check | Rule |
|---|---|
| Supplier and buyer GSTIN | 15-character pattern, known state code, correct check digit |
| Tax type | Same state: CGST and SGST, equal within ₹1. Different state or SEZ: IGST |
| Totals | taxable + CGST + SGST + IGST + round off + other charges = grand total, within ₹1 |

A missing value gives **Couldn't Check**, never Pass.

### Tax type logic

![alt text](/images/tax_type_logic.png)

### When is an invoice AUTO_VERIFIED?
Only if **all** of these are true: every check passes, invoice number and date are present, there are no unreadable fields, and there are no model notes.

## Developer notes

### Files

| File | Job |
|---|---|
| `app.py` | Streamlit screen, editing, export buttons |
| `extractors.py` | Page rendering, prompt, two backends, parsing |
| `schemas.py` | `InvoiceData`, `Status`, `CheckResult` |
| `validators.py` | Rule-based checks and overall status |
| `storage.py` | JSON Lines log, CSV and JSON output |

![alt text](/images/module_dependencies.png)

### Data model

![alt text](/images/data_model.png)

### Design decisions
- **Rules instead of asking the model to verify.** The same input always gives the same result, and each failure has a reason.
- **Three outcomes.** "We don't know" is different from "it is wrong".
- **One adapter method.** Both backends have `extract_invoice(pages)`, so the app does not care which is used.
- **Strict schema.** `extra="forbid"` rejects unexpected keys. Unknown names inside `unreadable_fields` should be filtered in `parse`, because the schema only says they are strings.
- **Session state.** Streamlit re-runs the whole script on each interaction, so the result is kept in `st.session_state`.
- **File hash.** A SHA-256 prefix stops an old result appearing under a new file.
- **Prompt injection.** The prompt says invoice text is data. This lowers the risk but does not remove it.
- **CSV formula injection.** Text starting with `=`, `+`, `-` or `@` is prefixed with an apostrophe.

### GSTIN structure

| Characters | Meaning |
|---|---|
| 1–2 | State code (Kerala is 32) |
| 3–12 | PAN of the business |
| 13 | Registration number for that PAN in the state |
| 14 | Usually `Z` |
| 15 | Check digit |

For the check digit, each of the first 14 characters becomes a number from 0 to 35, multiplied alternately by 1 and 2. The quotient and remainder (by 36) of each product are added. The digit is `(36 - total % 36) % 36`.

## Limitations
- The checks cannot catch a wrong invoice number or date. Dates are not validated.
- GSTINs are not verified with the GST portal.
- No line items or HSN codes.
- Reverse charge invoices are not handled and may fail the totals check.
- Every page is sent as an image; embedded PDF text is not used.
- Money is stored as `float`. `Decimal` would be safer.
- Exports set `approved_by_user: true` even when the status was AUTO_VERIFIED and nobody ticked the box.
- The log holds invoice data in plain text. Saved corrections do not retrain the model.
- The hosted backend sends the invoice to a third party.
- No automated tests yet.