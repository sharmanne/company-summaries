## Scores on the held-out split (10 companies)

| Metric | v0-baseline-single | v0-baseline | v1-facts | v2-trends |
|---|---|---|---|---|
| Summaries | 10 | 3 | 10 | 10 |
| Gold 'must' points mentioned | 87% (13/15) | 33% (1/3) | 80% (12/15) | 100% (15/15) |
| Gold 'should' points mentioned | 67% (8/12) | 60% (3/5) | 83% (10/12) | 75% (9/12) |
| High flags mentioned | n/a | n/a | n/a | n/a |
| High + medium flags mentioned | 69% (9/13) | 50% (1/2) | 92% (12/13) | 100% (13/13) |
| Numbers traced to the record | 100% (312/313) | 100% (64/64) | 100% (188/188) | 100% (103/103) |
| Summaries with an untraceable number | 1 | 0 | 0 | 0 |
| Summaries with a contradiction | 0 | 0 | 0 | 0 |
| Triage matches rules | n/a | n/a | 100% (10/10) | 100% (10/10) |
| Triage matches my label | n/a | n/a | 80% (8/10) | 100% (10/10) |
| Layout followed | n/a | n/a | 100% (10/10) | 100% (10/10) |
| Words, median (max) | 424 (559) | 131 (149) | 130 (184) | 102 (130) |

## Failures, per company

### v0-baseline-single
- **SYN-000511**: missed medium flag: weak_interest_cover; untraceable number: two
- **SYN-001253**: missed must: no FY2023 accounts; missed medium flag: missing_years
- **SYN-001560**: missed medium flag: weak_debt_service
- **SYN-001970**: missed must: no FY2023 accounts; missed medium flag: missing_years

### v0-baseline
- **SYN-001085**: missed must: no major red flags
- **SYN-001253**: missed must: no FY2023 accounts; missed medium flag: missing_years

### v1-facts
- **SYN-001199**: missed must: losses in FY2022-23 before returning to profit in FY2024; missed medium flag: recovered_from_losses
- **SYN-001894**: missed must: its court cases were all brought by it, none against it
- **SYN-001970**: missed must: its court cases were all brought by it, none against it

### v2-trends

