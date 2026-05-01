#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
  Clean Slate Records Triage Tool
  (Designed against Virginia's Clean Slate Law — adaptable to other states)
================================================================================

  A two-phase pre-screening tool that sorts historical police-records CSV
  exports into a prioritized work queue for staff who must decide which files
  are subject to a state's Clean Slate Law sealing requirements.

  As of 2026, thirteen states plus DC (Pennsylvania, Utah, New Jersey,
  Michigan, Connecticut, Delaware, Virginia, Oklahoma, Colorado, California,
  DC, Minnesota, New York, Illinois) have passed Clean Slate laws. This tool
  was originally built and benchmarked against Virginia's statute
  (Va. Code § 19.2-392.5 et seq.), but the architecture is general. The
  Virginia-specific knobs — waiting periods, statutory bar offense list, and
  prompt vocabulary — are clearly labeled in this file and meant to be
  retuned for any of the other Clean Slate jurisdictions.

  ===> ADAPTING TO ANOTHER STATE: read the "Adapting to your state's Clean
       Slate law" section in README.md before changing anything. It maps each
       Virginia-specific knob to its location in this file, lists the things
       that DO NOT need to change, and gives a recommended workflow for
       working with your state's records office and counsel to retune
       responsibly. None of this is a job for an IT person working alone.

  This is a TRIAGE TOOL ONLY. It does not make legal determinations.

  Think of it the way the medics in MASH thought about triage during a mass
  casualty: you are not deciding who lives or dies, you are deciding whose
  chart a qualified human looks at first. The records that clearly belong at
  the top of the pile rise to the top. The records that clearly belong at the
  bottom drop to the bottom. The records that genuinely need a human's eyes
  get flagged and set aside for one. Nothing is auto-sealed. Nothing is
  auto-discarded. A trained records administrator (or attorney) is always the
  final authority on every record.

  In real-world deployments, the digital filter alone resolves roughly 90% of
  records — most of which are clearly administrative noise (alarm calls, found
  property, civil disputes) or clear statutory bars (DUI, robbery, etc). The
  remaining 8–12% — genuinely ambiguous criminal records — get routed to a
  small, locally-hosted LLM for a second look. That signal-to-noise ratio is
  what makes the tool useful: it lets a human spend their time on records that
  actually need a human, instead of clicking through thousands of "noise
  complaint" entries.

--------------------------------------------------------------------------------
  AUTHOR / LICENSE
--------------------------------------------------------------------------------
  Author:   Todd Bailey  <toddbailey0423@gmail.com>
  License:  MIT (see LICENSE)
  Status:   Released freely for non-commercial use to assist law enforcement
            agencies and records-management staff with Clean Slate compliance.

  This software is provided "as is", without warranty of any kind. See the
  DISCLAIMER.md and LICENSE files in this repository for full terms.

--------------------------------------------------------------------------------
  HOW IT WORKS — TWO-PHASE TRIAGE
--------------------------------------------------------------------------------

  Phase 0 — Quarantine
      Rows that are completely empty or that lack a usable filename are
      separated into a quarantine CSV before any classification happens. This
      catches malformed CSV exports early so you don't waste LLM cycles on
      garbage rows.

  Phase 1 — Digital Filter (regex-based, fast, deterministic)
      Each record's offense fields and narrative are run through a series of
      regex patterns that detect the easy cases:

        - Empty / unreadable                 -> Skip: Incomplete/Unreadable
        - Administrative incidents            -> Skip: Admin/Non-Criminal
        - Explicit dismissal / acquittal     -> Tier 1: Non-Conviction
        - Statutory-bar offenses (DUI etc.)  -> Tier 3: Statutory Bar
        - Auto-sealable misdemeanors         -> Tier 1: Auto-Sealable
                                                 (or Tier 2: Time-Barred if the
                                                  waiting period is not yet met)

      Records that match no rule fall through to Phase 2.

  Phase 2 — AI Analyst (local LLM via Ollama)
      Records that the digital filter could not classify get routed, in
      parallel, to a locally-hosted LLM (default: llama3.1:latest via Ollama).
      The LLM is given a strict, JSON-only prompt and must return one of the
      same eight category labels. No record ever leaves the local machine.

  Final safety net:
      Whatever a record's classification — regex or AI — a final regex pass
      checks for keywords associated with violence, weapons, or domestic
      incidents. If any are found, the record is reclassified to
      "Tier 3: Safety Override" regardless of what the underlying offense
      type would otherwise indicate. This is intentionally conservative:
      a record charged as "disorderly conduct" but containing the word
      "firearm" in the narrative gets bumped to Safety Override.

--------------------------------------------------------------------------------
  OUTPUT FILES (per input CSV)
--------------------------------------------------------------------------------

  Review-<basename>-<timestamp>.csv
      The main deliverable. One row per cleanly-classified input record,
      with two new columns: `reasoning` (the category label) and `method`
      (whether the call came from the digital filter or the AI analyst).
      This file feeds your dashboard / work queue.

  ERRORS-<basename>-<timestamp>.csv
      Records that timed out or failed parsing on the AI side, with a
      fallback "Tier 2: Medium Priority (AI Timeout)" classification. These
      should be reviewed manually — typically there are very few of them.

  QUARANTINE-<basename>-<timestamp>.csv
      Rows that were rejected before classification (empty, header-row
      duplicates, missing filename, etc.). If this file is large, your input
      CSV has structural problems that should be fixed upstream.

  Results-Stats-<basename>-<timestamp>.txt
      Plain-text summary of the run: total rows, quarantine count, duration,
      and a breakdown of records by tier.

  CleanSlate-Debug-<timestamp>.log
      Verbose run log (worker activity, retries, warnings). One per run,
      shared across all CSV files processed in that run.

--------------------------------------------------------------------------------
  HARDWARE / RUNTIME REQUIREMENTS
--------------------------------------------------------------------------------

  This tool has been tested with several small, locally-hosted LLMs. It does
  not require a GPU. A modern CPU with enough RAM is sufficient — though a
  GPU dramatically speeds up Phase 2.

  Minimum (CPU-only, Docker Desktop on Windows):
      - 16 GB RAM (32 GB recommended for the 8B-parameter models)
      - 8+ CPU cores
      - 30 GB free disk for the model weights and Docker image
      - Docker Desktop with the Ollama container, OR Ollama installed
        natively. Ollama is available for Windows, macOS, and Linux.

  Recommended (GPU-accelerated):
      - Any CUDA-capable NVIDIA GPU with 8+ GB VRAM, or
      - Apple Silicon (M-series) which Ollama uses natively, or
      - AMD GPU with ROCm support.
      Throughput on a single mid-range GPU runs roughly 5–15 records/sec
      depending on narrative length and model size.

  Tested models (any will work — pick by your hardware):
      - llama3.1:latest        (default, good balance of speed & quality)
      - mistral-nemo:12b   (slightly better recall on ambiguous cases)
      - llama3.2:3b        (fastest, runs comfortably CPU-only)
      - qwen2.5:7b         (good non-English / mixed-text handling)

  Setting up Ollama via Docker Desktop on Windows is straightforward and
  there are good walkthroughs online. The summary is:
      1. Install Docker Desktop.
      2. Pull and run the Ollama container.
      3. From inside the container, run: `ollama pull llama3.1:latest`
      4. Set OLLAMA_BASE_URL in this script's config to point at it
         (default: http://localhost:11434, which works for native installs).

--------------------------------------------------------------------------------
  DATA HANDLING / PRIVACY
--------------------------------------------------------------------------------

  No data leaves the host machine. Phase 1 runs entirely in Python; Phase 2
  calls a localhost (or LAN-local) Ollama endpoint. There are no outbound
  cloud calls. No telemetry. The only network traffic is between this script
  and your own Ollama instance.

  This is by design: agencies running this tool will be processing sensitive
  records that are subject to CJIS, state confidentiality rules, and various
  records-retention statutes. Keeping the model local is non-negotiable for
  most LE deployments.

--------------------------------------------------------------------------------
  USAGE
--------------------------------------------------------------------------------

      # Drop CSVs in ./input/ and run:
      python clean_slate_triage.py

      # Or specify directories explicitly:
      python clean_slate_triage.py \\
          --input-dir  /path/to/input \\
          --output-dir /path/to/output \\
          --processed-dir /path/to/processed \\
          --ollama-url http://localhost:11434 \\
          --model llama3.1:latest

  Run `python clean_slate_triage.py --help` for the full list of flags.

================================================================================
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import shutil
import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional

import aiohttp
import pandas as pd


# =============================================================================
#  SECTION 1 — DEFAULT CONFIGURATION
# -----------------------------------------------------------------------------
#  Everything in this section can be overridden either by CLI flags or by
#  environment variables. The defaults here are deliberately conservative
#  and point at a localhost Ollama install with relative working directories.
# =============================================================================

DEFAULTS = {
    # --- Working directories (relative to current working dir by default) ---
    "input_dir":     "./input",       # Drop CSV exports here
    "output_dir":    "./output",      # Review / quarantine / stats / log files land here
    "processed_dir": "./processed",   # Successfully-processed inputs are moved here

    # --- Local LLM endpoint ---
    # Point this at wherever your Ollama instance is listening. Default
    # assumes Ollama running natively on the same machine. If you are using
    # Docker Desktop, this might be `http://host.docker.internal:11434` from
    # inside a container, or just `http://localhost:11434` from the host.
    "ollama_url":   "http://localhost:11434",
    "model_name":   "llama3.1:latest",

    # --- Concurrency & resource controls ---
    "ai_workers":            8,        # Concurrent async workers hitting Ollama
    "max_char_count":     15000,       # OCR truncation limit per record (long ones get a "Verify: Long Narrative" flag)
    "timeout_sec":          300,       # Per-LLM-call timeout
    "max_retries":            2,       # Retry attempts before falling back to "AI Timeout"
    "num_ctx":             4056,       # Ollama context-window tokens; keep low to limit per-slot VRAM
    "watchdog_sec":          30,       # Seconds of worker inactivity before logging a stall warning
    "progress_interval":      5,       # Print Phase-1 progress every N records (0 disables)

    # --- Quarantine alerting ---
    "quarantine_warn_threshold": 0.05, # Warn if >5% of input rows are quarantined
}


# =============================================================================
#  SECTION 2 — INPUT COLUMN MAPPING
# -----------------------------------------------------------------------------
#  Different RMS systems export their CSVs with very different column names.
#  Rather than forcing every user to rename their columns to match what we
#  expect, the script reads from a configurable map.
#
#  REQUIRED columns are needed to do classification at all — if any are
#  missing, the file is skipped with an error.
#  OPTIONAL columns improve traceability but the script will continue
#  without them.
#
#  The defaults below match the included sample_data/synthetic_test_data.csv
#  so newcomers can run the tool end-to-end without touching any config.
#  If your RMS exports columns named differently (e.g. "Cases - CaseNumber",
#  "Officers - Remarks", etc.), override these on the command line:
#
#       python clean_slate_triage.py --col-filename "Filename" \\
#               --col-case-num "Cases - CaseNumber" \\
#               --col-off1 "Cases - InvolvementType1" \\
#               --col-off2 "Cases - InvolvementType2" \\
#               --col-date "Cases - Date" \\
#               --col-remarks "Officers - Remarks"
#
#  ...or just rename the columns in your CSV before dropping it into ./input.
# =============================================================================

DEFAULT_COLUMNS = {
    "filename":    "file_name",      # Source document identifier
    "case_num":    "case_number",    # Internal case number (optional)
    "off1":        "offense",        # Primary offense / involvement type
    "off2":        "offense_2",      # Secondary offense (optional, often blank)
    "date":        "date",           # Incident or charge date (used for time-bar math)
    "remarks":     "description",    # Free-text narrative — this is the OCR field
}


# =============================================================================
#  SECTION 3 — SYSTEM PROMPT FOR THE AI ANALYST
# -----------------------------------------------------------------------------
#  The LLM is forced into JSON-only output. We give it the same eight labels
#  that the digital filter uses, and the same precedence rules. The local
#  filter handles the easy 90% — the LLM only sees ambiguous criminal records,
#  so the prompt stays tightly focused on disambiguating those.
#
#  IMPORTANT: keep this prompt short. Long prompts both inflate the context
#  window (slower, more VRAM) and tend to confuse small models. The current
#  wording has been tuned against several test sets; treat changes carefully.
#
#  STATE-SPECIFIC KNOB #4 — Virginia statutory bar list inline in the prompt
#  -------------------------------------------------------------------------
#  The list of bar offenses on the 'Tier 3: Low Priority (Statutory Bar)'
#  line below mirrors RE_BAR. When adapting to another state, update both in
#  lockstep — the LLM uses this list to classify ambiguous records that fell
#  through the regex, so it MUST match what the regex enforces or you'll see
#  classifications drift between Phase 1 and Phase 2.
# =============================================================================

AI_SYSTEM_PROMPT = """\
Clean Slate Law Records Triage Expert. JSON ONLY. NO PROSE.

CONTEXT: Historical police INCIDENT REPORTS (typically 1950s-2000s, often
with significant OCR corruption from poor-quality scans of original paper or
film records). Your job is to triage which records should be prioritized for
review under the Clean Slate Law sealing process. Classify by OFFENSE TYPE.

Input format:
Incident Date: [date]
Wait period not expired (time-barred): true/false

OCR Narrative:
[text]

Pick exactly one label (copy exact string):
'Tier 1: High Priority (Non-Conviction)' - explicit dismissal/not guilty/nolle prosequi text found
'Tier 1: High Priority (Auto-Sealable)'  - minor misdemeanor AND wait period HAS expired
'Tier 2: Medium Priority (Time-Barred)'  - minor misdemeanor BUT wait period has NOT expired
'Tier 2: Medium Priority (Ambiguous)'    - clearly criminal but offense type genuinely ambiguous
'Tier 3: Low Priority (Statutory Bar)'   - DUI/DWI, domestic violence, robbery, murder, rape, burglary, grand larceny, credit card fraud, embezzlement, identity theft, reckless driving, strangulation
'Tier 3: Low Priority (Safety Override)' - any weapon/firearm/gun/domestic/violence keyword
'Skip: Admin/Non-Criminal'               - alarm, suspicious person/event/auto, civil dispute, found/lost property, parking, traffic complaint, service call, missing person, noise complaint, DOA
'Skip: Incomplete/Unreadable'            - empty, 'unk', or pure unreadable OCR garbage

Rules (apply in order, stop at first match):
1. Empty / unreadable OCR garbage  -> 'Skip: Incomplete/Unreadable'
2. Explicit dismissal / not guilty / nolle prosequi found -> 'Tier 1: High Priority (Non-Conviction)'
3. Statutory bar offense identified -> 'Tier 3: Low Priority (Statutory Bar)'
4. Auto-sealable minor misdemeanor identified:
   if time-barred = true -> 'Tier 2: Medium Priority (Time-Barred)'
   else -> 'Tier 1: High Priority (Auto-Sealable)'
5. Non-criminal incident type -> 'Skip: Admin/Non-Criminal'
6. Criminal but genuinely unclassifiable -> 'Tier 2: Medium Priority (Ambiguous)'

After above, if safety keyword present, override to 'Tier 3: Low Priority (Safety Override)'.

FORMAT: {"needs_review":"Yes/No","reasoning":"LABEL_ONLY"}
(Use 'Yes' for Tier 1 and Tier 2. Use 'No' for Tier 3 and Skip).
"""


# =============================================================================
#  SECTION 4 — LOGGING
# -----------------------------------------------------------------------------
#  Two handlers: a verbose DEBUG-level file handler that captures the full
#  run for later forensics, and a terse WARNING-level console handler that
#  surfaces only problems while the script is running.
# =============================================================================

# A no-op logger placeholder used until setup_logging() runs. This avoids
# AttributeError if any module-level code logs something before the real
# logger is configured.
_log: logging.Logger = logging.getLogger("cleanslate.null")
_log.addHandler(logging.NullHandler())


def setup_logging(output_dir: Path, timestamp: str) -> logging.Logger:
    """Initialize file + console logging. Returns the configured logger."""
    log_path = output_dir / f"CleanSlate-Debug-{timestamp}.log"
    logger = logging.getLogger("cleanslate")
    logger.setLevel(logging.DEBUG)

    # Verbose file handler — captures everything for post-run debugging.
    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
        "%(asctime)s.%(msecs)03d  [%(levelname)-7s]  %(message)s",
        datefmt="%H:%M:%S",
    ))
    logger.addHandler(fh)

    # Terse console handler — only surfaces warnings & errors during a run.
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.WARNING)
    ch.setFormatter(logging.Formatter("  ⚠  %(message)s"))
    logger.addHandler(ch)

    logger.info(f"Log file initialized: {log_path}")
    return logger


# =============================================================================
#  SECTION 5 — REGEX PATTERNS (THE DIGITAL FILTER)
# -----------------------------------------------------------------------------
#  Each pattern has two jobs at once:
#    (a) catch the clean text the way it's written today, AND
#    (b) catch common OCR corruptions of the same word. OCR on poor-quality
#        regularly substitutes:
#            i -> 1, l -> |, o -> 0, e -> 3, a -> 4, s -> 5, t -> 7
#        ...so the patterns include character classes that allow those
#        substitutions in interior letters of key trigger words.
#
#  The patterns are ordered by precedence in `digital_filter()` below. Be
#  careful when reordering: e.g. RE_BAR before RE_AUTO ensures that a record
#  whose offense field reads "DUI" but whose narrative also mentions "petit
#  larceny" gets correctly classified as a statutory bar, not as auto-sealable.
# =============================================================================

# Explicit non-conviction language: dismissed, acquitted, nolle prosequi,
# not guilty. These map to Tier 1 (Non-Conviction) — the highest priority
# under Va. Code § 19.2-392.5 because non-convictions have no waiting period.
RE_DISMISS = re.compile(
    r"d[i1][s5]m[i1][s5][s5]\w*|acqu[i1]t\w*|n[o0]ll?[e3]?.{0,10}pr[o0][s5]\w*"
    r"|not\s+guilty|n[o0]t\s+gu[i1][l1]t\w*|acquitted\s+on\s+all"
    r"|verdict\s+of\s+not\s+guilty|jury.*acquit",
    re.IGNORECASE,
)

# =============================================================================
#  STATE-SPECIFIC KNOB #1 — Statutory-bar offenses
# -----------------------------------------------------------------------------
#  Offenses that are permanently excluded from automatic sealing regardless of
#  waiting period or subsequent record. These map to Tier 3. The list below
#  reflects Virginia's Clean Slate Law statutory bars. Other states have
#  meaningfully different bar lists — see README "Adapting to your state's
#  Clean Slate law" section before changing this for use in another state.
# =============================================================================
RE_BAR = re.compile(
    r"\bd\.?w\.?i\.?\b|\bd\.?u\.?i\.?\b|dr[i1]v\w*.{0,10}[i1]nt[o0]x\w*|\breckless\s+driv\w*"
    r"|d[o0]me[s5]t\w*.{0,20}(v[i1][o0]l\w*|[a4][s5][s5][a4]u\w*|b[a4]tt\w*)"
    r"|(v[i1][o0]lence|[a4][s5][s5][a4]ult|b[a4]ttery).{0,20}d[o0]me[s5]t\w*"
    r"|\bfamily\s+fight\b|\brape\b|murd[e3]r|str[a4]ngu\w*|\bsex\w*\s+(assault|offend|abus)\w*"
    r"|\bpeeping\s+tom\b|\brobbery\b|\bburgl[a4]r\w*|\bgrand\s+larc\w*"
    r"|\bcredit\s+card\s+(fraud|theft)\b|\bredit\s+card\b|\bembezzl\w*"
    r"|\bidentity\s+theft\b|\bstolen\s+auto\b|\bauto\s+theft\b",
    re.IGNORECASE,
)

# =============================================================================
#  STATE-SPECIFIC KNOB #2 — Auto-sealable qualifying misdemeanors
# -----------------------------------------------------------------------------
#  Qualifying minor-misdemeanor offenses that ARE eligible for automatic
#  sealing under Virginia's Clean Slate Law (subject to the waiting period).
#  Mirror of RE_BAR — it's the affirmative list. Other states have different
#  qualifying-offense lists; see README "Adapting to your state's Clean Slate
#  law" section.
# =============================================================================
RE_AUTO = re.compile(
    r"p[e3]t[i1]t.{0,5}[l|][a4]rc\w*|p[e3]tt?[yi]\s+larc\w*|m[a4]r[i1]j\w*|\bweed\b|\bmj\b"
    r"|tr[e3][s5]p[a4][s5][s5]\w*|[s5]h[o0]p[l|][i1]ft\w*|destruction\s+of\s+(priv\w+\s+)?prop\w*"
    r"|\bvandalism\b|disorderly\s+conduct|underage\s+(alcohol|drinking)\w*|false\s+(id|identification)\w*"
    r"|\bdrunk\s+in\s+public\b|\bpublic\s+intox\w*|\bbad\s+check\b|\blittering\b"
    r"|simple\s+assault(?!\s+domestic)",
    re.IGNORECASE,
)

# Administrative / non-criminal incident types. Filtered out early because
# Clean Slate sealing has no application to non-criminal records. Note this
# pattern is matched against the OFFENSE field only (not the narrative) to
# avoid e.g. classifying a real assault as "Admin" because the narrative
# happened to mention an "alarm sounding".
RE_ADMIN = re.compile(
    r"\balarm\b|alarm\s+sounding|burglar\s+alarm|alarm.*non.verif"
    r"|suspicious\s+(event|person|auto|vehicle|activit)\w*|\bsusp\s+event\b|\bcivil\s+dispute\b"
    r"|found\s+property|lost\s+property|parking\s+violat\w*|traffic\s+(complaint|violat|hazard)\w*"
    r"|\bpolice\s+service\b|ambulance\s+run|missing\s+person|\brunaway\b|\bopen\s+door\b"
    r"|noise\s+(violat|ordinance|complaint)\w*|\bloud\s+music\b|\bdoa\b|abandon\w*\s+auto"
    r"|ent\s*2\s+if\s+required|applicant.*police\s+officer|\bservice\s+call\b",
    re.IGNORECASE,
)

# Final safety net: any keyword associated with violence, weapons, or
# domestic incidents anywhere in the narrative kicks the record to Tier 3
# (Safety Override) regardless of charged offense. Conservative on purpose.
RE_SAFETY_OVERRIDE = re.compile(
    r"\bd\.?u\.?i\.?\b|\bd\.?w\.?i\.?\b|domestic|\bdv\b|violence"
    r"|sexual|sex\s+offend|\brobbery\b|\bmurder\b|\bburglary\b|\bgrand\s+larc"
    r"|\bweapon\b|\bfirearm\b|\bgun\b|\breckless\b|strangul"
    r"|credit\s+card\s+fraud|embezzl|identity\s+theft",
    re.IGNORECASE,
)

# Empty / placeholder narrative detector. Catches blank fields, "unk",
# "N/A", "----", strings of dots, etc. Tolerant of mixed casing and spaces.
RE_EMPTY = re.compile(
    r"^(?:\s*|unk|unknown|none|\bN/?\.?A\.?\b|---+|\.+|na)*$",
    re.IGNORECASE,
)


def apply_safety_override(needs_review: str, reasoning: str, clean_text: str) -> tuple[str, str]:
    """
    Final pass applied to BOTH digital-filter and AI-analyst results. If the
    narrative contains any safety-override keyword (gun, domestic, etc.), the
    record is reclassified to Tier 3 (Safety Override) regardless of how it
    was originally classified.

    This is intentionally conservative — false positives are acceptable here
    because human review on a Tier 3 record is harmless, but a false negative
    that auto-seals a domestic incident is not.
    """
    if RE_SAFETY_OVERRIDE.search(clean_text):
        return "No", "Tier 3: Low Priority (Safety Override)"
    return needs_review, reasoning


# =============================================================================
#  SECTION 6 — INPUT VALIDATION & QUARANTINE
# -----------------------------------------------------------------------------
#  Before any classification work happens, we walk the input rows once and
#  separate out anything that's structurally broken. This catches:
#    - Completely empty rows (CSV trailing whitespace etc.)
#    - Rows where the filename column is empty (no traceability — without
#      a filename we can't link the result back to the source document)
#    - Header-row duplicates (some RMS exports put the column header on
#      every page, which becomes a stray data row when concatenated)
# =============================================================================

def validate_row(row: dict, columns: dict) -> tuple[bool, str]:
    """Return (is_valid, reason_if_invalid) for a single CSV row."""
    all_values = [str(v or "").strip() for v in row.values()]
    if not any(all_values):
        return False, "Quarantine: Completely empty row"

    filename_val = str(row.get(columns["filename"], "") or "").strip()
    if not filename_val:
        return False, "Quarantine: Filename field is empty — cannot identify source document"
    if filename_val.lower() == columns["filename"].lower():
        return False, f"Quarantine: Repeated header row detected (Filename='{filename_val}')"
    return True, ""


def run_quarantine_phase(df: pd.DataFrame, columns: dict) -> tuple[list, list]:
    """Walk every input row once, splitting clean rows from quarantined rows."""
    clean_rows: list = []
    quarantine_rows: list = []
    for i, row in enumerate(df.to_dict(orient="records")):
        row_num = i + 2  # +2 for the header row and 1-indexing
        is_valid, reason = validate_row(row, columns)
        if is_valid:
            clean_rows.append(row)
        else:
            preview_parts = filter(None, [
                str(row.get(columns["filename"], "")),
                str(row.get(columns["off1"], "")),
                str(row.get(columns["remarks"], "")),
            ])
            preview = " | ".join(preview_parts)[:120]
            _log.warning(f"QUARANTINE row {row_num}: {reason} | Preview: {preview!r}")
            q_row = dict(row)
            q_row["source_row_num"] = row_num
            q_row["quarantine_reason"] = reason
            q_row["quarantine_content_preview"] = preview
            quarantine_rows.append(q_row)
    return clean_rows, quarantine_rows


# =============================================================================
#  SECTION 7 — TIME-BAR CALCULATION
# -----------------------------------------------------------------------------
#  Va. Code § 19.2-392.12 sets a 7-year waiting period from the date of
#  conviction and completion of sentence before a qualifying misdemeanor
#  becomes eligible for automatic sealing. Felonies use a longer 10-year
#  threshold under related provisions.
#
#  IMPORTANT APPROXIMATION: Most historical records contain only
#  the incident date, not the conviction or sentence-completion date. We use
#  the incident date as a proxy. The error this introduces runs in a specific
#  direction worth understanding:
#
#  Incident date is EARLIER than conviction-and-sentence-completion date, so
#  `years_elapsed` calculated from the incident date is LARGER than the true
#  statutory elapsed time. This means some records may be flagged as Tier 1
#  (Auto-Sealable) when the true waiting period has not yet expired.
#
#  This is a deliberate triage trade-off: false positives (over-flagging)
#  get caught at human review, false negatives (missing eligible records)
#  would not. The records administrator must verify the actual conviction
#  date against court records before any sealing action. See DISCLAIMER.md.
# =============================================================================

def check_time_bar(date_str: str, offense_combined: str, *, today: Optional[datetime] = None) -> bool:
    """
    Return True if the incident is too recent to be eligible for sealing
    today (i.e., the waiting period has not yet been met).

    On any parse failure we return True (treat as time-barred) so the record
    routes to the more conservative path. The `today` parameter is exposed
    for unit testing.
    """
    today = today or datetime.now()
    try:
        offense_date = pd.to_datetime(date_str, errors="raise")
        if pd.isnull(offense_date):
            return True
        offense_date = offense_date.tz_localize(None)
        years_elapsed = (today - offense_date.to_pydatetime()).days / 365.25
        # ---------------------------------------------------------------------
        # STATE-SPECIFIC KNOB #3 — Waiting periods
        # ---------------------------------------------------------------------
        # Virginia: 7 years for qualifying misdemeanors, 10 years for felonies.
        # Other Clean Slate states differ significantly — Minnesota uses 2/3-5
        # years, New York 3/8, Connecticut 7/10, Pennsylvania 10 (limited
        # felony coverage), etc. See README "Adapting to your state's Clean
        # Slate law" section before changing these for use in another state.
        threshold = 10 if re.search(r"\bgrand\b|\bfelony\b", offense_combined, re.IGNORECASE) else 7
        return years_elapsed < threshold
    except Exception:
        return True


# =============================================================================
#  SECTION 8 — DIGITAL FILTER (PHASE 1)
# -----------------------------------------------------------------------------
#  Returns ('', '') for records the regex filter declines to classify;
#  those get routed to Phase 2 (the LLM). Everything else returns
#  (needs_review, reasoning) ready for the safety-override pass.
# =============================================================================

def digital_filter(clean_text: str, offense_text: str, is_time_barred: bool) -> tuple[str, str]:
    """Run the regex precedence chain. See module docstring for rule order."""
    if RE_EMPTY.match(clean_text.strip()):
        return "No", "Skip: Incomplete/Unreadable"
    if RE_ADMIN.search(offense_text):
        return "No", "Skip: Admin/Non-Criminal"
    if RE_DISMISS.search(clean_text):
        return "Yes", "Tier 1: High Priority (Non-Conviction)"
    if RE_BAR.search(clean_text):
        return "No", "Tier 3: Low Priority (Statutory Bar)"
    if RE_AUTO.search(clean_text):
        if is_time_barred:
            return "Yes", "Tier 2: Medium Priority (Time-Barred)"
        return "Yes", "Tier 1: High Priority (Auto-Sealable)"
    return "", ""


def prepare_record(row: dict, columns: dict, max_char_count: int) -> dict:
    """
    Normalize one input row into the working-record dict that the rest of
    the pipeline operates on. Lower-cases the OCR text, truncates if
    over the configured length cap, and pre-computes the time-bar flag.
    """
    val_filename = str(row.get(columns["filename"], "") or "")
    val_case_num = str(row.get(columns["case_num"], "") or "")
    val_off1     = str(row.get(columns["off1"], "") or "")
    val_off2     = str(row.get(columns["off2"], "") or "")
    val_date     = str(row.get(columns["date"], "") or "")
    val_desc     = str(row.get(columns["remarks"], "") or "")

    offense_combined = f"{val_off1} {val_off2}"
    full_text   = f"{val_off1} {val_off2} {val_desc}".lower()
    offense_text = offense_combined.lower()
    is_overflow = len(full_text) > max_char_count
    clean_text  = full_text[:max_char_count] if is_overflow else full_text

    return {
        "filename":       val_filename,
        "case_num":       val_case_num,
        "off1":           val_off1,
        "off2":           val_off2,
        "date":           val_date,
        "desc":           val_desc,
        "clean_text":     clean_text,
        "offense_text":   offense_text,
        "is_overflow":    is_overflow,
        "is_time_barred": check_time_bar(val_date, offense_combined),
    }


def _build_result(rec: dict, columns: dict, needs_review: str, reasoning: str, method: str) -> dict:
    """Shape the final output row using the user's column names."""
    return {
        columns["filename"]: rec["filename"],
        columns["case_num"]: rec["case_num"],
        columns["off1"]:     rec["off1"],
        columns["off2"]:     rec["off2"],
        columns["date"]:     rec["date"],
        columns["remarks"]:  rec["desc"],
        "needs_review":      needs_review,
        "reasoning":         reasoning,
        "method":            method,
    }


def validate_columns(df: pd.DataFrame, csv_name: str, columns: dict) -> bool:
    """
    Confirm the CSV has the columns we need. Required columns must be
    present or the file is skipped entirely. Optional columns generate a
    warning but the file processes normally.
    """
    required = [columns["off1"], columns["off2"], columns["date"], columns["remarks"]]
    optional = [columns["filename"], columns["case_num"]]
    missing_required = [c for c in required if c not in df.columns]
    missing_optional = [c for c in optional if c not in df.columns]
    if missing_optional:
        for col in missing_optional:
            _log.warning(f"{csv_name}: Optional column '{col}' missing")
    if missing_required:
        _log.error(f"{csv_name}: Required columns missing: {missing_required}")
        return False
    return True


def load_csv_with_encoding_fallback(csv_path: Path) -> Optional[pd.DataFrame]:
    """
    Try UTF-8 first (the modern default), fall back to Windows-1252
    (common in older RMS exports). Anything else falls through with a
    logged error.
    """
    for encoding in ("utf-8", "windows-1252"):
        try:
            df = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding=encoding)
            _log.info(f"Loaded '{csv_path.name}' with encoding={encoding}")
            return df
        except (UnicodeDecodeError, ValueError):
            pass
        except Exception as ex:
            _log.error(f"Failed to load CSV '{csv_path.name}': {ex}")
            return None
    return None


def run_digital_filter_phase(records: list, columns: dict, progress_interval: int) -> tuple[list, list]:
    """
    Run Phase 1 over every prepared record. Returns:
        resolved  -- records the digital filter classified outright
        ai_queue  -- records that need the LLM
    Both lists are lists of (original_index, payload) tuples so the
    final ordering can be reconstructed at the end.
    """
    resolved: list = []
    ai_queue: list = []
    total = len(records)
    for i, rec in enumerate(records):
        nr, reasoning = digital_filter(rec["clean_text"], rec["offense_text"], rec["is_time_barred"])
        if nr:
            nr, reasoning = apply_safety_override(nr, reasoning, rec["clean_text"])
            if rec["is_overflow"]:
                reasoning += " (Verify: Long Narrative)"
            resolved.append((i, _build_result(rec, columns, nr, reasoning, "Digital Filter")))
        else:
            ai_queue.append((i, rec))

        if progress_interval > 0 and (i + 1) % progress_interval == 0:
            print(f"\r  Phase 1: {i+1:,}/{total:,} ({(i + 1) / max(total, 1) * 100:.0f}%) ...",
                  end="", flush=True)

    if total > 0:
        print(f"\r  Phase 1: {total:,}/{total:,} (100%) ...done\n", flush=True)
    return resolved, ai_queue


# =============================================================================
#  SECTION 9 — AI WORKER POOL (PHASE 2)
# -----------------------------------------------------------------------------
#  Concurrent async workers each pull a record off a shared queue, send it to
#  Ollama, parse the JSON response, run the safety-override safety net, and
#  drop the result into a shared result map. A watchdog task logs warnings
#  if the workers stall.
# =============================================================================

async def check_ollama_health(ollama_url: str) -> bool:
    """Quick reachability check before kicking off the worker pool."""
    print(f"  System Check: Verifying local AI server at {ollama_url} ...", end=" ", flush=True)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{ollama_url}/api/tags", timeout=5) as resp:
                if resp.status == 200:
                    print("OK")
                    return True
    except Exception:
        pass
    print("FAILED")
    print("\n  ⚠ ERROR: Could not connect to the local Ollama server.")
    print(f"    Please ensure Ollama (or your Docker container) is running on {ollama_url}")
    print("    before starting. See README.md for setup instructions.\n")
    return False


async def ai_call_single(session: aiohttp.ClientSession, user_content: str,
                         endpoint: str, model_name: str, num_ctx: int,
                         timeout_sec: int) -> dict:
    """One inference call. Returns the parsed JSON object from the LLM."""
    payload = {
        "model": model_name,
        "format": "json",
        "stream": False,
        "options": {"temperature": 0, "num_ctx": num_ctx},
        "messages": [
            {"role": "system", "content": AI_SYSTEM_PROMPT},
            {"role": "user",   "content": user_content},
        ],
    }
    async with session.post(
        endpoint,
        json=payload,
        timeout=aiohttp.ClientTimeout(sock_connect=10, total=timeout_sec),
    ) as resp:
        resp.raise_for_status()
        raw = await resp.json(content_type=None)
        return json.loads(raw["message"]["content"])


async def ai_call(session: aiohttp.ClientSession, rec: dict, worker_id: int,
                  job_idx: int, cfg: dict) -> tuple[str, str, str]:
    """
    Wrap ai_call_single with retries, error handling, and the safety-override
    safety net. Returns (needs_review, reasoning, method).
    """
    clean_text = rec["clean_text"]
    date_str = rec.get("date", "Unknown")
    is_time_barred_str = str(rec.get("is_time_barred", True)).lower()
    user_content = (
        f"Incident Date: {date_str}\n"
        f"Wait period not expired (time-barred): {is_time_barred_str}\n\n"
        f"OCR Narrative:\n{clean_text}"
    )

    for attempt in range(cfg["max_retries"]):
        try:
            ai_json = await asyncio.wait_for(
                ai_call_single(
                    session, user_content,
                    f"{cfg['ollama_url']}/api/chat",
                    cfg["model_name"], cfg["num_ctx"], cfg["timeout_sec"],
                ),
                timeout=cfg["timeout_sec"] + 5,
            )

            if not isinstance(ai_json, dict):
                raise ValueError(f"LLM returned invalid JSON structure: {type(ai_json)}")

            nr = str(ai_json.get("needs_review", "Yes")).strip()
            reasoning = str(ai_json.get("reasoning", "Tier 2: Medium Priority (Ambiguous)")).strip()
            nr = "Yes" if nr.lower().startswith("y") else "No"

            nr, reasoning = apply_safety_override(nr, reasoning, clean_text)
            return nr, reasoning, "AI Analyst"

        except asyncio.TimeoutError:
            _log.warning(f"W{worker_id} job#{job_idx} TIMEOUT on attempt {attempt+1}")
        except (json.JSONDecodeError, ValueError) as ex:
            _log.warning(f"W{worker_id} job#{job_idx} Bad data from LLM: {ex}")
        except aiohttp.ClientError as ex:
            _log.warning(f"W{worker_id} job#{job_idx} Network error: {ex}")
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            _log.error(f"W{worker_id} job#{job_idx} Unexpected error: {ex}")

        if attempt < cfg["max_retries"] - 1:
            await asyncio.sleep(2)

    # All retries exhausted — fall back to Ambiguous, but still apply safety override
    nr, reasoning = apply_safety_override("Yes", "Tier 2: Medium Priority (AI Timeout)", clean_text)
    return nr, reasoning, "Error-Fallback"


def _print_progress(done: int, total: int, start_time: datetime, errors: int) -> None:
    """Render the live progress bar for Phase 2."""
    elapsed = (datetime.now() - start_time).total_seconds() or 0.001
    speed = done / elapsed
    pct = (done / max(total, 1)) * 100
    bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
    mins, secs = divmod(int(elapsed), 60)
    elapsed_str = f"{mins}m {secs:02d}s" if mins else f"{secs}s"
    print(
        f"\r  [{bar}] {pct:5.1f}%  {done:,}/{total:,} AI records"
        f"  |  {speed:5.1f} rec/sec"
        f"  |  Elapsed: {elapsed_str}"
        f"  |  AI Errors: {errors}   ",
        end="", flush=True,
    )


async def ai_worker(worker_id: int, job_queue: asyncio.Queue, result_map: dict,
                    session: aiohttp.ClientSession, counter: dict,
                    columns: dict, cfg: dict) -> None:
    """Single worker. Pulls jobs off the shared queue until it sees a sentinel."""
    while True:
        try:
            job = await job_queue.get()
        except asyncio.CancelledError:
            break
        if job is None:  # sentinel — clean shutdown
            job_queue.task_done()
            break

        idx, rec = job
        try:
            nr, reasoning, method = await ai_call(session, rec, worker_id, idx, cfg)
        except asyncio.CancelledError:
            # On cancellation, leave the job for someone else if possible.
            # We deliberately don't re-put it because no one else is going
            # to drain the queue; the run is shutting down anyway.
            job_queue.task_done()
            break
        except Exception:
            nr, reasoning, method = "Yes", "Tier 2: Medium Priority (AI Timeout)", "Error-Fallback"

        if rec["is_overflow"]:
            reasoning += " (Verify: Long Narrative)"

        result_map[idx] = _build_result(rec, columns, nr, reasoning, method)
        job_queue.task_done()
        counter["done"] += 1
        if method == "Error-Fallback":
            counter["errors"] += 1
        counter["last_activity"] = datetime.now()

        _print_progress(counter["done"], counter["ai_total"], counter["ai_start"], counter["errors"])


async def watchdog(counter: dict, workers: list, watchdog_sec: int) -> None:
    """Background task that warns if the worker pool stops making progress."""
    await asyncio.sleep(watchdog_sec)
    while any(not w.done() for w in workers):
        last = counter.get("last_activity")
        if last and (datetime.now() - last).total_seconds() > watchdog_sec:
            _log.warning(f"WATCHDOG: No AI job completed in "
                         f"{(datetime.now() - last).total_seconds():.0f}s.")
        await asyncio.sleep(watchdog_sec)


async def run_ai_phase(ai_queue: list, columns: dict, cfg: dict) -> dict:
    """Spin up the worker pool, feed it the queue, return the result map."""
    if not ai_queue:
        return {}

    print(f"  Phase 2: AI Analyst — {len(ai_queue):,} records, {cfg['ai_workers']} workers")
    result_map: dict = {}
    counter = {
        "done": 0, "errors": 0,
        "ai_total": len(ai_queue),
        "last_activity": datetime.now(),
        "ai_start": datetime.now(),
    }
    queue: asyncio.Queue = asyncio.Queue()
    for job in ai_queue:
        await queue.put(job)
    for _ in range(cfg["ai_workers"]):
        await queue.put(None)  # one sentinel per worker

    connector = aiohttp.TCPConnector(
        limit=cfg["ai_workers"] + 4,
        keepalive_timeout=120,
        force_close=False,
        enable_cleanup_closed=True,
    )
    async with aiohttp.ClientSession(connector=connector) as session:
        worker_tasks = [
            asyncio.create_task(ai_worker(wid, queue, result_map, session, counter, columns, cfg))
            for wid in range(cfg["ai_workers"])
        ]
        wd_task = asyncio.create_task(watchdog(counter, worker_tasks, cfg["watchdog_sec"]))

        results = await asyncio.gather(*worker_tasks, return_exceptions=True)

        wd_task.cancel()
        try:
            await wd_task
        except asyncio.CancelledError:
            pass

        for wid, res in enumerate(results):
            if isinstance(res, Exception):
                _log.error(f"W{wid} exited with unhandled exception: {res}")

    print()  # newline after the final progress bar
    return result_map


# =============================================================================
#  SECTION 10 — FILE PROCESSING & STATS
# -----------------------------------------------------------------------------
#  Per-file orchestration: load -> validate -> quarantine -> Phase 1 -> Phase 2
#  -> reassemble -> write outputs -> move source.
# =============================================================================

async def process_file(csv_path: Path, columns: dict, cfg: dict) -> None:
    """
    Run the full pipeline against a single CSV. Errors are logged, not raised.

    The inner work is in `_process_file_inner`. We wrap it here so that an
    unexpected failure in one file (corrupt CSV, transient Ollama disconnect,
    disk full, pandas write error, etc.) is contained: the batch loop in
    `main()` keeps going and processes the remaining files. This matters at
    scale — if you're processing 40,000 records across 200 CSVs overnight,
    you do not want a single bad file to abort the whole job.
    """
    try:
        await _process_file_inner(csv_path, columns, cfg)
    except asyncio.CancelledError:
        # Re-raise so Ctrl-C / orchestrator cancellation still works.
        raise
    except Exception as ex:                                         # noqa: BLE001
        _log.error(
            f"FATAL error processing {csv_path.name}: "
            f"{type(ex).__name__}: {ex}\n{traceback.format_exc()}"
        )
        print(f"  ⚠  {csv_path.name}: processing failed — {type(ex).__name__}: {ex}")
        print(f"      Full traceback in the debug log. Continuing to next file.")


async def _process_file_inner(csv_path: Path, columns: dict, cfg: dict) -> None:
    """The actual pipeline. Should not be called directly — use `process_file`."""
    timestamp = datetime.now().strftime("%Y%m%d-%H%M")
    base = csv_path.stem
    out_dir = Path(cfg["output_dir"])
    out_review     = out_dir / f"Review-{base}-{timestamp}.csv"
    out_errors     = out_dir / f"ERRORS-{base}-{timestamp}.csv"
    out_quarantine = out_dir / f"QUARANTINE-{base}-{timestamp}.csv"
    out_stats      = out_dir / f"Results-Stats-{base}-{timestamp}.txt"

    overall_start = datetime.now()

    df = load_csv_with_encoding_fallback(csv_path)
    if df is None or not validate_columns(df, csv_path.name, columns):
        return
    total_rows = len(df)

    clean_rows, quarantine_rows = run_quarantine_phase(df, columns)
    clean_count = len(clean_rows)

    if quarantine_rows:
        q_df = pd.DataFrame(quarantine_rows)
        diag_cols = ["source_row_num", "quarantine_reason", "quarantine_content_preview"]
        other_cols = [c for c in q_df.columns if c not in diag_cols]
        q_df[diag_cols + other_cols].to_csv(out_quarantine, index=False)
        print(f"  ⚠  Quarantined  : {len(quarantine_rows):,} rows  → {out_quarantine.name}")

        if len(quarantine_rows) / total_rows > cfg["quarantine_warn_threshold"]:
            print("  !! HIGH QUARANTINE RATE: Review source CSV for structural integrity.")

    if clean_count == 0:
        return

    records = [prepare_record(r, columns, cfg["max_char_count"]) for r in clean_rows]
    df_results, ai_queue = run_digital_filter_phase(records, columns, cfg["progress_interval"])
    ai_result_map = await run_ai_phase(ai_queue, columns, cfg)

    # Reassemble everything in original input order so the output CSV
    # mirrors the input row-for-row.
    df_result_iter = iter(df_results)
    ai_idx_set = {idx for idx, _ in ai_queue}
    ordered: list = []
    for orig_idx in range(clean_count):
        if orig_idx in ai_idx_set:
            ordered.append(ai_result_map.get(
                orig_idx,
                _build_result(records[orig_idx], columns, "Yes",
                              "Tier 2: Medium Priority (AI Timeout)", "Error-Fallback"),
            ))
        else:
            try:
                _, res = next(df_result_iter)
            except StopIteration:
                res = _build_result(records[orig_idx], columns, "Yes",
                                    "Tier 2: Medium Priority (Ambiguous)", "Error-Fallback")
            ordered.append(res)

    result_df = pd.DataFrame(ordered)
    clean_df = result_df[result_df["method"] != "Error-Fallback"].copy()
    error_df = result_df[result_df["method"] == "Error-Fallback"].copy()

    clean_df.to_csv(out_review, index=False)
    print(f"  ✓  Review file  : {out_review.name}  ({len(clean_df):,} records)")

    if not error_df.empty:
        error_df.to_csv(out_errors, index=False)
        print(f"  ⚠  Error file   : {out_errors.name}  ({len(error_df):,} AI Timeout records)")

    duration = (datetime.now() - overall_start).total_seconds() or 0.001
    stats_text = (
        f"VIRGINIA CLEAN SLATE LAW - TRIAGE STATS\n"
        f"{'='*50}\n"
        f"File Processed:     {csv_path.name}\n"
        f"Total Input Rows:   {total_rows}\n"
        f"Quarantined Rows:   {len(quarantine_rows)}\n"
        f"Processed Rows:     {clean_count}\n"
        f"Phase 1 (Regex):    {len(df_results)}\n"
        f"Phase 2 (AI):       {len(ai_queue)}\n"
        f"Duration:           {duration:.1f} seconds\n"
        f"{'-'*50}\n"
        f"TIER BREAKDOWN:\n"
        f"{result_df['reasoning'].value_counts().to_string()}\n"
        f"{'='*50}\n"
    )
    out_stats.write_text(stats_text, encoding="utf-8")

    # Move processed input to the archive directory so it isn't re-run.
    try:
        dest = Path(cfg["processed_dir"]) / csv_path.name
        shutil.move(str(csv_path), str(dest))
    except Exception as ex:
        _log.error(f"Failed to move '{csv_path.name}': {ex}")
        print("  ⚠  Could not move input file to processed dir. Move manually.")


# =============================================================================
#  SECTION 11 — CLI / ENTRY POINT
# =============================================================================

def parse_args() -> argparse.Namespace:
    """Build the CLI. Every default also reads from an env var if set."""
    p = argparse.ArgumentParser(
        description="Clean Slate Law Records Triage Tool (Virginia)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python clean_slate_triage.py\n"
            "  python clean_slate_triage.py --input-dir ./input --model llama3.2:3b\n"
            "  python clean_slate_triage.py --col-filename Filename "
            "--col-off1 'Cases - InvolvementType1'\n"
        ),
    )
    # Directories
    p.add_argument("--input-dir",     default=os.environ.get("CSL_INPUT_DIR",     DEFAULTS["input_dir"]))
    p.add_argument("--output-dir",    default=os.environ.get("CSL_OUTPUT_DIR",    DEFAULTS["output_dir"]))
    p.add_argument("--processed-dir", default=os.environ.get("CSL_PROCESSED_DIR", DEFAULTS["processed_dir"]))

    # Ollama
    p.add_argument("--ollama-url", default=os.environ.get("CSL_OLLAMA_URL", DEFAULTS["ollama_url"]),
                   help="Base URL of the Ollama server (default: http://localhost:11434)")
    p.add_argument("--model",      default=os.environ.get("CSL_MODEL",      DEFAULTS["model_name"]))

    # Concurrency / tuning
    p.add_argument("--ai-workers",        type=int, default=DEFAULTS["ai_workers"])
    p.add_argument("--max-char-count",    type=int, default=DEFAULTS["max_char_count"])
    p.add_argument("--timeout-sec",       type=int, default=DEFAULTS["timeout_sec"])
    p.add_argument("--max-retries",       type=int, default=DEFAULTS["max_retries"])
    p.add_argument("--num-ctx",           type=int, default=DEFAULTS["num_ctx"])
    p.add_argument("--watchdog-sec",      type=int, default=DEFAULTS["watchdog_sec"])
    p.add_argument("--progress-interval", type=int, default=DEFAULTS["progress_interval"])

    # Column mappings
    p.add_argument("--col-filename", default=DEFAULT_COLUMNS["filename"])
    p.add_argument("--col-case-num", default=DEFAULT_COLUMNS["case_num"])
    p.add_argument("--col-off1",     default=DEFAULT_COLUMNS["off1"])
    p.add_argument("--col-off2",     default=DEFAULT_COLUMNS["off2"])
    p.add_argument("--col-date",     default=DEFAULT_COLUMNS["date"])
    p.add_argument("--col-remarks",  default=DEFAULT_COLUMNS["remarks"])

    return p.parse_args()


async def main() -> None:
    """Top-level orchestration: directories, health check, file loop."""
    global _log
    args = parse_args()

    cfg = {
        "input_dir":     args.input_dir,
        "output_dir":    args.output_dir,
        "processed_dir": args.processed_dir,
        "ollama_url":    args.ollama_url.rstrip("/"),
        "model_name":    args.model,
        "ai_workers":    args.ai_workers,
        "max_char_count":  args.max_char_count,
        "timeout_sec":   args.timeout_sec,
        "max_retries":   args.max_retries,
        "num_ctx":       args.num_ctx,
        "watchdog_sec":  args.watchdog_sec,
        "progress_interval": args.progress_interval,
        "quarantine_warn_threshold": DEFAULTS["quarantine_warn_threshold"],
    }
    columns = {
        "filename": args.col_filename,
        "case_num": args.col_case_num,
        "off1":     args.col_off1,
        "off2":     args.col_off2,
        "date":     args.col_date,
        "remarks":  args.col_remarks,
    }

    for d in (cfg["input_dir"], cfg["output_dir"], cfg["processed_dir"]):
        Path(d).mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 72)
    print("  VIRGINIA CLEAN SLATE LAW — RECORDS TRIAGE TOOL")
    print("=" * 72)

    _log = setup_logging(Path(cfg["output_dir"]), datetime.now().strftime("%Y%m%d-%H%M%S"))

    if not await check_ollama_health(cfg["ollama_url"]):
        return

    csv_files = sorted(Path(cfg["input_dir"]).glob("*.csv"))
    if not csv_files:
        print(f"  No CSV files found in: {cfg['input_dir']}")
        return

    print(f"\n  Found {len(csv_files)} CSV file(s) to process.")

    for i, csv_path in enumerate(csv_files, 1):
        print(f"\n  --- Processing File {i} of {len(csv_files)} ---")
        await process_file(csv_path, columns, cfg)

    print("\n  ALL FILES COMPLETE.")


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
