#!/usr/bin/env python3
"""
================================================================================
PDF-TO-CSV BRIDGE — Stage 2 of the "directory of PDFs" workflow
================================================================================

PURPOSE
  Takes the .txt sidecar files produced by tools/batch_ocr.py and turns them
  into a single CSV that clean_slate_triage.py can consume.

WHY THIS IS A SEPARATE SCRIPT
  Every police department's incident report form looks slightly different —
  different field labels, different layouts, different abbreviations. There is
  no universal parser. This script is a STARTING POINT with reasonable defaults
  that you'll likely need to adapt to your specific forms.

  The good news: the triage tool is designed to handle imperfect input. Even
  if the bridge script can't extract a clean offense field, dumping the whole
  OCR text into the description column lets the digital filter and LLM analyst
  classify the record correctly in most cases.

WHO THIS IS FOR
  IT staff who just ran tools/batch_ocr.py and now have a folder full of .txt
  sidecars. You want a CSV ready to feed into the triage tool.

USAGE — three modes

  1) Dry run — preview what the script will extract before writing anything:
       python tools\\pdf_to_csv.py --input ./ocr_output --output triage.csv --dry-run

  2) Look at the raw OCR text of one file (useful when the dry run shows blank
     fields and you need to figure out what your forms actually look like):
       python tools\\pdf_to_csv.py --preview ./ocr_output/some_file.txt

  3) Real run — write the CSV:
       python tools\\pdf_to_csv.py --input ./ocr_output --output triage.csv

CUSTOMIZING
  The FIELD_PATTERNS dictionary below is the only thing you should need to edit.
  Each field has a list of regex patterns; the first one that matches wins.
  If your forms use unusual labels, add a new regex to the appropriate list.

  When in doubt, run --preview on one of your sidecars to see what the OCR
  text actually looks like. That tells you what labels (if any) you can latch
  onto with regex.
================================================================================
"""

import argparse
import csv
import re
import sys
from pathlib import Path

# =============================================================================
#  CUSTOMIZE THIS SECTION FOR YOUR INCIDENT REPORT FORMS
# -----------------------------------------------------------------------------
#  Each field is matched against a list of regex patterns IN ORDER.
#  The first pattern that matches wins. The capture group "(...)" inside the
#  pattern is what gets extracted as the value.
#
#  HOW TO ADD A NEW PATTERN:
#    1. Run with --preview on one of your .txt sidecars to see the raw OCR text.
#    2. Find the label your form uses (e.g., "OFFENSE TYPE:", "Charge filed:").
#    3. Add a regex to the appropriate list below. Examples:
#         r"offense\s*type\s*[:\-]\s*(.+?)(?:\n|$)"
#         r"charge\s*filed\s*[:\-]\s*(.+?)(?:\n|$)"
#    4. Keep your new pattern toward the TOP of the list if it's the most
#       common label on your forms.
#
#  COMMON REGEX PIECES:
#    \s*       any whitespace (or none)
#    [:\-]     a colon or dash
#    (.+?)     one or more of anything, non-greedy (the capture group)
#    (?:\n|$)  end of line or end of file (do not capture)
# =============================================================================

FIELD_PATTERNS = {
    # ---- Case number / report number / incident number ---------------------
    "case_number": [
        r"case\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Z0-9\-\/]+)",
        r"incident\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Z0-9\-\/]+)",
        r"report\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Z0-9\-\/]+)",
        r"\b(?:cr|inc|rpt)\s*[#\-]?\s*([0-9\-]+)",
    ],

    # ---- Offense / charge --------------------------------------------------
    # NOTE: We grab everything from the label to end-of-line. OCR often splits
    # words across lines, so this is imperfect — but the triage tool has a full
    # text fallback. Worst case, "offense" is blank and the LLM reads the whole
    # description anyway.
    "offense": [
        r"offense\s*[:\-]\s*(.+?)(?:\n|$)",
        r"charge\s*[:\-]\s*(.+?)(?:\n|$)",
        r"violation\s*[:\-]\s*(.+?)(?:\n|$)",
        r"crime\s*[:\-]\s*(.+?)(?:\n|$)",
    ],

    # ---- Date of incident --------------------------------------------------
    # We try labeled patterns first, then fall back to "any date in the text"
    # as a last resort. The triage tool's time-bar logic is tolerant of bad
    # dates (treats unparseable as time-barred = safer default).
    "date": [
        r"date\s*of\s*(?:incident|offense|arrest|occurrence)\s*[:\-]?\s*"
            r"(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"incident\s*date\s*[:\-]?\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        r"date\s*[:\-]\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
        # Last resort: first MM/DD/YYYY-looking thing in the file
        r"\b(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})\b",
    ],
}

# CSV column names. These match the defaults in clean_slate_triage.py — if
# you've configured the triage tool with custom column names (--col-* flags),
# update this dict to match.
CSV_COLUMNS = ["file_name", "type", "case_number", "date", "offense", "offense_2", "description"]

# Default value for the "type" column. The triage tool only uses this column
# for human readability — it does not affect classification — so you can
# leave this as-is or set it to something more descriptive for your records.
DEFAULT_TYPE = "Incident Report"

# =============================================================================
#  END OF CUSTOMIZATION SECTION — you usually don't need to edit below here.
# =============================================================================


def first_match(text: str, patterns: list[str]) -> str:
    """Try each regex in order, return the first match's capture group, or ''."""
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            # Strip whitespace and trailing punctuation that often clings to
            # OCR'd labels (e.g., "PETIT LARCENY ." -> "PETIT LARCENY").
            return m.group(1).strip().rstrip(".,;:")
    return ""


def parse_sidecar(txt_path: Path) -> dict:
    """Read one .txt sidecar and return a dict matching CSV_COLUMNS."""
    # errors="replace" so we don't crash on the rare malformed UTF-8 byte
    text = txt_path.read_text(encoding="utf-8", errors="replace")

    # Collapse the OCR text into a single line for the description column.
    # The triage tool's regex patterns work on the full narrative regardless
    # of line breaks, so flattening it actually helps a little.
    description = " ".join(text.split())

    return {
        "file_name":   txt_path.stem,                             # PDF filename without .pdf
        "type":        DEFAULT_TYPE,
        "case_number": first_match(text, FIELD_PATTERNS["case_number"]),
        "date":        first_match(text, FIELD_PATTERNS["date"]),
        "offense":     first_match(text, FIELD_PATTERNS["offense"]),
        "offense_2":   "",                                        # rarely populated by OCR
        "description": description,
    }


def cmd_preview(path: Path) -> int:
    """Print the raw text of one sidecar so the operator can design new patterns."""
    if not path.is_file():
        print(f"\nERROR: File not found: {path}\n", file=sys.stderr)
        return 1
    print(f"\n{'='*70}")
    print(f"  RAW OCR TEXT FROM: {path}")
    print(f"{'='*70}\n")
    print(path.read_text(encoding="utf-8", errors="replace"))
    print(f"\n{'='*70}\n")
    return 0


def cmd_dry_run(sidecars: list[Path], n: int = 3) -> int:
    """Show parsed output for the first N files so the operator can sanity-check."""
    print(f"\nDRY RUN — showing parsed output for first {min(n, len(sidecars))} files.\n")
    print("If fields are blank that shouldn't be, edit FIELD_PATTERNS at the top of")
    print("this script. Use --preview to see the raw OCR text for any file.\n")

    for sc in sidecars[:n]:
        row = parse_sidecar(sc)
        print(f"  --- {sc.name} ---")
        for k, v in row.items():
            preview = (v[:80] + "...") if len(v) > 80 else v
            print(f"    {k:13}: {preview}")
        print()

    print(f"  Total sidecars found: {len(sidecars)}")
    print("  Re-run without --dry-run to write the CSV.\n")
    return 0


def cmd_real_run(sidecars: list[Path], output_path: Path) -> int:
    """Parse every sidecar and write the CSV."""
    rows = [parse_sidecar(sc) for sc in sidecars]

    # Quick sanity stats: how many records actually got each field populated?
    # If a field is blank in 90%+ of records, the operator's regex isn't matching.
    field_counts = {col: sum(1 for r in rows if r[col]) for col in CSV_COLUMNS}

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nWrote {len(rows):,} rows to {output_path}\n")
    print("  Field population rates:")
    for col in CSV_COLUMNS:
        pct = 100.0 * field_counts[col] / max(len(rows), 1)
        flag = "  <- low; consider tuning regex" if pct < 50 and col not in ("offense_2",) else ""
        print(f"    {col:13}: {field_counts[col]:>5} / {len(rows):<5} ({pct:5.1f}%){flag}")

    print(f"\nNext step: feed this CSV into the triage tool. Place it in your input")
    print(f"directory, then run:\n")
    print(f"  python clean_slate_triage.py\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert OCR text sidecars into a triage CSV.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--input",
                        help="Directory containing .txt sidecar files from batch_ocr.py")
    parser.add_argument("--output",
                        help="Path for the CSV file to write")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print parsed output for first 3 files; don't write CSV")
    parser.add_argument("--preview", metavar="FILE",
                        help="Print raw OCR text of one .txt file (to design new regex patterns)")
    args = parser.parse_args()

    # ------------------------------------------------------------------
    # --preview: a one-off file inspection. No --input/--output needed.
    # ------------------------------------------------------------------
    if args.preview:
        return cmd_preview(Path(args.preview))

    # All other modes require --input.
    if not args.input:
        parser.error("--input is required (or use --preview FILE)")

    input_dir = Path(args.input).resolve()
    if not input_dir.is_dir():
        sys.exit(f"\nERROR: Input directory not found: {input_dir}\n")

    sidecars = sorted(input_dir.glob("*.txt"))
    if not sidecars:
        sys.exit(
            f"\nERROR: No .txt sidecar files found in {input_dir}\n"
            f"       Did you run tools/batch_ocr.py first?\n"
        )

    print(f"\nFound {len(sidecars):,} sidecar files in {input_dir}")

    if args.dry_run:
        return cmd_dry_run(sidecars)

    if not args.output:
        sys.exit("\nERROR: --output is required (or use --dry-run / --preview)\n")

    return cmd_real_run(sidecars, Path(args.output).resolve())


if __name__ == "__main__":
    sys.exit(main())
