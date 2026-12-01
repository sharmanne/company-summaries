## Scores on the all split (50 companies)

| Metric | v0-baseline-single | v0-baseline | v1-facts | v2-trends |
|---|---|---|---|---|
| Summaries | 25 | 25 | 50 | 50 |
| Gold 'must' points mentioned | 88% (38/43) | 67% (16/24) | 88% (38/43) | 98% (42/43) |
| Gold 'should' points mentioned | 79% (27/34) | 70% (16/23) | 82% (28/34) | 71% (24/34) |
| High flags mentioned | 100% (19/19) | 79% (15/19) | 96% (23/24) | 100% (24/24) |
| High + medium flags mentioned | 84% (51/61) | 73% (45/62) | 91% (100/110) | 100% (110/110) |
| Numbers traced to the record | 100% (769/772) | 100% (497/498) | 100% (1074/1074) | 100% (620/620) |
| Summaries with an untraceable number | 3 | 1 | 0 | 0 |
| Summaries with a contradiction | 1 | 1 | 0 | 0 |
| Triage matches rules | n/a | n/a | 100% (50/50) | 100% (50/50) |
| Triage matches my label | n/a | n/a | 88% (22/25) | 100% (25/25) |
| Layout followed | n/a | n/a | 100% (50/50) | 100% (50/50) |
| Words, median (max) | 425 (567) | 147 (281) | 139 (235) | 103 (192) |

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
- **SYN-000511**: missed medium flag: weak_interest_cover; untraceable number: two
- **SYN-001253**: missed must: no FY2023 accounts; missed medium flag: missing_years
- **SYN-001560**: missed medium flag: weak_debt_service
- **SYN-001970**: missed must: no FY2023 accounts; missed medium flag: missing_years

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
- **SYN-000148**: missed high flag: loss_streak; missed medium flag: weak_debt_service; missed medium flag: equity_erosion
- **SYN-000923**: missed medium flag: weak_interest_cover
- **SYN-001085**: missed must: no major red flags
- **SYN-001253**: missed must: no FY2023 accounts; missed medium flag: missing_years
- **SYN-001294**: missed medium flag: weak_interest_cover; missed medium flag: weak_debt_service
- **SYN-001298**: missed medium flag: weak_interest_cover; missed medium flag: weak_debt_service
- **SYN-001455**: missed medium flag: weak_debt_service

### v1-facts
- **SYN-000545**: missed high flag: repeated_winding_up_petitions
- **SYN-001212**: missed medium flag: profit_decline
- **SYN-000397**: missed medium flag: large_recent_claim
- **SYN-000067**: missed must: losses growing each year; missed must: equity eroding (RM 31.2m to RM 17.6m); missed medium flag: equity_erosion
- **SYN-000148**: missed medium flag: equity_erosion
- **SYN-000640**: missed medium flag: large_recent_claim
- **SYN-000657**: missed medium flag: equity_erosion
- **SYN-001199**: missed must: losses in FY2022-23 before returning to profit in FY2024; missed medium flag: recovered_from_losses
- **SYN-001355**: missed medium flag: profit_decline
- **SYN-001618**: missed medium flag: equity_erosion
- **SYN-001894**: missed must: its court cases were all brought by it, none against it
- **SYN-001970**: missed must: its court cases were all brought by it, none against it

### v2-trends
- **SYN-000067**: missed must: losses growing each year

