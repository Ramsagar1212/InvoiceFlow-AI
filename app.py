import gst as ids
import io, re, subprocess, tempfile, threading
from datetime import datetime
from pathlib import Path
from decimal import Decimal
from fastapi import FastAPI, UploadFile, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from PIL import Image, ImageOps
from reportlab.pdfgen.canvas import Canvas

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
from history import router as history_router
app.include_router(history_router)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost','127.0.0.1','testserver'])
lock = threading.Lock()
Image.MAX_IMAGE_PIXELS = 16000000
fields = ['Vendor','Invoice number','Invoice date','Due date','GSTIN','GST (INR)','Total (INR)']

@app.get('/')
def home():
    return FileResponse('index.html')

@app.get('/ui.js')
def script():
    return FileResponse('ui.js',media_type='text/javascript')

@app.get('/sample.pdf')
def sample():
    data = io.BytesIO()
    c = Canvas(data, pagesize=(600,780))
    for i,line in enumerate(['TAX INVOICE','Vendor: Blue Pine Studio','Invoice No: BP-1042',
        'Invoice Date: 12/12/2026','Due Date: 11/01/2027','GSTIN: 29AABCT1234F1ZM',
        'Software services: INR 10,000.00','CGST: INR 900.00','SGST: INR 900.00',
        'Grand Total: INR 11,800.00','Synthetic data for demonstration only']):
        c.setFont('Helvetica-Bold' if i in (0,9) else 'Helvetica',16)
        c.drawString(50,705-i*52,line)
    c.save()
    return Response(data.getvalue(),media_type='application/pdf')

def parse(text):
    supplier_id=ids.choose(text)[0]
    text=re.sub(r'[ \t|]+(?=(?:invoice (?:no|number|date)|(?<!payment )due date|gstin|bill no|sgst|cgst|igst|grand total)\b)', '\n',text,flags=re.I)
    text=re.sub(r'(?im)^([ \t]*(?:vendor|supplier|seller|invoice no\.?|invoice date|due date|grand total)\s*:)\s*\n[ \t]*',r'\1 ',text)
    def get(label, value=r'.+'):
        match = re.search(r'^[ \t]*(?:'+label+r')[ \t]*[:#-]?[ \t]*('+value+r')[ \t]*$',text,re.I|re.M)
        return match[1].strip() if match else ''
    def money(label):
        val=get(r'(?:'+label+r')[ \t]*(?:\(?@?[ \t]*[0-9.]+[ \t]*%\)?)?[ \t]*:?[ \t]*(?:INR|Rs\.?|₹)?',r'[0-9][0-9,]*(?:\.\d{1,2})?')
        return val.replace(',','')
    def date(label):
        val=get(label)
        for fmt in ('%d/%m/%Y','%d-%m-%Y','%Y-%m-%d','%d %b %Y','%d %B %Y','%d-%b-%Y','%d.%m.%Y','%d-%b-%y'):
            try: return datetime.strptime(val,fmt).date().isoformat()
            except ValueError: pass
        return val
    gst=money('total gst|gst amount|gst|igst')
    a,b=money('cgst'),money('sgst')
    if not gst and a and b:
        gst=str(Decimal(a)+Decimal(b))
    return [get('vendor(?: name)?|supplier(?: name)?|seller(?: name)?|sold by|billed by|from'),
            get(r'invoice[ \t]*(?:number|no\.?|id|#)|inv[.]? *(?:no[.]?|#)|bill no\.?',r'[\w./-]+'),
            date('invoice date|bill date|dated|date'),date('due date|payment due date'),
            supplier_id,gst,
            money('grand total|total payable|invoice total|total amount|net payable|amount payable|net amount') or money('total|amount due')]

def run(*args):
    return subprocess.run(args,capture_output=True,timeout=60,check=True).stdout.decode('utf8','replace')

def extract(data, folder):
    src=folder/'input'
    src.write_bytes(data)
    if data.startswith(b'%PDF'):
        pages=re.search(r'^Pages:\s+(\d+)',run('pdfinfo',src),re.M)
        if not pages or not 1<=int(pages[1])<=5:
            raise HTTPException(422,'Use a PDF with 1–5 pages.')
        raw=run('pdftotext','-layout',src,'-')
        if all(len(p.strip())>30 for p in raw.rstrip('\f').split('\f')):
            return raw,'PDF text',''
        run('pdftoppm','-scale-to','1800','-png',src,folder/'page')
    else:
        with Image.open(src,formats=['PNG','JPEG']) as image:
            image.thumbnail((2000,2000))
            ImageOps.exif_transpose(image).save(folder/'page.png')
    paths=sorted(folder.glob('page*.png'))
    text=run('node','ocr.cjs',*paths)
    alternate=''
    if ids.status(ids.choose(text)[0])!='ok':
        # Retry only when needed. Keep the primary text for other fields.
        retry=[]
        for path in paths:
            with Image.open(path) as image:
                gray=ImageOps.autocontrast(image.convert('L'))
                scale=(1150 if max(gray.size)>1450 else 1950)/max(gray.size)
                target=path.with_suffix('.retry.png')
                gray.resize(tuple(max(1,round(n*scale)) for n in gray.size),Image.Resampling.LANCZOS).save(target)
                retry.append(target)
        try:
            alternate=run('node','ocr.cjs',*retry)
        except subprocess.SubprocessError:
            pass
    return text or alternate,'Local OCR',alternate

@app.post('/extract')
def process(file: UploadFile):
    if not file.size or file.size>10*1024**2:
        raise HTTPException(413,'Choose a nonempty file up to 10 MB.')
    try:
        with lock, tempfile.TemporaryDirectory() as tmp:
            text,mode,alternate=extract(file.file.read(),Path(tmp))
            if not text.strip(): raise HTTPException(422,'No readable text found.')
            values=parse(text)
            values[4],note=ids.choose(text,mode=='Local OCR',alternate)
            return dict(values=values,text=text[:30000],mode=mode,gstNote=note,
                        gstStatus=ids.status(values[4]),retryText=alternate[:30000])
    except (OSError,ValueError,subprocess.SubprocessError,Image.DecompressionBombError):
        raise HTTPException(422,'Cannot read this file. Try an unlocked PDF or a smaller, clearer image.')

@app.post('/export')
def export(rows:list[list[str]]):
    if not 1<=len(rows)<=100: raise HTTPException(422,'Expected 1–100 invoices.')
    wb=Workbook()
    sheet=wb.active
    sheet.title='Invoices'
    sheet.freeze_panes='B2'
    sheet.append(fields)
    for cell in sheet[1]:
        cell.font=Font(color='FFFFFF',bold=True)
        cell.fill=PatternFill('solid',fgColor='12554B')
        sheet.column_dimensions[cell.column_letter].width=26
    for i,row in enumerate(rows,2):
        if len(row)!=7: raise HTTPException(422,'Invalid row.')
        for j,v in enumerate(row,1):
            cell=sheet.cell(i,j)
            if j>=6 and v:
                if not re.fullmatch(r'\d{1,12}(?:\.\d{1,2})?',v): raise HTTPException(422,'Check currency amounts.')
                cell.value=Decimal(v)
                cell.number_format='#,##0.00'
            else:
                cell.value=re.sub(r'[\x00-\x1f]',' ',v)[:500]
                cell.data_type='s'
    sheet.auto_filter.ref=sheet.dimensions
    out=io.BytesIO()
    wb.save(out)
    return Response(out.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
