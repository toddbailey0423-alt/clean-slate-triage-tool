#!/usr/bin/env python3
"""
================================================================================
BATCH OCR — Stage 1 of the "directory of PDFs" workflow
================================================================================

PURPOSE
  Walk a directory of PDFs and, for each one, produce two outputs:

    1. A "searchable" PDF (the original pages with an invisible OCR text layer
       on top of them) — useful for staff who want to search the digitized
       archive directly.
    2. A plain-text "sidecar" file (.txt) containing just the OCR text. This
       is what the next stage (tools/pdf_to_csv.py) reads to build a CSV for
       the triage tool.

  This script is a thin wrapper around OCRmyPDF, which itself wraps Tesseract.
  We do not reimplement OCR — we just make the batch loop convenient and
  consistent with the rest of this project's "input dir / output dir" pattern.

WHO THIS IS FOR
  IT staff supporting a records division. You have a folder of scanned PDFs.
  You want plain text out the other end so it can be triaged.

PREREQUISITES
  These must be installed and on PATH before running this script:
    - Python 3.11+
    - Tesseract OCR
    - Ghostscript
    - OCRmyPDF              (pip install ocrmypdf)

  See docs/OCR_WORKFLOW.md for installer links and verify-it-worked commands.

USAGE
  Most common case (Windows PowerShell or cmd):
    python tools\\batch_ocr.py --input C:\\CleanSlate\\PDFs --output C:\\CleanSlate\\OCR_Output

  With image cleanup flags (recommended for poor-quality scans):
    python tools\\batch_ocr.py --input ./pdfs --output ./ocr_output --deskew --rotate-pages --clean

  Resume an interrupted run (skip files already done):
    python tools\\batch_ocr.py --input ./pdfs --output ./ocr_output --skip-existing

LIMITATIONS
  - One process at a time. For very large jobs (10,000+ PDFs), break the input
    folder into batches and run multiple instances in separate terminals.
  - Tesseract is not great at handwriting. If your scans are mostly handwritten,
    expect poor results and consider an LLM-based OCR (see OCR_WORKFLOW.md).
================================================================================
"""

import argparse
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Import OCRmyPDF up front so we can give a friendly error message if the
# user hasn't installed it yet. (This is the most common first-run failure.)
# ---------------------------------------------------------------------------
try:
    import ocrmypdf
except ImportError:
    sys.exit(
        "\nERROR: The 'ocrmypdf' package is not installed.\n"
        "       Run this command in PowerShell (or terminal) and try again:\n\n"
        "         pip install ocrmypdf\n\n"
        "       OCRmyPDF also requires Tesseract OCR and Ghostscript on your PATH.\n"
        "       See docs/OCR_WORKFLOW.md for installer links.\n"
    )


def parse_args() -> argparse.Namespace:
    """All flags here exist to be exposed in OCR_WORKFLOW.md as 'if X happens, add this flag.'"""
    p = argparse.ArgumentParser(
        description="Batch-OCR a directory of PDFs and emit text sidecars",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--input",  required=True,
                   help="Directory containing the input PDFs (no recursion)")
    p.add_argument("--output", required=True,
                   help="Directory for the searchable PDFs and .txt sidecars")
    p.add_argument("--language", default="eng",
                   help="Tesseract language code; default 'eng'. Multi-language e.g. 'eng+spa'.")
    p.add_argument("--jobs", type=int, default=2,
                   help="Threads used per PDF (default 2). Higher = faster but more RAM.")
    p.add_argument("--deskew", action="store_true",
                   help="Auto-straighten crooked scans before OCR (recommended for low-quality scans)")
    p.add_argument("--rotate-pages", action="store_true",
                   help="Auto-rotate pages that were scanned sideways or upside-down")
    p.add_argument("--clean", action="store_true",
                   help="Use unpaper to clean up page background before OCR")
    p.add_argument("--force-ocr", action="store_true",
                   help="Re-OCR even if the PDF already contains a text layer")
    p.add_argument("--skip-existing", action="store_true",
                   help="Skip PDFs whose output already exists (useful for resuming a run)")
    return p.parse_args()


def ocr_one_file(pdf_in: Path, pdf_out: Path, txt_out: Path, args) -> str:
    """
    OCR a single PDF. Returns one of: 'success', 'skipped', 'failed'.

    We swallow most exceptions and return a status string rather than raising,
    because in a 5,000-PDF batch job we do not want one corrupt input file to
    halt the whole run.
    """
    # Build the kwargs dict for the optional flags. The required input/output
    # paths are passed positionally below — OCRmyPDF 17.x dropped the
    # `input_file=` / `output_file=` keyword form that earlier versions used.
    kwargs = dict(
        sidecar=str(txt_out),
        language=args.language,
        deskew=args.deskew,
        rotate_pages=args.rotate_pages,
        clean=args.clean,
        progress_bar=False,        # too noisy in a batch run; we print our own progress
        jobs=args.jobs,
    )
    if args.force_ocr:
        kwargs["force_ocr"] = True
    else:
        # Default: pass through pages that already have text instead of failing.
        # This makes the script safe to re-run on a mixed folder.
        kwargs["skip_text"] = True

    try:
        ocrmypdf.ocr(str(pdf_in), str(pdf_out), **kwargs)
        return "success"
    except ocrmypdf.exceptions.PriorOcrFoundError:
        # Should be rare since we set skip_text=True, but possible on edge cases.
        print(f"      -> Already has OCR text layer (use --force-ocr to redo)")
        return "skipped"
    except ocrmypdf.exceptions.EncryptedPdfError:
        print(f"      -> PDF is password-protected; cannot OCR")
        return "failed"
    except ocrmypdf.exceptions.InputFileError as ex:
        print(f"      -> Input file problem: {ex}")
        return "failed"
    except Exception as ex:                                         # noqa: BLE001
        # Catch-all: log and continue. The next PDF in the batch deserves a chance.
        print(f"      -> FAILED: {type(ex).__name__}: {ex}")
        return "failed"


def main() -> int:
    args = parse_args()

    input_dir = Path(args.input).resolve()
    output_dir = Path(args.output).resolve()

    # ------------------------------------------------------------------
    # Validate paths up front. We want every error-out to happen BEFORE
    # we start a long-running batch, not 30 minutes in.
    # ------------------------------------------------------------------
    if not input_dir.is_dir():
        sys.exit(f"\nERROR: Input directory does not exist: {input_dir}\n")

    output_dir.mkdir(parents=True, exist_ok=True)

    pdfs = sorted(input_dir.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"\nERROR: No PDF files (*.pdf) found in {input_dir}\n")

    # ------------------------------------------------------------------
    # Run loop. We print one line per file with a [n/total] counter so
    # the operator can see progress and roughly estimate completion time.
    # ------------------------------------------------------------------
    print(f"\nFound {len(pdfs)} PDFs in {input_dir}")
    print(f"Writing searchable PDFs and .txt sidecars to {output_dir}\n")

    counts = {"success": 0, "failed": 0, "skipped": 0}
    sidecar_paths: list[Path] = []   # for the post-run "did we actually OCR anything?" audit

    for i, pdf in enumerate(pdfs, 1):
        out_pdf = output_dir / pdf.name
        out_txt = output_dir / (pdf.stem + ".txt")

        if args.skip_existing and out_pdf.exists() and out_txt.exists():
            print(f"  [{i:>5}/{len(pdfs)}] SKIP (already done): {pdf.name}")
            counts["skipped"] += 1
            sidecar_paths.append(out_txt)
            continue

        print(f"  [{i:>5}/{len(pdfs)}] OCR: {pdf.name}", flush=True)
        status = ocr_one_file(pdf, out_pdf, out_txt, args)
        counts[status] += 1
        if status == "success":
            sidecar_paths.append(out_txt)

    # ------------------------------------------------------------------
    # Post-run audit: count sidecars that came back empty or placeholder.
    # ------------------------------------------------------------------
    # OCRmyPDF will pass through pages that already have a text layer instead
    # of OCRing them, which is the right behavior for files that were OCRed
    # by a previous pass — but it also means born-digital PDFs (court e-filings,
    # anything not from a scanner) end up with sidecars containing only
    # "[OCR skipped on page(s) 1]" instead of real text. The user then runs
    # the bridge script and gets blank descriptions, and has no idea why.
    #
    # We detect this here and tell them to re-run with --force-ocr.
    # ------------------------------------------------------------------
    empty_or_placeholder = 0
    for txt_path in sidecar_paths:
        try:
            content = txt_path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        # "Real" sidecar text from a typical 1-page incident report runs at
        # least a few hundred chars. Anything under ~50 chars is almost
        # certainly an OCRmyPDF placeholder or an empty file.
        if len(content) < 50 or content.startswith("[OCR skipped"):
            empty_or_placeholder += 1

    print(
        f"\n{'='*60}\n"
        f"  Done. Succeeded: {counts['success']:>5}  "
        f"Failed: {counts['failed']:>5}  Skipped: {counts['skipped']:>5}\n"
        f"{'='*60}\n"
    )

    if empty_or_placeholder > 0 and not args.force_ocr:
        # This warning is the most important user-facing safeguard in this
        # script. Without it, born-digital PDFs silently produce useless
        # sidecars and the operator wastes hours debugging the bridge script.
        print(
            f"  ⚠  WARNING: {empty_or_placeholder} of {counts['success']} sidecar(s) came back\n"
            f"     empty or contain only the placeholder '[OCR skipped on page(s) ...]'.\n"
            f"\n"
            f"     This usually means your input PDFs already had a text layer\n"
            f"     (e.g., they were generated digitally rather than scanned), and\n"
            f"     OCRmyPDF passed them through without re-OCRing.\n"
            f"\n"
            f"     If you wanted real OCR text in the sidecars, re-run with the\n"
            f"     --force-ocr flag:\n"
            f"\n"
            f"         python tools/batch_ocr.py --input {args.input} --output {args.output} --force-ocr\n"
            f"\n"
            f"     If your PDFs already contain extractable text and you don't\n"
            f"     need OCR at all, consider using `pdftotext` from poppler-utils\n"
            f"     directly instead of this script.\n"
        )

    if counts["success"] > 0:
        print("Next step: convert the .txt sidecars into a triage CSV.\n")
        print(f"  python tools/pdf_to_csv.py --input \"{output_dir}\" --output triage_input.csv\n")

    return 1 if counts["failed"] > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
