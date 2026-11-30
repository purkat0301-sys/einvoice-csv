# What was measured

Run on 2026-11-29 with `eval/run_eval.py`. The labels come from other people: the validation artefacts of the European standard EN 16931 ([ConnectingEurope/eInvoicing-EN16931](https://github.com/ConnectingEurope/eInvoicing-EN16931), EUPL-1.2), the Peppol BIS Billing 3 unit tests (OpenPEPPOL/peppol-bis-invoice-3) and the German XRechnung test suite ([itplr-kosit/xrechnung-testsuite](https://github.com/itplr-kosit/xrechnung-testsuite), Apache-2.0). Those repositories are cloned outside this repository; **none of their files are copied here**. Only counts and rule ids are quoted.

## 1. Unit cases written by the standard's maintainers

Each case in the EN 16931 test suite is a small invoice fragment with the label `<success>BR-CO-xx</success>` (the rule must hold) or `<error>BR-CO-xx</error>` (the rule must fire). The cases for BR-CO-10 to BR-CO-17 (UBL invoices, UBL credit notes and CII) and for the Peppol line-amount rule R120 (UBL and CII) were run through the same reader and checks the command line uses.

```
rule                   must-fire  caught  missed must-hold  held  false
BR-CO-10                       2       2       0         7     7      0
BR-CO-11                       2       2       0         4     4      0
BR-CO-12                       2       2       0         4     4      0
BR-CO-13                      10      10       0        18    18      0
BR-CO-14                       3       3       0         4     4      0
BR-CO-15                      13      13       0        13    13      0
BR-CO-16                       3       3       0        10    10      0
BR-CO-17                       4       4       0        13    13      0
PEPPOL-EN16931-R120            4       4       0         8     8      0
labelled checks: 124; correct: 124; wrong: 0
```

**This is not a blind result.** The first run was 107 of 112 right, and the five misses showed three things that the rule names alone do not tell you, which were then built in:

- BR-CO-17 is not cent-exact in the published validators. They accept a VAT amount that is within one currency unit of taxable x rate (strictly less than 1 for UBL, up to and including 1 for CII), and they require a rate that rounds to zero to come with a VAT amount that rounds to zero. The first version compared to the cent and flagged two cases the suite says are valid. The default now follows the validators; `--exact` gives the cent-exact check.
- BR-CO-15 also fails when the document currency has more than one VAT total, or none. The first version only compared sums.
- A real bug: an XML element without children is falsy in Python, so `quantity = a or b` lost the invoiced quantity and the line check never ran on lines without nested elements. It was found because the R120 cases did not fire.

One more case (a line with a price but no quantity and no line amount must fire R120) was handled after seeing it missed: the check now reports a line that has a price but lacks the quantity or the amount. So the 124 are the final score after fixing what the first run showed, not a first-try score.

## 2. Samples that are meant to be valid

```
en16931 examples (base rules graded, line rule informational): files 34, unreadable 0, base-rule findings 0, files with line-rule findings 15
business-cases/standard (all rules graded): files 66, unreadable 0, base-rule findings 0, files with line-rule findings 0
rules/examples (all rules graded): files 10, unreadable 0, base-rule findings 0, files with line-rule findings 0
```

- The 34 plain EN 16931 examples (UBL and CII), the 66 KoSIT XRechnung cases and the 10 Peppol examples all pass BR-CO-10 to BR-CO-17 with no finding.
- The line-amount rule is a Peppol rule, not part of the base standard. All 76 KoSIT and Peppol samples are clean for it. 15 of the 34 plain EN 16931 examples are flagged by it (for example lines whose quantity, price and base quantity do not multiply to the line amount). I did not verify each of these 15 by hand and they are not graded. They may be sample data that was never meant to be Peppol-valid, or a gap in my reading of price and base quantity in CII; I cannot say which.

## 3. Moving a total by 0.05 (labels written by this project)

Not independent: the label is "the matching rule must fire", written by me. It shows only that the checks are not blind.

```
mutations: 440; caught: 440; missed: 0
```

For each of the 110 valid samples, `LineExtensionAmount`, `TaxExclusiveAmount`, `TaxInclusiveAmount` and `PayableAmount` (or their CII names) were moved by 0.05 one at a time, and the cent-exact check had to flag the matching rule.

## Does the harness detect a wrong rule?

Two deliberate bugs, each reverted afterwards:

- BR-CO-13 with the sign of the charges flipped: 8 of 124 labelled checks were then wrong (part 1). Part 3 on the 34 plain examples still caught 136 of 136, because it moves a declared total and never exercises the formula's sign: part 3 cannot catch this kind of bug, part 1 does.
- BR-CO-17 rounding toward zero instead of half up: 2 of 124 wrong.

## 4. VAT categories: BR-S, BR-Z, BR-E (added 2026-11-30, version 0.2.0)

`python eval/run_eval.py vat --corpus DIR --split dev|holdout`. Same EN 16931 test suite, same kind of labels (`<success>` / `<error>` per case, written by the maintainers). The rules were written from the rule texts. The split was fixed before the first run:

- **dev**: `test/Invoice-unit-UBL/BR-[SZE]-*.xml`, used while writing the rules.
- **holdout**: `test/CreditNote-unit-UBL/BR-[SZE]-*.xml` and `test/cii/BR-[SZE]-*.xml`, run once after the rules were final. (The CII folder has no files for these rules, so the holdout is the UBL credit note cases only.)

```
split: dev (Invoice-unit-UBL); files: 32
BR-E-*  labelled checks   59  correct   59
BR-S-*  labelled checks   68  correct   68
BR-Z-*  labelled checks   59  correct   59
labelled checks: 186; correct: 186; wrong: 0

split: holdout (CreditNote-unit-UBL, cii); files: 2
BR-E-*  labelled checks    9  correct    9
BR-S-*  labelled checks    4  correct    4
labelled checks: 13; correct: 13; wrong: 0
```

The first dev run was 184 of 186. Both misses (BR-E-01 and BR-Z-01, "exactly one breakdown") were cases with two `TaxTotal` elements that each carry a breakdown of the category; the reader only looked at one `TaxTotal`. Breakdowns are now counted across all of them. The holdout is small (13 checks, 2 files), so it is a sanity check, not a strong estimate.

The 110 valid sample invoices of section 2 were run again with these rules on: 95 of them use category S, 20 use E and 5 use Z, and none has a BR-S, BR-Z or BR-E finding (the samples line above counts them as base-rule findings). The BR-CO and R120 results in section 1 did not change (124 of 124).

## What this does not show

- Only the arithmetic rules and the S, Z and E VAT category rules were measured. Code lists, mandatory fields, the other VAT categories (BR-AE, BR-K, BR-G, BR-O, BR-IC, ...) and identifiers are not checked.
- The unit cases are fragments. The reader skips a rule when the amounts it compares are missing, so a document with a missing total is not flagged by that rule.
- UBL and CII only. EDIFACT, Factur-X PDFs (the XML must be extracted first) and national formats are not read.
- No claim of agreement with any other tool: the official Schematron validators were not run here.
