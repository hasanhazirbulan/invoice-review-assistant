# Public sample PDF evaluation

Three publicly available fictional PDFs were downloaded on December 10, 2026.
Each original PDF was uploaded through the web endpoint into a temporary
SQLite database. The results were checked against the visible source fields
and then checked again after restarting the application with the same database.

| Sample | Invoice number | Invoice date | Currency | Subtotal | Tax | Total | Observed result |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| [Casoon Typst invoice](https://casoon.github.io/typst-business-templates/showcase/invoice-en.pdf) | DEMO-EN-2026-001 | 2026-10-26 | EUR | 2799.00 | 559.80 | 3358.80 | Validated, 6/6 fields matched |
| [FynePDF sample invoice](https://fynepdf.com/samples/sample-invoice.pdf) | SAMPLE-0042 | 2026-11-01 | USD | 5973.98 | 1194.80 | 7168.78 | Validated, 6/6 fields matched |
| [Parseur sample scan](https://parseur.com/samples/sample-invoice.pdf) | — | — | — | — | — | — | Pending review, no readable PDF text |

The scanned PDF is an expected fallback case. The application does not run
OCR. The source files were used for verification and are linked above.

## Input hashes

```text
d189efe0b3d0f37ad07144e7a5590eeeb2b98120d24cf06c75334f07de673500  casoon.pdf
bfbada88e3b3767474ff46af3a308c00c524b93eb5c99d75edf18c49b551d837  fyne.pdf
8c449961350122564e141a940ecfa3778afc7ca2ff2b9ce4a4788de8b87fa0d7  parseur.pdf
```
