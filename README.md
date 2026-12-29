# InvoiceFlow AI

Local prototype for English invoices in INR. Start with synthetic files only.

## Run on this laptop

Run ./start.sh in this directory and open http://127.0.0.1:8765 . Stop with Ctrl+C. If already running, open the URL directly. No API key or subscription is required.

1. Click Try sample invoice. Compare the results with Sample PDF.
2. Review and edit all seven fields. Blank cells are allowed. Check dates, vendor versus buyer GSTIN, currency and total in particular.
3. Download Excel. The sample should show GST 1800 and total 11800.
4. Refresh to clear the browser results. Downloaded spreadsheets remain on disk.

## Setup on another Ubuntu system

Requires Python 3.14 with venv, Node 24, npm and poppler-utils. Initial dependency installation requires internet.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    npm ci
    npm run build
    npm test
    ./start.sh

React is bundled locally. FastAPI uses Poppler for PDF text or rasterization, Tesseract.js with bundled English model for OCR, field matching in app.py and openpyxl for Excel. No cloud inference or language model. npm run build after changing ui.jsx. Restart after changing Python code.

## Limits

One invoice per file. No line item reconciliation, GST filing checks or guaranteed extraction. Day-first dates assumed. Unusual layouts and scanned identifiers can be wrong. Keep on loopback and use trusted samples. This development server is not hardened for untrusted uploads or multi-user deployment. Temporary processing files are removed after each request in normal operation. Do not use confidential client data until security, accuracy and retention requirements have been reviewed.

## Supplier GSTIN review

Scans with missing or suspect supplier GSTINs get a second local OCR pass at another resolution. Compare both text readings in the review panel. The parser recognizes GSTIN/UIN and GST No., ignores explicit buyer sections, and checks standard PAN-based identifiers using a local Luhn mod 36 checksum. This does not verify registration, supplier identity or tax compliance. A unique OCR repair can be suggested with a warning. A literal reading with a bad checksum can still be exported, so review warnings first. Ambiguous readings may remain blank. Multi-column layouts, unusual ID types and poor scans require manual review.
