> **Got a folder of e-invoice XML files and need them in a spreadsheet, with the totals double-checked?**
> einvoice-csv reads UBL 2.1 (Peppol, XRechnung) and UN/CEFACT CII (Factur-X, ZUGFeRD) invoices into three CSV files and recomputes the totals with the EN 16931 arithmetic rules. Zero dependencies.

<div align="center">

# einvoice-csv

**E-invoice XML to CSV, with the totals checked against the standard's own test cases.**

[![CI](https://github.com/purkat0301-sys/einvoice-csv/actions/workflows/ci.yml/badge.svg)](https://github.com/purkat0301-sys/einvoice-csv/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

<img src="docs/check.svg" alt="einvoice-csv check listing four problems in a made-up invoice with typos" width="900">

<sub>Real output on the made-up files in <a href="examples">examples/</a>, made with <a href="https://github.com/purkat0301-sys/readme-shots">readme-shots</a>.</sub>

</div>

---

## Why

Since e-invoicing became mandatory in several countries, accounts-payable inboxes fill with XML that nobody can open. Importing it into a spreadsheet or an ERP means picking the same twenty fields out of two different syntaxes, and a supplier's generator can put a wrong total in a perfectly well-formed file. This tool gives you the fields as plain CSV and tells you which totals do not add up.

## Quick start

```bash
pip install git+https://github.com/purkat0301-sys/einvoice-csv

einvoice-csv convert inbox/ -o csv/        # headers.csv, lines.csv, vat.csv (folders are searched for .xml)
einvoice-csv check inbox/                  # exit 1 if any invoice breaks a rule
einvoice-csv check inbox/ --exact          # cent-exact VAT and line amounts
einvoice-csv check --rules x               # list the rules
```

`headers.csv` has one row per invoice (id, dates, currency, seller and buyer with VAT ids, IBAN, payment terms, all totals); `lines.csv` one row per line; `vat.csv` one row per VAT breakdown. Amounts are copied as written in the XML, never through floating point. Text that starts with `=`, `+`, `-` or `@` gets a leading `'` so spreadsheets do not run it as a formula.

## What it checks

BR-CO-10 to BR-CO-17 of EN 16931, named as in the standard: sum of lines, document allowances and charges, total without VAT, total VAT, total with VAT, amount due (prepaid and rounding), and VAT per category. Plus the Peppol line-amount rule (quantity x price / base quantity, less allowances, plus charges), which you can switch off with `--skip-lines`. Money is `Decimal` throughout.

New in 0.2.0: the VAT category rules for **Standard rated (BR-S-01..10), Zero rated (BR-Z-01..10) and Exempt (BR-E-01..10)**: a matching VAT breakdown, a seller VAT or tax id, the right rate on lines, allowances and charges, the taxable amount per category (and per rate for S), the VAT amount, and the exemption reason (required for E, forbidden for S and Z). `--skip-vat-categories` turns them off; `einvoice-csv check --rules` lists every rule.

By default the VAT and line checks allow what the published validators allow (VAT within one currency unit, lines within 0.02), because that is what "valid" means to a receiving system. `--exact` asks for the cent-exact value, which is what a bookkeeper may want. `--tolerance 0.01` loosens the other rules.

DOCTYPE and entity declarations are refused, files over 50 MB are refused, and a file that cannot be read gives exit code 2 without stopping the others.

## What was measured

[docs/EVAL.md](docs/EVAL.md) has the numbers. The labels were written by the standard's maintainers, not by me.

- **124 labelled cases** (EN 16931 unit tests for BR-CO-10 to BR-CO-17, UBL invoice and credit note and CII, plus the Peppol line-amount tests): **124 right**, after fixing five misses the first run showed (107 of 112). That includes a real bug (a falsy XML element that lost line quantities); EVAL.md lists all of it. It is not a first-try score.
- **110 official sample invoices** (EN 16931 examples, 66 KoSIT XRechnung cases, Peppol examples): no finding for BR-CO-10 to BR-CO-17. The line-amount rule flags 15 of the 34 plain EN 16931 examples, which are not Peppol samples; I did not check each of them by hand.
- 440 of 440 totals moved by 0.05 were caught (my own labels; shows the checks are not blind).
- **VAT categories (BR-S, BR-Z, BR-E)**: 186 labelled cases from the UBL invoice unit tests were used while writing the rules (186 right after one fix: breakdowns must be counted across every `TaxTotal`). The **held-out** UBL credit note cases, run once afterwards: **13 of 13 right**. The same 110 sample invoices (95 use S, 20 E, 5 Z) have no finding for these rules. The CII test folder has no cases for these rules, so CII is covered only by the samples.
- 54 unit tests, on Python 3.10 to 3.13.

## Limits

- Arithmetic and the S, Z and E VAT category rules only. It is not a validator: code lists, mandatory fields, the other VAT categories (AE, K, G, O, L, M) and identifiers are not checked. Use KoSIT's validator or a Peppol access point for that.
- UBL 2.1 Invoice and CreditNote, and CII. No EDIFACT; for Factur-X or ZUGFeRD, extract the XML from the PDF first.
- A rule is skipped when the amounts it compares are missing, so a document without a total is not flagged for it.
- Line allowances and charges are read as amounts; percentage-based ones are not recomputed.

## Compared with other options

- The official validators (KoSIT validator, Peppol Schematron) check far more than this; they need Java or an XSLT 2 engine and give XML reports, not CSV. Not run here.
- A GitHub search on 2026-11-29 found converters and viewers for single syntaxes and several PDF-extraction tools; I did not run any of them and make no claim about them.

## Prefer a ready-made spreadsheet?

Once your invoices are in CSV, the paid *Invoice & Payment Reconciliation Workbook* matches them against bank payments and tracks what is overdue: [purkat.gumroad.com/l/bxrtlz](https://purkat.gumroad.com/l/bxrtlz) ($5.99). It was built and tested in LibreOffice and has not yet been opened in real Excel or Google Sheets; it uses `MAXIFS` (needs Excel 2019/365 or LibreOffice). This tool is free and complete without it.

## Develop

```bash
python -m pip install -r requirements-dev.txt -e .
python -m pytest
```

`eval/` needs checkouts of the three public test repositories described in docs/EVAL.md (kept outside this repository) and is not run in CI. Dependencies are pinned in `requirements-dev.txt`, and the workflow actions are pinned to commit SHAs. Plan: [ROADMAP.md](ROADMAP.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## License

MIT, see [LICENSE](LICENSE). The example invoices in `examples/` were written for this repository.
