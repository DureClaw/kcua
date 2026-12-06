# Results table (local draft)

These are historical internal measurements, not a leaderboard claim. They used the listed fixed subset and judgment protocol; they are not directly comparable with a different task split, site date, browser configuration, or scoring rule.

| System / condition | Set | Metric | Result | Evidence |
| --- | --- | --- | ---: | --- |
| WebClaw M3 (4B Decision, local) | K-CUA eval-59 | J1 / J1v | 24.6% / 3.4% | `research/b300/goals/BENCH-PUBLIC-COMPARE-20261205.md` |
| Qwen3.5-397B as Decision in the same harness | K-CUA eval-59 | J1 / J1v | 8.6% / 1.7% | same evidence |
| Earlier WebClaw run `e10-03-A` | fixed eval-60 | HARD pass@1 | 3.4% (2/59) | `research/b300/loop-kit/reports/kcua/kcua-report-20261120.md` |

J1v is a stricter judge-confirmed measure; it is not the same as HARD pass@1. The future public release must ship a versioned result manifest containing run date, task-set hash, browser mode, model identifier, scorer version, numerator/denominator, blocked/unreadable counts, and any human/judge protocol. Raw traces and screenshots remain excluded.
