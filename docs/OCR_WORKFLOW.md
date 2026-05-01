# OCR Workflow: From a Folder of PDFs to a Triage CSV

## Who this guide is for

You're an IT person supporting a records division. Someone handed you a folder of scanned PDFs — incident reports, arrest reports, microfilm scans — and asked you to feed them through the Clean Slate triage tool. There's no spreadsheet, no metadata, no nice CSV. Just PDFs.

This guide walks you from "folder of PDFs" to "CSV ready for the triage tool" in three stages. It's written assuming Windows, because that's what most LE shops run, with macOS and Linux notes where they differ.

## What you'll build

```
   folder of PDFs
        │
        │   STAGE 1:  tools/batch_ocr.py
        │   (uses OCRmyPDF + Tesseract)
        ▼
   folder of searchable PDFs + .txt sidecar files
        │
        │   STAGE 2:  tools/pdf_to_csv.py
        │   (parses sidecars into a CSV)
        ▼
   triage_input.csv
        │
        │   STAGE 3:  clean_slate_triage.py
        │   (the main tool — see README.md)
        ▼
   prioritized review queue
```

Each stage is its own script so you can run them independently, debug them independently, and re-run only the stage that failed.

---

## Part 1 — One-time setup (Windows)

You need four things installed: Python, Tesseract, Ghostscript, and OCRmyPDF. The first three are installers from official websites; the fourth is one `pip` command. Plan on 20–30 minutes for the full setup.

### 1.1 — Install Python 3.10 or higher

Go to **<https://www.python.org/downloads/windows/>** and download the latest "Windows installer (64-bit)".

When you run the installer, **check the box that says "Add python.exe to PATH"** at the bottom of the first screen. This is the single most common thing people forget; if you skip it, every command in this guide will fail with "python is not recognized."

> **Do not** install Python from the Microsoft Store. The Store version has unusual permission settings that break `pip install` for global packages. Use python.org.

**Verify.** Open a fresh PowerShell window (close any old ones — they have stale PATH) and run:

```powershell
python --version
```

You should see `Python 3.10.x` or higher. If you see "is not recognized," reboot and try again. If still broken, reinstall and double-check the PATH checkbox.

### 1.2 — Install Tesseract OCR

Tesseract is the actual OCR engine. The Windows distribution maintained by UB Mannheim is the de facto standard.

Go to **<https://github.com/UB-Mannheim/tesseract/wiki>** and download the latest 64-bit installer (file name starts with `tesseract-ocr-w64-setup-`).

During install:
- Accept the default install path (`C:\Program Files\Tesseract-OCR`).
- On the "Choose Components" screen, the default selection is fine for English. If you need other languages, expand "Additional language data" and check the ones you need.

After install, **add Tesseract to your PATH manually** (the installer doesn't always do this):

1. Press Win, type "environment variables," open "Edit the system environment variables."
2. Click "Environment Variables..." button.
3. Under "System variables," select `Path` and click "Edit..."
4. Click "New" and add: `C:\Program Files\Tesseract-OCR`
5. Click OK on all three windows.
6. **Close and reopen** your PowerShell window.

**Verify.**

```powershell
tesseract --version
```

You should see `tesseract 5.x.x` and a list of compiled features. If you see "is not recognized," your PATH change didn't take effect — close every PowerShell window and open a new one.

### 1.3 — Install Ghostscript

OCRmyPDF needs Ghostscript to manipulate PDF pages. Go to **<https://www.ghostscript.com/releases/gsdnld.html>** and download the AGPL release for Windows (64-bit).

Run the installer, accept defaults. The installer **does** add Ghostscript to PATH automatically.

**Verify.**

```powershell
gswin64c --version
```

You should see a version number like `10.x.x`.

### 1.4 — Install OCRmyPDF

This one is a single command. In PowerShell:

```powershell
pip install ocrmypdf
```

If pip prints a warning about being out of date, you can also run `python -m pip install --upgrade pip` first, but it's optional.

**Verify.**

```powershell
ocrmypdf --version
```

You should see a version number like `17.x.x`. If you see "is not recognized," your Python install didn't add Scripts/ to PATH; reinstall Python and check the PATH box.

### 1.5 — Install the Clean Slate triage tool's own dependencies

If you haven't already done this from the main README:

```powershell
cd C:\path\to\va-clean-slate-triage
pip install -r requirements.txt
```

That's it for setup. You should never have to do this part again.

### Setup on macOS

```bash
brew install python tesseract ghostscript
pip3 install ocrmypdf
pip3 install -r requirements.txt
```

### Setup on Linux (Ubuntu/Debian)

```bash
sudo apt update
sudo apt install python3 python3-pip tesseract-ocr ghostscript
pip3 install ocrmypdf
pip3 install -r requirements.txt
```

---

## Part 2 — Stage 1: OCR the PDFs

### 2.1 — Organize your folders

Create three folders. Use whatever paths fit your environment; these are just examples:

```powershell
mkdir C:\CleanSlate\01_PDFs
mkdir C:\CleanSlate\02_OCR_Output
mkdir C:\CleanSlate\03_Triage_Input
```

Drop all the PDFs you want to process into `01_PDFs`. The script does **not** recurse into subfolders, so if your PDFs are nested in subdirectories, either flatten them first or run the script multiple times pointed at each subfolder.

### 2.2 — Run a small test first

Before launching a 5,000-PDF batch overnight, run it against 3–5 PDFs. Copy a handful of PDFs into a temporary folder and OCR those first:

```powershell
cd C:\path\to\va-clean-slate-triage
python tools\batch_ocr.py --input C:\CleanSlate\test_pdfs --output C:\CleanSlate\test_ocr --deskew --rotate-pages
```

Expected output looks like:

```
Found 5 PDFs in C:\CleanSlate\test_pdfs
Writing searchable PDFs and .txt sidecars to C:\CleanSlate\test_ocr

  [    1/5] OCR: case_001.pdf
  [    2/5] OCR: case_002.pdf
  [    3/5] OCR: case_003.pdf
  [    4/5] OCR: case_004.pdf
  [    5/5] OCR: case_005.pdf

============================================================
  Done. Succeeded:     5  Failed:     0  Skipped:     0
============================================================
```

Open one of the `.txt` files in Notepad. Confirm the text is readable — not perfect, but legible. Words should be mostly recognizable. Numbers and dates should be roughly right.

If the text is total garbage (random punctuation, single letters, no recognizable words), see "Troubleshooting" below before doing the full run.

### 2.3 — Run the full batch

Once the test looks good:

```powershell
python tools\batch_ocr.py --input C:\CleanSlate\01_PDFs --output C:\CleanSlate\02_OCR_Output --deskew --rotate-pages
```

**How long will this take?** Roughly 1–3 seconds per page on modern CPUs, faster with more cores. A 5,000-PDF batch with average 3 pages per PDF works out to 4–13 hours. Plan to run it overnight for anything over a few thousand documents.

**Useful flags to know:**
- `--clean` — runs an image cleanup pass before OCR. Helps for noisy/dark scans, takes longer.
- `--language eng+spa` — for multi-language documents. Add language packs in Tesseract first.
- `--skip-existing` — resume an interrupted run without re-OCRing files already done.
- `--jobs 4` — use more threads per PDF. Default is 2; raise if you have a beefy machine.

### 2.4 — Verify the output

In `C:\CleanSlate\02_OCR_Output` you should now see, for each input PDF, two files:
- `case_001.pdf` — the searchable PDF (original + OCR text layer)
- `case_001.txt` — the plain-text sidecar that Stage 2 will read

Spot-check a few `.txt` files. If most of them look reasonable, you're good to move on.

---

## Part 3 — Stage 2: Convert sidecars to CSV

The bridge script (`tools/pdf_to_csv.py`) walks the OCR output folder, parses each `.txt` sidecar, and writes a single CSV that the triage tool can consume.

### 3.1 — Dry run (preview what the script extracts)

**Always do this first.** It shows you what the script is pulling out of the OCR text, before you commit to a full run.

```powershell
python tools\pdf_to_csv.py --input C:\CleanSlate\02_OCR_Output --output C:\CleanSlate\03_Triage_Input\triage.csv --dry-run
```

Output looks like:

```
Found 5 sidecar files in C:\CleanSlate\02_OCR_Output

DRY RUN — showing parsed output for first 3 files.

  --- case_001.txt ---
    file_name    : case_001
    type         : Incident Report
    case_number  : 1985-04827
    date         : 03/15/1985
    offense      : PETIT LARCENY
    offense_2    :
    description  : POLICE DEPARTMENT INCIDENT REPORT Case Number: 1985-04827...

  --- case_002.txt ---
    ...
```

### 3.2 — Decide if the dry run looks right

Three outcomes:

**(A) Most fields are populated.** You're good. Skip to step 3.4.

**(B) Some fields are blank, but the description is full.** The triage tool can still classify these — its LLM analyst reads the full description. You can either ship as-is and accept that classification will rely more heavily on the AI stage, or tune the regex patterns (step 3.3) for better results.

**(C) All fields are blank except `file_name` and `description`.** Your forms use different labels than the script's defaults. You need to tune the regex patterns (step 3.3) before running.

### 3.3 — Tune the regex patterns (only if needed)

First, look at one raw sidecar to see what labels your forms actually use:

```powershell
python tools\pdf_to_csv.py --preview C:\CleanSlate\02_OCR_Output\case_001.txt
```

This dumps the entire OCR text of one file to your terminal. Look for the label preceding the offense — it might be `OFFENSE TYPE:`, `Charge filed:`, `VIO:`, or something else specific to your department's form.

Open `tools\pdf_to_csv.py` in Notepad or VS Code. Near the top you'll see a `FIELD_PATTERNS` dictionary. Each field has a list of regex patterns; the first one that matches wins. Add a new pattern for your form's label.

For example, if your forms say `CHARGE FILED:`, add this to the `offense` list:

```python
"offense": [
    r"charge\s*filed\s*[:\-]\s*(.+?)(?:\n|$)",   # <- your new line
    r"offense\s*[:\-]\s*(.+?)(?:\n|$)",          # (existing patterns
    r"charge\s*[:\-]\s*(.+?)(?:\n|$)",           #  stay below)
    ...
],
```

Save the file. Re-run with `--dry-run` to confirm the new pattern is matching. Repeat until the dry run looks right.

You don't need to be a regex expert. Common pieces:

| You want to match... | Regex piece |
|---|---|
| Any whitespace (or none) | `\s*` |
| A colon or dash | `[:\-]` |
| The actual value (capture it) | `(.+?)` |
| End of line or end of file | `(?:\n|$)` |
| A date like 03/15/1985 | `(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})` |
| A case number like 1985-04827 or VA-12345 | `([A-Z0-9\-]+)` |

### 3.4 — Real run

Once the dry run looks good:

```powershell
python tools\pdf_to_csv.py --input C:\CleanSlate\02_OCR_Output --output C:\CleanSlate\03_Triage_Input\triage.csv
```

Output ends with field population stats — the percentage of records where each field was successfully extracted. Anything below 50% (other than `offense_2`, which is usually blank) gets flagged with a comment suggesting you tune the regex.

```
Wrote 5,234 rows to C:\CleanSlate\03_Triage_Input\triage.csv

  Field population rates:
    file_name    :  5234 / 5234  (100.0%)
    type         :  5234 / 5234  (100.0%)
    case_number  :  4982 / 5234  ( 95.2%)
    date         :  5104 / 5234  ( 97.5%)
    offense      :  4651 / 5234  ( 88.9%)
    offense_2    :     0 / 5234  (  0.0%)
    description  :  5234 / 5234  (100.0%)
```

---

## Part 4 — Stage 3: Run the triage tool

You now have a CSV that the main triage tool understands. From here, follow the main `README.md` — but the short version:

```powershell
# Place the CSV in the input dir the triage tool watches:
copy C:\CleanSlate\03_Triage_Input\triage.csv C:\CleanSlate\input\

# Make sure Ollama is running (see README for setup), then:
python clean_slate_triage.py
```

The triage tool will produce a Review CSV, an Errors CSV (if any AI calls timed out), and a Stats text file in its output directory.

---

## Troubleshooting

### "tesseract is not recognized as a command"
Tesseract isn't on your PATH. Go back to step 1.2 and verify you added `C:\Program Files\Tesseract-OCR` to the system PATH. Close every PowerShell window and open a fresh one.

### "ocrmypdf: error: Ghostscript is not installed or not on PATH"
Same problem, with Ghostscript. Reinstall Ghostscript and confirm `gswin64c --version` works in a fresh PowerShell window.

### OCR text looks like total garbage — random characters, no real words
Three common causes, in order of likelihood:

1. **Scan resolution is too low.** Tesseract needs at least 200 DPI; 300 DPI is much better. If your scans are 150 DPI or lower, OCR quality will be poor regardless of what flags you use. Re-scan if you can.
2. **The scans are upside-down or sideways.** Re-run with `--rotate-pages`.
3. **The pages are very crooked.** Re-run with `--deskew`.

If you've tried all three and the text is still garbage, the source documents are likely too degraded for traditional OCR. Options at that point:
- **olmOCR** (<https://olmocr.allenai.org/>) — LLM-based, much better on degraded scans and handwriting, but requires a GPU.
- **Commercial services** — ABBYY FineReader, Adobe Acrobat Pro, AWS Textract. These cost money but handle bad scans better. Vet for CJIS compliance before sending data.
- **Manual data entry for the worst documents.** Sometimes that's just the answer.

### A specific PDF fails with "PDF is password-protected"
The script logs it and moves on. Either get the password and decrypt those PDFs separately (`qpdf --decrypt --password=PASSWORD in.pdf out.pdf`), or set them aside for manual handling.

### Bridge script's dry run shows blank fields for everything
Your forms use different labels than the defaults. Use `--preview` on one sidecar to see what the OCR text looks like, then add patterns to `FIELD_PATTERNS`. See step 3.3.

### Bridge script's `description` field is empty
The OCR sidecar is empty. Check the corresponding `.pdf` file in the OCR output folder — it probably failed to OCR. Look at the original `.pdf` in your input folder; it may be blank, all-image-with-no-recognizable-text, or corrupt.

### "This is going to take 40 hours"
Expected for a large batch. Options:
1. Split the input folder into N smaller folders and run N instances of `batch_ocr.py` in separate PowerShell windows. Each instance saturates a couple of CPU cores.
2. Use `--skip-existing` so you can stop and resume between sessions.
3. Run on a beefier machine. OCR is CPU-bound; more cores = roughly linear speedup.

### "I want to run this on a server unattended"
The script is safe to run unattended. Schedule it via Task Scheduler (Windows) or cron (Linux). Use `--skip-existing` if the input folder might receive new files between runs. The exit code is non-zero if any files failed, so you can detect failures from a wrapper script.

---

## When this workflow won't work well

Be honest with yourself about your inputs before kicking off a multi-day batch:

- **Heavily handwritten reports.** Tesseract is built for typed text. Handwritten reports OCR poorly. The best traditional OCR can do is occasionally pick out typed labels and dates. For these, you need an LLM-based OCR (olmOCR) or manual data entry.
- **Multiple incident reports per PDF.** This script assumes one PDF = one record. If your PDFs each contain multiple reports stapled together, you'll need a custom splitting step before OCR. Talk to whoever knows the document structure.
- **Forms that vary year-to-year.** A 1968 incident report doesn't look like a 1995 one. The bridge script's regex patterns may need to be expanded to cover multiple form generations. Use `--preview` on samples from each era to see what's there.
- **Mixed-content PDFs (forms + photos + handwritten notes + typed pages).** OCR will only get the typed pages. The other content will produce noise in the description field. Usually OK for triage purposes — the LLM analyst is good at ignoring noise — but accuracy degrades.

If any of these match your situation, the answer is rarely "abandon the project" — it's "do a smaller pilot first to see how bad the degradation is, then decide." Run the workflow on 100–500 PDFs, look at the resulting tier distribution against your gut feel, and decide whether to scale up.
