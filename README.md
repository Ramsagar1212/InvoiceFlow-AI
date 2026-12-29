# InvoiceFlow AI

Local prototype for English invoices in INR. Start with synthetic files only.

## Run on this laptop

Run ./start.sh in this directory and open http://127.0.0.1:8765 . Stop with Ctrl+C. If already running, open the URL directly. No API key or subscription is required.

1. Open Import invoices and click Try sample invoice. Compare the results with Sample PDF.
2. Review and edit all seven fields. Blank cells are allowed. Check dates, vendor versus buyer GSTIN, currency and total in particular.
3. Download Excel. The sample should show GST 1800 and total 11800.
4. Select Save to history to move a reviewed invoice into the dashboard. Refresh clears only unsaved reviews. Downloaded spreadsheets remain on disk.

## Dashboard

Save requires a vendor, invoice number, invoice date and total in INR. Use YYYY-MM-DD dates. Leave unknown GST or GSTIN blank and use the missing details filter to find those entries. A supplied GSTIN must pass the local check. Enter zero only when GST is known to be zero.

The duplicate check compares invoice numbers ignoring case and whitespace within each April–March financial year. It matches supplier GSTINs when both are present, otherwise it uses the vendor name ignoring case and extra spaces. Check alternate vendor spellings manually. To correct a saved entry, keep the original file, delete the incorrect record after confirmation and reimport it.

Search by vendor, number or GSTIN. Date bounds include both endpoints. Filters apply to all cards, charts, history and the three Excel report sheets. Bars compare gross spend within each chart. Vendor totals group by normalized name, so identical names combine even across GSTINs. GST summaries add only recorded GST amounts and show missing counts. They do not calculate tax credits, separate tax components or prepare returns.

The unencrypted SQLite database at data/ledger.sqlite3 contains reviewed fields and metadata only. Original documents and OCR text are excluded. Stop the server before copying the database for a backup. Protect the database and downloaded reports. Set INVOICEFLOW_DB to use a different file. The dashboard loads all records locally and is intended for small personal ledgers.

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

## Managing businesses

Use **Manage businesses** to rename **My business** for your first client. **+ Add business** creates and selects a new empty ledger. Names must be unique. An optional business GSTIN identifies the client on reports and is separate from supplier GSTINs on purchases. Each nonblank business GSTIN must be unique, including archived profiles.

Choose **Active business** before importing. The tab remembers the selected business through refresh. Save or remove pending drafts before switching. Switching resets dashboard filters. Duplicate checks, searches, totals, history deletions and dashboard Excel reports apply only to the active business. The separate import batch download contains unsaved drafts.

To retire a profile, select it and choose **Manage businesses → Archive active business**. Keep one business active. Restore archived profiles from the same menu. Editing a profile changes the name and GSTIN on future downloads, including reports for earlier dates.

The first access migrates older invoices into **My business** in a single transaction. All businesses share data/ledger.sqlite3 and a single backup. The API now uses /clients/{client_id}/history for history operations. Reload old tabs after exporting any unsaved work. Anyone who can access this local app can switch businesses and restore archives. There are no individual logins or permissions.
