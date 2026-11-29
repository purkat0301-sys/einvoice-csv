# Changelog

Dates are Asia/Shanghai.

## [0.1.0] - 2026-11-29
- Read UBL 2.1 Invoice / CreditNote and UN/CEFACT CII into headers, lines and VAT CSV files.
- Re-check BR-CO-10 to BR-CO-17 and the line amount with Decimal; validators' tolerance by default, `--exact` and `--tolerance` on request.
- Measured against the EN 16931 unit tests, 110 official samples and a mutation check (docs/EVAL.md).
