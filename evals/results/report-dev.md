## Scores on the dev split (15 companies)

| Metric | v0-baseline-single | v0-baseline | v1-facts | v2-trends |
|---|---|---|---|---|
| Summaries | 15 | 12 | 15 | 15 |
| Gold 'must' points mentioned | 89% (25/28) | 71% (15/21) | 93% (26/28) | 96% (27/28) |
| Gold 'should' points mentioned | 86% (19/22) | 72% (13/18) | 82% (18/22) | 68% (15/22) |
| High flags mentioned | 100% (19/19) | 83% (15/18) | 95% (18/19) | 100% (19/19) |
| High + medium flags mentioned | 88% (42/48) | 82% (32/39) | 92% (44/48) | 100% (48/48) |
| Numbers traced to the record | 100% (457/459) | 100% (233/234) | 100% (353/353) | 100% (208/208) |
| Summaries with an untraceable number | 2 | 1 | 0 | 0 |
| Summaries with a contradiction | 1 | 1 | 0 | 0 |
| Triage matches rules | n/a | n/a | 100% (15/15) | 100% (15/15) |
| Triage matches my label | n/a | n/a | 93% (14/15) | 100% (15/15) |
| Layout followed | n/a | n/a | 100% (15/15) | 100% (15/15) |
| Words, median (max) | 425 (567) | 186 (224) | 153 (235) | 127 (192) |

## Failures, per company

### v0-baseline-single
- **SYN-000545**: contradiction: says 'Five pending', but the record has [0, 1, 3, 4] pending cases; contradiction: makes the vetting decision for the team instead of informing it
- **SYN-001212**: missed medium flag: profit_decline
- **SYN-000451**: missed medium flag: weak_debt_service
- **SYN-000286**: missed must: no FY2023 accounts; missed medium flag: missing_years
- **SYN-000397**: missed must: no FY2023 accounts; missed medium flag: missing_years; missed medium flag: large_recent_claim
- **SYN-001158**: missed medium flag: weak_debt_service
- **SYN-000067**: untraceable number: 29
- **SYN-000029**: missed must: no major red flags
- **SYN-000476**: untraceable number: 19

### v0-baseline
- **SYN-000545**: missed high flag: repeated_winding_up_petitions
- **SYN-001212**: contradiction: says 'Two winding-up petitions in 2021', but the record has [1] winding-up petitions
- **SYN-001569**: untraceable number: 100
- **SYN-000451**: missed must: loss-making in all three years; missed high flag: loss_streak
- **SYN-001203**: missed must: no financial statements on record; missed high flag: no_financials
- **SYN-000286**: missed must: no FY2023 accounts; missed medium flag: missing_years
- **SYN-000397**: missed must: no FY2023 accounts; missed medium flag: missing_years; missed medium flag: large_recent_claim
- **SYN-001158**: missed must: new company with one year of accounts; missed medium flag: weak_debt_service
- **SYN-000029**: missed must: no major red flags

### v1-facts
- **SYN-000545**: missed high flag: repeated_winding_up_petitions
- **SYN-001212**: missed medium flag: profit_decline
- **SYN-000397**: missed medium flag: large_recent_claim
- **SYN-000067**: missed must: losses growing each year; missed must: equity eroding (RM 31.2m to RM 17.6m); missed medium flag: equity_erosion

### v2-trends
- **SYN-000067**: missed must: losses growing each year

