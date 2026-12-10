# Synthetic invoice evaluation

Twelve generated PDFs across three layouts. Each layout includes a clean
invoice, a total mismatch, a missing tax field, and an invalid date.
Expected values and validation issues are declared before extraction.

| Metric | Result |
| --- | ---: |
| invoice_id | 12/12 |
| issue_date | 12/12 |
| currency | 12/12 |
| subtotal | 12/12 |
| tax | 12/12 |
| total | 12/12 |
| All fields and exact issues | 12/12 |
| Missed reviews | 0/9 flagged cases |
| Unnecessary reviews | 0/3 clean cases |

| Layout | Scenario | Fields correct | Expected issues | Actual issues |
| --- | --- | ---: | --- | --- |
| standard | clean | 6/6 | None | None |
| standard | wrong total | 6/6 | total_mismatch | total_mismatch |
| standard | missing tax | 6/6 | missing_tax | missing_tax |
| standard | invalid date | 6/6 | invalid_issue_date | invalid_issue_date |
| eu-service | clean | 6/6 | None | None |
| eu-service | wrong total | 6/6 | total_mismatch | total_mismatch |
| eu-service | missing tax | 6/6 | missing_tax | missing_tax |
| eu-service | invalid date | 6/6 | invalid_issue_date | invalid_issue_date |
| tr-commercial | clean | 6/6 | None | None |
| tr-commercial | wrong total | 6/6 | total_mismatch | total_mismatch |
| tr-commercial | missing tax | 6/6 | missing_tax | missing_tax |
| tr-commercial | invalid date | 6/6 | invalid_issue_date | invalid_issue_date |

These results cover the supported synthetic layouts. Scanned documents,
unseen vendor templates and production accuracy are outside this evaluation.
