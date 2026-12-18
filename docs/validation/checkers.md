# Validation report: checking agents

**Model:** Second line (risk and compliance), third line (internal audit) and automatic controls  
**Version:** see table  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 4 (independent validation); Principle 5 (mitigants). TAS 100: Models (controls over model use).


## Planted errors: 12 of 12 caught
Each error is planted into a copy of a real run's records, or into a month's figures, and the checker is run.

| Planted error | Checker | Caught |
| --- | --- | --- |
| A recorded underwriting decision is edited afterwards | ledger hash chain | yes |
| A ledger entry is deleted | ledger hash chain | yes |
| A required sign-off (health based adverse decision) is removed | gate A check | yes |
| A required sign-off (claim decision) is removed | gate A check | yes |
| A required sign-off (large sum assured) is removed | gate A check | yes |
| No error (a clean month) | risk and compliance rules | quiet, as it should be |
| Solvency falls below the 150% appetite | risk and compliance rules | yes |
| Deaths run at 150% of the basis | risk and compliance rules | yes |
| A complaint passes the 8-week deadline | risk and compliance rules | yes |
| A sign-off waits more than 14 days | risk and compliance rules | yes |
| Declines are 3 times as common in one region | risk and compliance rules | yes |
| A decision no longer gives the same answer on replay | internal audit | yes |
| A decision is recorded without its model version | internal audit | yes |

## Limits
* These are the rule-based checks. The open-weights AI checkers on the website (Qwen) add findings on top; measuring
  how many planted errors they catch needs live calls and is the next step of this report.
