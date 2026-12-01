## Scores on the test split (35 companies)

| Metric | v0-baseline | v1-facts | v2-trends |
|---|---|---|---|
| Summaries | 13 | 35 | 35 |
| Gold 'must' points mentioned | 33% (1/3) | 80% (12/15) | 100% (15/15) |
| Gold 'should' points mentioned | 60% (3/5) | 83% (10/12) | 75% (9/12) |
| High flags mentioned | 0% (0/1) | 100% (5/5) | 100% (5/5) |
| High + medium flags mentioned | 57% (13/23) | 90% (56/62) | 100% (62/62) |
| Numbers traced to the record | 100% (264/264) | 100% (721/721) | 100% (412/412) |
| Summaries with an untraceable number | 0 | 0 | 0 |
| Summaries with a contradiction | 0 | 0 | 0 |
| Triage matches rules | n/a | 100% (35/35) | 100% (35/35) |
| Triage matches my label | n/a | 80% (8/10) | 100% (10/10) |
| Layout followed | n/a | 100% (35/35) | 100% (35/35) |
| Words, median (max) | 142 (281) | 132 (184) | 103 (158) |

## Failures, per company

### v0-baseline
- **SYN-000148**: missed high flag: loss_streak; missed medium flag: weak_debt_service; missed medium flag: equity_erosion
- **SYN-000923**: missed medium flag: weak_interest_cover
- **SYN-001085**: missed must: no major red flags
- **SYN-001253**: missed must: no FY2023 accounts; missed medium flag: missing_years
- **SYN-001294**: missed medium flag: weak_interest_cover; missed medium flag: weak_debt_service
- **SYN-001298**: missed medium flag: weak_interest_cover; missed medium flag: weak_debt_service
- **SYN-001455**: missed medium flag: weak_debt_service

### v1-facts
- **SYN-000148**: missed medium flag: equity_erosion
- **SYN-000640**: missed medium flag: large_recent_claim
- **SYN-000657**: missed medium flag: equity_erosion
- **SYN-001199**: missed must: losses in FY2022-23 before returning to profit in FY2024; missed medium flag: recovered_from_losses
- **SYN-001355**: missed medium flag: profit_decline
- **SYN-001618**: missed medium flag: equity_erosion
- **SYN-001894**: missed must: its court cases were all brought by it, none against it
- **SYN-001970**: missed must: its court cases were all brought by it, none against it

### v2-trends

