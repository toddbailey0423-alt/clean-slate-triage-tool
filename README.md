# Clean Slate Records Triage Tool

> \*\*Designed against Virginia's Clean Slate Law. Adaptable to any of the other states with similar statutes.\*\*
> Free for non-commercial use to assist law enforcement and records-management staff with Clean Slate compliance.
> \*\*Author:\*\* Todd Bailey · `toddbailey0423@gmail.com` · MIT licensed.

\---

## What this is — and what it isn't

As of 2026, thirteen states plus the District of Columbia have passed Clean Slate laws — Pennsylvania, Utah, New Jersey, Michigan, Connecticut, Delaware, Virginia, Oklahoma, Colorado, California, DC, Minnesota, New York, and Illinois. Each requires agencies to identify which historical records are eligible for automatic sealing under their state's specific statute. For most departments, that means looking at decades of historical incident reports — tens of thousands of case files — and deciding which ones need attention now, which ones become eligible later, and which ones never qualify.



Doing that by hand is a non‑starter. A two‑person records office cannot read 40,000 case narratives in a reasonable timeframe.



**This tool is triage.** Think of it like the medics in M\*A\*S\*H sorting incoming wounded: nobody is treated by the triage nurse. The nurse just decides whose chart the surgeon picks up first. That is exactly the job this tool does for records — it sorts a giant pile of case files into a prioritized queue so that a qualified human can spend their time on the cases that actually need a human.

**A qualified records administrator (or attorney) is always the final authority on every record.** The tool does not seal anything. It does not make legal determinations. It does not even decide which records are or aren't eligible. All it does is point at the cases that should be looked at first.



> \*\*A note on scope.\*\* The tool was designed against Virginia's statute (Va. Code § 19.2‑392.5 et seq.) — that's the law it was originally built for and benchmarked on. The architecture is general (regex prefilter + LLM second-look + human-final-authority), but the specific waiting periods, statutory bar offense list, and prompt vocabulary are Virginia-specific. \*\*If you are adapting this for another state, see the \[Adapting to your state's Clean Slate law](#adapting-to-your-states-clean-slate-law) section below before running it on real data.\*\*



\---

## Why the signal-to-noise matters

In real-world deployments, the regex-based digital filter alone resolves roughly **90% of records** before the AI ever sees them. Most of what's in a historical records archive is administrative noise — alarm calls, found-property reports, civil disputes, suspicious-vehicle entries — none of which has anything to do with Clean Slate eligibility. The tool is *especially* good at filtering that noise out.



The remaining \~10% — genuinely ambiguous criminal records — are where the local LLM earns its keep. Those records get a second look from a small, fast, locally-hosted model that disambiguates based on the offense narrative.



When you point the tool at a sample of 250 representative records, you get something like this distribution:

|Tier|What it means|Typical share|
|-|-|-|
|Tier 1 — Auto-Sealable|Minor misdemeanor, wait period elapsed|\~40%|
|Tier 1 — Non-Conviction|Dismissed, acquitted, or nolle prosequi|\~12%|
|Tier 2 — Time-Barred|Eligible offense but wait period not yet elapsed|\~5%|
|Tier 2 — Ambiguous|Genuinely unclear, needs human eyes|\~8%|
|Tier 3 — Statutory Bar|DUI, violent felony, etc. — never sealable|\~10%|
|Tier 3 — Safety Override|Otherwise-clean offense with weapon/violence narrative|\~20%|
|Skip — Admin/Non-Criminal|Alarm, civil dispute, found property, etc.|\~30%|
|Skip — Incomplete/Unreadable|Empty or pure OCR garbage|\~5%|



**The numbers are illustrative.** Your archive's distribution will be different. But the shape — most of it noise, a small fraction needing real attention — holds across every department I've heard from.



\---

## How it works

The tool runs in two phases.

**Phase 1: Digital Filter.** A deterministic regex layer that matches against the offense field and the full narrative. Looks for explicit dismissals, statutory bar offenses, qualifying minor misdemeanors, and admin/non-criminal indicators. Resolves the bulk of the workload without spending any AI cycles. Fast — under one second for thousands of records.



**Phase 2: AI Analyst.** What's left after Phase 1 — the genuinely ambiguous criminal records, plus anything that didn't match a Phase 1 pattern — gets routed to a locally-hosted LLM via Ollama. The model is given the same eight tier labels, the same precedence rules, and a tightly-scoped JSON-only output format. Default model is `llama3.1:latest`; alternatives in the [Hardware](#hardware-requirements) section.



**Safety override** (applied to both phases). Any record whose narrative contains weapon, firearm, domestic, or violence keywords gets flagged as Tier 3 (Safety Override) — even if the charged offense alone would qualify for sealing. The reasoning: the charged offense doesn't always reflect what actually happened, and we'd rather over-flag for human review than miss a safety concern.



**Quarantine.** Malformed input rows (missing filename, empty rows, repeated header rows, etc.) are siphoned into a separate `QUARANTINE-\*.csv` and never reach Phase 1. If your input CSV is structurally wrong, you find out before the tool wastes time on it.



**Watchdog.** A background task tracks AI worker activity. If no record completes for thirty seconds, you get a warning in the log so you can investigate stuck workers.



The output is a Review CSV (the work queue), a Stats text file (counts by tier), and — if anything failed mid-run — an Errors CSV. Open the Review CSV in Excel, sort by tier, and start at the top. That's the deliverable.

\---

## 

## Hardware requirements

The tool runs on modest hardware. The two-phase architecture is specifically designed so the slow part (the AI) only sees the small fraction of records that genuinely need it.

**Minimum (CPU-only):**

* 8 GB RAM
* 4 CPU cores
* 20 GB free disk for the model
* Any 64-bit OS (Windows 10/11, macOS, Linux)

A CPU-only setup processes \~3-8 ambiguous records per second through Phase 2. For a 40,000-record archive with the typical 90/10 split, you're looking at roughly 10-20 minutes for Phase 2 work. Phase 1 is essentially instant either way.

**Recommended (with GPU):**

* NVIDIA GPU with 8+ GB VRAM (RTX 3060 or better)
* 16 GB system RAM

A modest GPU brings Phase 2 down to roughly 30-60 records per second on the same model. Worth it for very large batches; entirely optional for typical agency workloads.

**Tested models** (any will work, performance varies):

* `llama3.1:latest` — default; good balance of speed and quality
* `mistral-nemo:12b` — slightly better recall on ambiguous cases
* `llama3.2:3b` — fastest, runs comfortably on CPU only
* `qwen2.5:7b` — strong on mixed-text / non-English narratives



**Bottom line: a regular Windows desktop will run this just fine.** A GPU is helpful but not required. The tool was benchmarked against several small models running on modest hardware.



Setting up Ollama is straightforward on every major platform:

* **Windows:** download the native installer from `https://ollama.com/download/windows` and run it. No Docker required — Ollama runs as a regular Windows app, including NVIDIA and AMD GPU support. The installer adds `ollama` to your PATH and starts the server in the background. Verify with `ollama --version` in PowerShell.
* **macOS:** download the installer from `https://ollama.com/download/mac`, or `brew install ollama`.
* **Linux:** `curl -fsSL https://ollama.com/install.sh | sh`.



After install, pull a model and you're ready:

```
ollama pull llama3.1:latest
```

The Ollama API is served on `http://localhost:11434` by default — that's what this tool expects. If you've changed the host or port, set `--ollama-url` accordingly.



\---

## Privacy and data handling

**No data ever leaves your machine.** Phase 1 runs entirely in Python. Phase 2 calls a localhost (or LAN-local) Ollama endpoint. There are no outbound cloud calls, no telemetry, no analytics. The only network traffic is between this script and your own Ollama instance. This is by design — agencies running this tool will be processing records subject to CJIS, state confidentiality rules, and various retention statutes, and keeping the model local is non-negotiable for most LE deployments.



\---

## Before you begin — Prerequisites

> \*\*If this is your first time installing Python or running a Python script, you're in the right place.\*\* This section walks through it. You don't need any prior coding experience. Twenty minutes of careful setup buys you a tool that will save weeks of manual record review — that math is worth the up-front effort, and you've got this.

You need three things on your machine before the Quick Start will work: **Python 3.10 or newer**, **pip** (it ships with Python), and **Ollama** (covered up in the [Hardware](#hardware-requirements) section). That's it. Tesseract and Ghostscript are only needed if you also want the optional PDF→CSV pre-processing workflow — see [`docs/OCR\_WORKFLOW.md`](docs/OCR_WORKFLOW.md) for that.

### 

### Installing Python

**Windows.** Download the latest 64-bit installer from `https://www.python.org/downloads/windows/`. **Do not use the Microsoft Store version** — its permission settings break `pip` for global packages. When you run the installer, **check the box that says "Add python.exe to PATH"** at the bottom of the first screen. This is the single most common thing people forget; if you skip it, every command in the Quick Start will fail with "python is not recognized." After install, close any open PowerShell windows and open a fresh one — PATH changes don't apply to terminals that were already open.

Verify by running this in PowerShell:

```powershell
python --version
```

You should see `Python 3.10.x` or higher.

**macOS.** Open Terminal and run:

```bash
brew install python
```

If you don't have Homebrew yet, install it first from `https://brew.sh`. Alternatively, download the installer directly from `https://www.python.org/downloads/macos/`.

Verify:

```bash
python3 --version
```

**Linux (Ubuntu / Debian).** Most modern Linux distributions ship Python 3 already. You'll typically need to also install the venv module separately:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip
```

Other distributions (Fedora, Arch, etc.) have similar packages — check your distribution's docs. Verify:

```bash
python3 --version
```



### What to do if you get stuck

The single most common issue across all platforms is the PATH variable not being set correctly after install. Symptoms: typing `python` (or `python3`) gives you "command not found" or "is not recognized." The fix is almost always: close every terminal window, open a fresh one, and try again. If that doesn't work, reinstall and double-check the "Add to PATH" option during install.



The second most common issue is on Linux: `python3 -m venv .venv` failing with a message about `python3-venv` not being installed. The fix is the `sudo apt install python3-venv` line above.

If you're truly stuck, please open an issue in the GitHub repository — chances are someone else hit the same wall and we can document it for the next person. **You're not failing; setup gotchas are real, and every one we surface makes the project better for the next adopter. Claude is your friend.**

\---

## 

## Quick start

The tool runs the same way on Linux, macOS, and Windows. Pick the block for your platform and copy the whole thing.

### 

### Linux / macOS (bash)

```bash
# 1. Set up a Python virtual environment.
#    On modern Linux (Ubuntu 24+, Debian 12+, etc.), pip will refuse to install
#    system-wide due to PEP 668 — a venv is the right pattern there anyway.
python3 -m venv .venv
source .venv/bin/activate

# 2. Install Python deps
pip install -r requirements.txt

# 3. Make sure Ollama is running and has a model pulled
ollama pull llama3.1:latest
ollama serve   # only needed if it isn't already running

# 4. Stage the sample data and run
mkdir -p input output processed
cp sample\_data/synthetic\_test\_data.csv input/
python clean\_slate\_triage.py
```

### 

### Windows (PowerShell)

```powershell
# 1. Set up a Python virtual environment.
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1

# 2. Install Python deps
pip install -r requirements.txt

# 3. Make sure Ollama is running and has a model pulled
#    (Install Ollama from https://ollama.com/download/windows first if you haven't.
#     The installer starts the Ollama service automatically — `ollama serve` is
#     usually unnecessary on Windows.)
ollama pull llama3.1:latest

# 4. Stage the sample data and run
New-Item -ItemType Directory -Force input, output, processed | Out-Null
Copy-Item sample\_data\\synthetic\_test\_data.csv input\\
python clean\_slate\_triage.py
```

> \*\*Heads up on the venv:\*\* every new terminal session needs the activate command first. If your prompt doesn't show the `(.venv)` prefix, the venv isn't active and the script will fail with `ModuleNotFoundError: No module named 'aiohttp'`. On PowerShell, if `Activate.ps1` errors with "running scripts is disabled," run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once and re-try.

The included `sample\_data/synthetic\_test\_data.csv` is a 250-row fictional dataset — Stephen King characters in a Portland, Maine setting — that exercises every classification tier including OCR-corrupted records and explicit non-convictions. It works out of the box once you've copied it into `./input/` per Step 4 above.

Output files appear in `./output/`:

* `Review-<basename>-<timestamp>.csv` — the main work queue (open in Excel)
* `ERRORS-<basename>-<timestamp>.csv` — only if the AI timed out on something
* `QUARANTINE-<basename>-<timestamp>.csv` — only if there were malformed input rows
* `Results-Stats-<basename>-<timestamp>.txt` — plain-text summary
* `CleanSlate-Debug-<timestamp>.log` — verbose run log

The processed input CSV gets moved to `./processed/` so it isn't re-run.

\---

## 

## Don't have a CSV? Start from a folder of PDFs

The triage tool itself takes a CSV. But if all you have is a directory of scanned PDFs (archived incident reports, legacy case files, anything without a metadata spreadsheet), there's a two-stage pre-processing workflow in `tools/` that gets you from PDFs to a triage-ready CSV:

```
   folder of PDFs
        │
        │   tools/batch\_ocr.py     ← OCR each PDF (uses OCRmyPDF + Tesseract)
        ▼
   searchable PDFs + .txt sidecar files
        │
        │   tools/pdf\_to\_csv.py    ← parse sidecars into a CSV
        ▼
   triage\_input.csv  →  feed into clean\_slate\_triage.py
```

Both helpers are designed to be runnable by IT staff who aren't full-time developers — Windows-friendly, single-command invocations, dry-run modes for sanity-checking before committing to a long batch.

Full step-by-step setup and run instructions, including installer links for Tesseract and Ghostscript, are in [**`docs/OCR\_WORKFLOW.md`**](docs/OCR_WORKFLOW.md). One-time additional dependencies:

```bash
pip install -r requirements-ocr.txt    # adds the OCRmyPDF Python package
# Plus Tesseract OCR and Ghostscript (system installers — see OCR\_WORKFLOW.md)
```

A few honest caveats about this pre-processing workflow:

* **The bridge script is a starting point, not a finished product.** Every department's incident report form looks slightly different, and there is no universal way to tell the bridge script which line of OCR text is the "offense" vs. the "narrative." The script ships with reasonable defaults and a `--dry-run` mode that shows you what it's extracting from your data; if the defaults don't fit your forms, you'll edit a small regex dictionary at the top of `tools/pdf\_to\_csv.py`. Plan on 30–60 minutes of tuning the first time. Subsequent runs against the same form layout reuse the patterns you've already written.
* **OCR quality is your floor.** If your scans are low-resolution or the source pages are badly degraded, the OCR text will be poor and downstream classification accuracy will follow. The OCR\_WORKFLOW guide covers what to do about this — `--deskew`, `--rotate-pages`, and `--clean` flags help; for severely degraded scans, an LLM-based OCR like olmOCR or commercial alternatives may be worth the spend.
* **Born-digital PDFs need `--force-ocr`.** OCRmyPDF detects existing text layers and passes those pages through without OCRing them — which is correct for already-OCRed scans but produces empty `\[OCR skipped on page(s) 1]` sidecars for born-digital PDFs (court e-filings, recent reports). The `batch\_ocr.py` script will detect this and warn you with explicit instructions. Re-run with `--force-ocr` to get real text in the sidecars, OR — if your PDFs already have extractable text and you don't actually need OCR — use `pdftotext` from poppler-utils directly to skip OCR entirely.
* **Even with imperfect field extraction, the triage tool still works.** The bridge script always populates the `description` column with the full OCR text, which means even when offense/case-number extraction fails, the LLM analyst has the full narrative to work with. You should still tune the regex for accuracy, but a sloppy bridge stage doesn't break the pipeline — it just shifts more work onto the AI stage.

\---

## 

## Mapping your RMS columns

The script's defaults match the columns in `sample\_data/synthetic\_test\_data.csv`:

```
file\_name, case\_number, offense, offense\_2, date, description
```

If your RMS exports under different column names (some common formats use names like `Filename`, `Cases - CaseNumber`, `Cases - InvolvementType1`, `Officers - Remarks`, etc.), pass the mapping on the command line. The example below puts each flag on its own line for readability — use `\\` (Linux/macOS) or ``` (PowerShell backtick) for the line continuations, or just put it all on one line:

```bash
python clean\_slate\_triage.py \\
    --col-filename "Filename" \\
    --col-case-num "Cases - CaseNumber" \\
    --col-off1     "Cases - InvolvementType1" \\
    --col-off2     "Cases - InvolvementType2" \\
    --col-date     "Cases - Date" \\
    --col-remarks  "Officers - Remarks"
```

You can also set these via environment variables (`CSL\_COL\_FILENAME`, etc.) if you'd rather not pass them on every invocation.

\---

## 

## Building a dashboard

The Review CSV is structured to feed any standard BI tool. Open it in Excel and pivot on the `reasoning` column for a quick tier breakdown. For something more durable, the same CSV feeds Power BI, Tableau, or Looker without modification.

If you want a reference Power BI dashboard, the original deployment used one with four panels: tier counts, tier percentages, records-by-method (Digital Filter vs. AI Analyst vs. Error-Fallback), and a date histogram. Nothing exotic — straightforward bar charts and donuts off the Review CSV. The Stats text file gives you the same numbers in case you'd rather not stand up a dashboard at all.

\---

## 

## Adapting to your state's Clean Slate law

The architecture is general — regex prefilter, LLM second-look, human-final-authority — and works equally well for any state with a Clean Slate-style automatic record sealing law. The *parameters* are Virginia-specific. This section maps every Virginia-specific knob to where it lives in the code, so a records administrator working with their state's counsel can systematically retune the tool for any of the other Clean Slate jurisdictions.

**Read this entire section before adapting the tool for use in another state. None of these knobs has a "right" value the maintainer can ship — every one is a legal/policy question for your state's records and legal staff to answer.**

### 

### What's portable across all states (don't change)

The structural design carries over directly. You don't need to change any of this:

* The two-phase architecture (deterministic regex prefilter + local-LLM analyst).
* The eight tier labels (Tier 1 High Priority Auto-Sealable, Tier 1 High Priority Non-Conviction, Tier 2 Medium Priority Ambiguous, Tier 2 Medium Priority Time-Barred, Tier 3 Low Priority Statutory Bar, Tier 3 Low Priority Safety Override, Skip Admin/Non-Criminal, Skip Incomplete/Unreadable). These are concept-level categories that exist in every Clean Slate statute, even if the specific qualifying offenses differ.
* The precedence rules (dismissal beats statutory bar beats auto-seal beats admin beats ambiguous, with safety override as a final pass on top).
* The quarantine logic, the AI worker pool, the watchdog, the time-bar approximation strategy (incident date as proxy), the OCR pre-processing helpers in `tools/`, the privacy posture (CJIS-friendly, fully local).
* The `digital\_filter`, `apply\_safety\_override`, and `check\_time\_bar` function signatures and behavior.

### 

### What's Virginia-specific (must change for other states)

Five things are tuned to Virginia's statute. Each lives in `clean\_slate\_triage.py`. All of them are clearly labeled in the source.

#### 

#### 1\. Waiting periods — `check\_time\_bar()`

```python
threshold = 10 if re.search(r"\\bgrand\\b|\\bfelony\\b", offense\_combined, re.IGNORECASE) else 7
```

Virginia uses 7 years for qualifying misdemeanors and 10 years for felonies. Other states are very different — for example (as of publishing):

|State|Misdemeanor wait|Felony wait|
|-|-:|-:|
|Pennsylvania|7 years (10 for some)|Limited felony coverage|
|Utah|5–7 years (varies by class)|7 years|
|Michigan|7 years|10 years|
|Connecticut|7 years|10 years|
|New York|3 years|8 years|
|Minnesota|2 years|3–5 years|
|Colorado|7 years (4 for civil infractions)|10 years|
|Oklahoma|5 years|10 years (some)|
|Illinois|3 years|3 years|

These figures are illustrative and **not legal advice**. Confirm against your state's statute and any rules promulgated by your state's records authority before changing the threshold. The values above are summaries from advocacy and compliance trackers as of early 2026; statutes evolve.



#### 2\. Statutory bar offenses — `RE\_BAR`

The list of offenses that are *permanently* excluded from automatic sealing varies dramatically by state. Virginia's bar list (currently in the regex) covers DUI/DWI, domestic violence, assault \& battery, robbery, murder, rape \& sexual offenses, burglary, grand larceny, credit card fraud, embezzlement, identity theft, reckless driving, and strangulation.

Almost every state will exclude violent felonies, sex offenses, and offenses requiring registration. Beyond that core, the lists differ — some states bar all DUIs, others allow DUI sealing after a longer wait; some bar all domestic offenses, others only bar specific ones; firearms-involved offenses are usually but not always barred.

To adapt: pull your state's statutory bar list (the records administrator or counsel will know where to find it), and rewrite the alternation in `RE\_BAR` accordingly. The OCR-tolerance tricks in the existing patterns (e.g., `\[i1]` to match either "i" or a misread "1", `\[s5]` for "s" or "5") are worth preserving — they help with degraded scans regardless of state.

#### 

#### 3\. Auto-sealable misdemeanor list — `RE\_AUTO`

The mirror of the bar list: which minor misdemeanors qualify for automatic sealing in your state. Virginia includes petty larceny, marijuana possession, simple trespassing, shoplifting, destruction of property, vandalism, disorderly conduct, underage drinking, false ID, drunk in public, bad checks, littering, and simple assault (when not domestic). Other states have meaningfully different lists. Check your statute, replace the alternation.

#### 

#### 4\. Safety override keywords — `RE\_SAFETY\_OVERRIDE`

This is the most conservative layer. It looks for words anywhere in the narrative — not just in the offense field — that signal the case may have a safety concern that *should* override an otherwise clean auto-seal classification (e.g., a "disorderly conduct" charge whose narrative mentions a firearm, or a simple assault whose narrative describes a domestic disturbance).



The current keyword list is reasonable across all 13 Clean Slate states because the underlying concern (don't auto-seal something with a violent or weapons context, even if the charged offense alone would qualify) is universal. You probably won't need to change this. If you do, err on the side of more keywords, not fewer — the cost of a false positive (a record getting human review when it didn't strictly need it) is much lower than the cost of a false negative (a record getting auto-sealed despite a safety concern in the narrative).

#### 

#### 5\. AI system prompt — `AI\_SYSTEM\_PROMPT`

The prompt currently references Virginia-specific bar offenses inline. When adapting, update the statutory bar list inside the prompt to match your state. The LLM uses both this list and the regex; keep them consistent or you'll see classifications drift.

Don't change the eight tier labels in the prompt — they're the contract between the LLM output and the rest of the pipeline.

### 

### How to actually do this — recommended workflow

1. **Get your state's statute open in another tab.** You'll need it for the waiting periods and the bar list.
2. **Sit down with whoever in your records office or your state's records authority understands the statute.** This is not a job for an IT person working alone. The classification logic encodes legal judgments that need a non-IT signoff.
3. **Make a copy of `clean\_slate\_triage.py` and the synthetic test data.** You'll want to be able to A/B compare against the unmodified Virginia version while you're tuning.
4. **Update the five things above in this order:** waiting periods, statutory bar regex, auto-seal regex, prompt header, prompt bar list.
5. **Build your own synthetic test cases.** The included `sample\_data/synthetic\_test\_data.csv` is Virginia-flavored. Construct 50–100 fake records that exercise your state's specific bars and qualifiers (one for each major qualifying misdemeanor, one for each major bar, a handful of dismissals, a handful of admin records, a handful of edge cases). Run the script against them and confirm the classifications match what your records administrator says they should be.
6. **Add tests to `tests/test\_filter.py`** that cover your state's specific cases. The existing tests will break when you change the regex — that's expected and good. Update them to reflect your state's offenses.
7. **Update `DISCLAIMER.md`** to reference your state's statute citation instead of Va. Code § 19.2‑392.5.
8. **Pilot on a small real sample (200–500 records) before any large batch.** Compare the tier distribution against your records team's gut feel for what the right answer should be. If something looks off, don't proceed — debug first.
9. **Have your state's counsel or records authority sign off on the configuration before any production run.** This is the most important step. The tool is triage, not legal determination, but it shapes which records get human attention first — that's a meaningful enough decision to deserve a non-IT review.

### 

### A note on contributing state-specific configurations back

If you adapt this for your state and end up with a tested, reasonable configuration, please consider sharing your `RE\_BAR`, `RE\_AUTO`, prompt, and waiting-period values back via a pull request. Other states' records offices will benefit from not having to start from scratch. There's no expectation that you do — the MIT license doesn't require it — but it's the kind of thing that compounds across the community.

\---

## 

## Tuning

Most users won't need to touch this. The defaults are sensible. But if you do:

|Flag|Default|When to change|
|-|-|-|
|`--ai-workers`|8|Fewer if your machine is small; more if you have a big GPU.|
|`--num-ctx`|4096|Raise to 8192+ if you have very long narratives and a model that supports it.|
|`--timeout-sec`|300|Raise if the AI is slow on your hardware; lower for impatience.|
|`--max-retries`|2|More retries = better success rate, longer runs on flaky setups.|
|`--max-char-count`|15000|Records longer than this get truncated and flagged.|
|`--model`|`llama3.1:latest`|Any Ollama-pulled model name.|

Environment variables work too — anything settable by flag is also settable via `CSL\_\*` env vars (e.g., `CSL\_AI\_WORKERS=4`). Useful for systemd unit files or scheduled runs.

\---

## 

## Running the tests

```bash
python -m unittest discover -s tests -v
```

The tests don't require Ollama — they exercise the deterministic Phase-1 logic, the safety override, the time-bar math, and the row validation. There's also one smoke test that runs Phase 1 against the included sample CSV and checks the broad classification distribution stays within expected ranges.

\---

## 

## Limitations and known gotchas

* **Time-bar math is approximate.** Virginia's statute (Va. Code § 19.2‑392.12) defines the waiting period from the date of conviction and sentence completion. Most historical records contain only the incident date. The script uses incident date as a proxy — see [DISCLAIMER.md](DISCLAIMER.md) for the direction-of-error analysis. Other states' waiting periods differ; see the [Adapting to your state's Clean Slate law](#adapting-to-your-states-clean-slate-law) section.
* **The regex patterns and prompt are tuned to Virginia.** Use in any of the other 12 Clean Slate states (Pennsylvania, Utah, New Jersey, Michigan, Connecticut, Delaware, Oklahoma, Colorado, California, DC, Minnesota, New York, Illinois) requires retuning. See the [Adapting to your state's Clean Slate law](#adapting-to-your-states-clean-slate-law) section for the full list of changes needed.
* **The LLM is non-deterministic by design.** With temperature=0 and a fixed prompt, runs are very reproducible, but model-version drift is real. If you upgrade your local model, re-run the test suite and re-validate against a known sample before processing new data.
* **The tool is U.S. English only.** Spanish-language narratives, mixed-language records, and non-Latin scripts are not currently handled.

\---

## 

## License

MIT — see [LICENSE](LICENSE). Released freely for non-commercial use to help LE and records-management staff with Clean Slate compliance work. See [DISCLAIMER.md](DISCLAIMER.md) for the legal-use disclaimer.

\---

## 

## Contributing

Issues and PRs welcome. Particularly useful contributions:

* Additional regex patterns for jurisdiction-specific offense vocabulary
* Bench results for additional Ollama-supported models
* Sample dashboard templates (Power BI, Excel, Tableau)
* Edge-case OCR corruption examples that fool the current filters
* State-specific configurations (see [Adapting to your state's Clean Slate law](#adapting-to-your-states-clean-slate-law))

If you have a real-world deployment story — anonymized — I'd love to hear about it. Drop a note via the email at the top of this file.

