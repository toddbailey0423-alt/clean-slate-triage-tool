# Disclaimer

This software is a **records triage tool**. It is not a legal-determination tool.

It was designed against and benchmarked on Virginia's Clean Slate Law (Va. Code § 19.2‑392.5 et seq.). The architecture is general and adaptable to any of the other Clean Slate jurisdictions (Pennsylvania, Utah, New Jersey, Michigan, Connecticut, Delaware, Oklahoma, Colorado, California, DC, Minnesota, New York, and Illinois as of 2026), but the parameters are Virginia-specific. **If you are running this against another state's archive, you must first retune the waiting periods, statutory bar list, and prompt vocabulary as documented in the README's "Adapting to your state's Clean Slate law" section, with sign-off from your records authority and counsel.**

## What this means in practice

- The tool sorts records into a prioritized work queue. It does not decide which records are eligible for sealing under Virginia's Clean Slate Law (Va. Code § 19.2‑392.5 et seq.) or any other statute.
- Every record flagged by the tool — whether as "High Priority", "Statutory Bar", or anything in between — must be reviewed by a qualified records administrator, attorney, or other authorized agency staff before any sealing action is taken.
- The tool's "Tier 1: High Priority" classification is a recommendation that a human look at the record first, not a finding that the record is sealable.
- The tool's "Tier 3: Low Priority" classification is a recommendation that a human deprioritize the record, not a finding that the record is not sealable.

## Known approximations

- **The waiting-period calculation uses the incident date as a proxy for the date of conviction and sentence completion.** The actual statutory waiting period under Va. Code § 19.2‑392.12 runs from conviction-and-sentence-completion. Most historical records do not contain conviction dates; the incident-date proxy is the only practical option, but it is inexact in a specific direction worth understanding:

  Because the incident date is *earlier* than the conviction-and-sentence-completion date, the tool will calculate that *more time has elapsed* than has actually elapsed under the statute. The practical consequence is that some records will be classified as "Tier 1: High Priority (Auto-Sealable)" when, under a strict reading of the statute, they should still be in "Tier 2: Medium Priority (Time-Barred)" because the true waiting period has not yet expired.

  This is a deliberate trade-off. The tool's purpose is to make sure that nothing potentially eligible falls through the cracks, and over-flagging records for human review is the right failure mode for that goal — false positives get caught at human review, false negatives don't. But the operator should understand: a "Tier 1: Auto-Sealable" classification means *the tool's best estimate is that the waiting period has expired*, not that it definitively has. The records administrator must verify the actual conviction date against authoritative court records before any sealing action.

- The regex patterns and the AI prompt are tuned to U.S. and Virginia-specific legal vocabulary. Use in other jurisdictions requires retuning.
- The local LLM (whichever one you choose) is statistical, not deterministic. With temperature set to zero the runs are highly reproducible, but model-version drift between releases is a real phenomenon. Re-validate against a known-good sample after any model upgrade.

## No warranty

This software is provided "AS IS", without warranty of any kind, express or implied, as set out in the [LICENSE](LICENSE) file. In no event shall the author be liable for any claim, damages, or other liability arising from the use of this software or any output it produces.

## Recommended use

This tool is most useful as a **first pass** over a large historical archive — getting a few thousand records sorted into roughly the right buckets so a small records team can plan their review work. It is not a substitute for:

- A trained records administrator's review of any individual case file.
- Legal advice from counsel on whether a specific record is or is not sealable.
- Verification of conviction-and-sentence-completion dates against authoritative court records.
- Any agency's normal records-retention, access, and review policies.

If you are unsure whether a specific record is eligible for sealing under Virginia law, consult your agency's legal counsel or the local Commonwealth's Attorney's office.
