"""Local invoice ledger. Amounts are stored and summed in integer paise."""
import io
import os
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import BaseModel

from gst import status

router = APIRouter(prefix="/clients")
DB = Path(os.getenv("INVOICEFLOW_DB", Path(__file__).parent / "data" / "ledger.sqlite3"))


@contextmanager
def database():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not DB.exists():
        DB.touch(mode=0o600, exist_ok=True)
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        with conn:
            if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
                conn.execute("BEGIN IMMEDIATE")
                if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
                    migrate(conn)
                conn.commit()
            yield conn
    finally:
        conn.close()


def migrate(db):
    db.execute("""CREATE TABLE clients (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE,
        gstin TEXT NOT NULL DEFAULT '', archived INTEGER NOT NULL DEFAULT 0)""")
    db.execute("CREATE UNIQUE INDEX client_gst ON clients(gstin) WHERE gstin <> ''")
    db.execute("INSERT INTO clients(id,name,name_key) VALUES(1,'My business','my business')")
    legacy = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='invoices'").fetchone()
    if legacy:
        db.execute("ALTER TABLE invoices RENAME TO old_invoices")
    db.execute("""CREATE TABLE invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_id INTEGER NOT NULL REFERENCES clients(id),
        vendor TEXT NOT NULL, vendor_key TEXT NOT NULL,
        number TEXT NOT NULL, number_key TEXT NOT NULL,
        issued TEXT NOT NULL, due TEXT NOT NULL, fy INTEGER NOT NULL,
        gstin TEXT NOT NULL, gst INTEGER, total INTEGER NOT NULL,
        saved TEXT DEFAULT CURRENT_TIMESTAMP)""")
    if legacy:
        db.execute("""INSERT INTO invoices
            SELECT id,1,vendor,vendor_key,number,number_key,issued,due,fy,gstin,gst,total,saved
            FROM old_invoices""")
        db.execute("DROP TABLE old_invoices")
    db.execute("CREATE INDEX lookup ON invoices(client_id,fy,number_key)")
    db.execute("PRAGMA user_version=1")


class Business(BaseModel):
    name: str
    gstin: str = ''


def active_client(db, client_id):
    row = db.execute("SELECT * FROM clients WHERE id=? AND archived=0", (client_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Business unavailable. Check whether it was archived.')
    return row


@router.get('')
def list_clients(response: Response):
    response.headers['Cache-Control'] = 'no-store'
    with database() as db:
        return [dict(r) for r in db.execute(
            "SELECT id,name,gstin,archived FROM clients ORDER BY archived,name_key")]


@router.post('')
def create_client(profile: Business):
    return write_client(profile, None)


@router.put('/{client_id}')
def update_client(client_id: int, profile: Business):
    return write_client(profile, client_id)


def write_client(profile, client_id):
    name = ' '.join(profile.name.split())
    gstin = profile.gstin.strip().upper()
    if not 1 <= len(name) <= 100 or re.search(r'[\x00-\x1f]', name):
        raise HTTPException(422, 'Enter a business name of up to 100 characters.')
    if gstin and status(gstin) != 'ok':
        raise HTTPException(422, 'Check the business GSTIN or leave it blank.')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        values = (name, norm(name), gstin)
        try:
            if client_id is None:
                client_id = db.execute("INSERT INTO clients(name,name_key,gstin) VALUES(?,?,?)",
                                       values).lastrowid
            else:
                active_client(db, client_id)
                db.execute("UPDATE clients SET name=?,name_key=?,gstin=? WHERE id=?",
                           (*values, client_id))
        except sqlite3.IntegrityError:
            raise HTTPException(409, 'Name or GSTIN already used. Check archived businesses too.')
        return {'id': client_id}


@router.put('/{client_id}/archive')
def archive_client(client_id: int, archived: bool):
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        if archived and not db.execute("SELECT 1 FROM clients WHERE archived=0 AND id<>?",
                                       (client_id,)).fetchone():
            raise HTTPException(409, 'Keep at least one active business.')
        if not db.execute("UPDATE clients SET archived=? WHERE id=?", (archived, client_id)).rowcount:
            raise HTTPException(404, 'Business unavailable.')
        return {'id': client_id}


def norm(s):
    return ' '.join(unicodedata.normalize('NFKC', s).casefold().split())


def day(s):
    try:
        if date.fromisoformat(s).isoformat()==s:
            return s
    except ValueError:
        pass
    raise HTTPException(422, 'Use a valid invoice date and optional due date in YYYY-MM-DD format.')


def amount(s):
    if not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,2})?', s):
        raise HTTPException(422, 'Enter a nonnegative amount with up to two decimal places.')
    return int(Decimal(s)*100)


class Entry(BaseModel):
    values: list[str]


@router.post('/{client_id}/history')
def save(client_id:int, entry: Entry):
    if len(entry.values)!=7 or any(len(s)>300 or re.search(r'[\x00-\x1f]',s) for s in entry.values):
        raise HTTPException(422,'Check invoice fields and remove control characters.')
    vendor, number, issued, due, tin, tax, gross = (s.strip() for s in entry.values)
    if not vendor or not number:
        raise HTTPException(422,'Enter the vendor and invoice number.')
    issued=day(issued)
    if due:
        day(due)
    tin=tin.upper()
    if tin and status(tin)!='ok':
        raise HTTPException(422,'Correct the supplier GSTIN or leave it blank for review.')
    total=amount(gross)
    gst=amount(tax) if tax else None
    if gst is not None and gst>total:
        raise HTTPException(422,'GST cannot exceed the invoice total.')
    fy=int(issued[:4])-int(issued[5:7]<'04')
    vk=norm(vendor)
    nk=norm(number).replace(' ','')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        active_client(db, client_id)
        existing=db.execute("""SELECT vendor,number,issued FROM invoices
            WHERE client_id=? AND fy=? AND number_key=? AND
            ((gstin<>'' AND gstin=?) OR ((gstin='' OR ?='') AND vendor_key=?))""",
            (client_id,fy,nk,tin,tin,vk)).fetchone()
        if existing:
            raise HTTPException(409,f"Already saved: {existing['vendor']} · {existing['number']} · {existing['issued']}.")
        row=db.execute("""INSERT INTO invoices
            (client_id,vendor,vendor_key,number,number_key,issued,due,fy,gstin,gst,total)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(client_id,vendor,vk,number,nk,issued,due,fy,tin,gst,total))
        return {'id':row.lastrowid}


@router.delete('/{client_id}/history/{key}')
def remove(client_id:int, key:int):
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        active_client(db, client_id)
        if not db.execute('DELETE FROM invoices WHERE id=? AND client_id=?',(key,client_id)).rowcount:
            raise HTTPException(404,'Invoice no longer exists.')
    return {'removed':key}


def summarize(rows):
    groups={}
    for r in rows:
        for group,key in [('overall','All'),('months',r['issued'][:7]),('vendors',r['vendor_key'])]:
            item=groups.setdefault(group,{}).setdefault(key,dict(
                label=r['vendor'] if group=='vendors' else key,count=0,total=0,gst=0,missing=0,no_id=0))
            item['count']+=1
            item['total']+=r['total']
            item['gst']+=r['gst'] or 0
            item['missing']+=int(r['gst'] is None)
            item['no_id']+=int(not r['gstin'])
    result={k:list(groups.get(k,{}).values()) for k in ('overall','months','vendors')}
    result['vendors'].sort(key=lambda v:-v['total'])
    return result


@router.get('/{client_id}/history')
def history(client_id:int,response: Response,q:str='',start:str='',end:str='',vendor:str='',review:bool=False,xlsx:bool=False):
    if start: day(start)
    if end: day(end)
    if start and end and start>end:
        raise HTTPException(422,'The start date must be on or before the end date.')
    with database() as db:
        db.execute('BEGIN')
        business = active_client(db, client_id)
        records=[dict(r) for r in db.execute("""SELECT id,vendor,vendor_key,number,issued,due,gstin,gst,total
            FROM invoices WHERE client_id=? ORDER BY issued DESC,id DESC""",(client_id,))]
    options={r['vendor_key']:r['vendor'] for r in records}
    query=norm(q)
    rows=[r for r in records if (not vendor or vendor==r['vendor_key'])
          and (not review or r['gst'] is None or not r['gstin'])
          and start<=r['issued'] and (not end or r['issued']<=end)
          and query in norm(' '.join([r['vendor'],r['number'],r['gstin']]))]
    stats=summarize(rows)
    headers={'Cache-Control':'no-store'}
    if xlsx:
        return workbook(rows,stats,headers,business)
    response.headers.update(headers)
    return dict(rows=rows,options=sorted(options.items()),**stats)


def workbook(rows,stats,headers,business):
    book=Workbook()
    book.remove(book.active)
    def sheet(title,labels,records,currency):
        ws=book.create_sheet(title)
        ws.append([*labels, 'Business', 'Business GSTIN'])
        for c in ws[1]:
            c.font=Font(bold=True,color='FFFFFF')
            c.fill=PatternFill('solid',fgColor='105749')
            ws.column_dimensions[get_column_letter(c.column)].width=30 if c.column==1 else 21
        for i,record in enumerate(records,2):
            for j,v in enumerate([*record,business['name'],business['gstin']],1):
                cell=ws.cell(i,j)
                if j in currency and v is not None:
                    cell.value=Decimal(v)/100
                    cell.number_format='#,##0.00'
                else:
                    cell.value=v
                    if isinstance(v,str): cell.data_type='s'
        ws.freeze_panes='B2'
        ws.auto_filter.ref=ws.dimensions
    sheet('Invoices',['Vendor','Invoice number','Invoice date','Due date','Supplier GSTIN','GST (INR)','Total (INR)'],
          ([r[k] for k in ('vendor','number','issued','due','gstin','gst','total')] for r in rows),{6,7})
    for group,title,first in [('months','Monthly GST','Month'),('vendors','Vendor totals','Vendor')]:
        sheet(title,[first,'Invoices','Gross (INR)','Known GST (INR)','Missing GST','Missing GSTIN'],
              ([r[k] for k in ('label','count','total','gst','missing','no_id')] for r in stats[group]),{3,4})
    output=io.BytesIO()
    book.save(output)
    slug = re.sub('[^a-zA-Z0-9]+', '-', business['name']).strip('-')[:55]
    filename = f"InvoiceFlow-{business['id']}-{slug or 'report'}.xlsx"
    return Response(output.getvalue(),headers={**headers,'Content-Disposition':f'attachment; filename="{filename}"'},
                    media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
