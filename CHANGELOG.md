# Changelog

Dates are Asia/Shanghai.

## [0.2.0] - 2026-11-30
- VAT category rules BR-S-01..10 (Standard rated), BR-Z-01..10 (Zero rated) and BR-E-01..10 (Exempt), written from the rule texts. On by default; `check --skip-vat-categories` turns them off.
- The reader now also takes the seller tax registration id (BT-32), the seller tax representative VAT id (BT-63), the VAT category and rate of document level allowances and charges (BT-95/96, BT-102/103) and the VAT exemption reason and code (BT-120/121), for UBL and CII.
- Measured on the EN 16931 unit tests with a fixed dev/holdout split: dev 186 of 186 (after one fix), holdout 13 of 13; 110 valid samples still clean (docs/EVAL.md section 4). `eval/run_eval.py vat`.
- `examples/check-typos.txt` and the README screenshot now include the BR-S-08 finding for the typo example. 12 new tests (54 in total).

## [0.1.0] - 2026-11-29
- Read UBL 2.1 Invoice / CreditNote and UN/CEFACT CII into headers, lines and VAT CSV files.
- Re-check BR-CO-10 to BR-CO-17 and the line amount with Decimal; validators' tolerance by default, `--exact` and `--tolerance` on request.
- Measured against the EN 16931 unit tests, 110 official samples and a mutation check (docs/EVAL.md).
