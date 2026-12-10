# Gemini extraction comparison

Model: `gemini-3.5-flash-lite`. One live request per generated synthetic invoice.
Both extraction paths use the same local validation rules.

| Layout | Poppler fields | Gemini fields | Expected issues | Poppler issues | Gemini issues |
| --- | ---: | ---: | --- | --- | --- |
| standard | 6/6 | 6/6 | None | None | None |
| eu-service | 6/6 | 6/6 | None | None | None |
| tr-commercial | 6/6 | 6/6 | total_mismatch | total_mismatch | total_mismatch |

This smoke comparison covers three text-based templates. It does not
measure scanned invoices, unseen layouts, or model consistency across repeated runs.
