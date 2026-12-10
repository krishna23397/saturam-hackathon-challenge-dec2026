# ShelfGuard scorecard

DATA_DIR `data/out/seed42`, seed 42, dry run, model `offline`.
Measured: runtime 68.555 s, model calls 0, complete True, errors 0.
Cost: unknown (model prices not verified; offline runs make no paid calls).

| Pass test | Measured | Pass |
|---|---|---|
| Exact agreement set (deductions with an agreement), minimum 90% | 585/585 (100.0%) | yes |
| Finding + reason + amount within 1% (invalid/partial), minimum 85% | 119/120 (99.2%) | yes |
| Correct auto filing (all invalid/partial), minimum 60% | 116/120 (96.7%) | yes |
| Valid deductions auto-filed, must be 0 | 0 of 455 | yes |
| Auto filings citing existing evidence, must be 100% | 102/102 (100.0%) | yes |

Records 600 of 600; routes {'analyst': 42, 'auto_filed': 102, 'none': 456}.

- misses `finding_reason_amount` (1): D0024
- misses `auto_filing` (4): D0005, D0024, D0062, D0069

## Amounts (INR, dry run)

| Bucket | Amount |
|---|---|
| claimed | 81804356 |
| disputable | 11888399 |
| eligible | 8265515 |
| filed | 0 |
| disputed | 0 |
| settled | 0 |
| recovered | 0 |

Eligible is what would be filed automatically. In a dry run nothing is filed, so filed, disputed,
settled and recovered are 0. Filing a dispute is not a recovery.
