from app import app,run,io
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from tempfile import TemporaryDirectory
from pathlib import Path
client=TestClient(app)
pdf=client.get('/sample.pdf').content
def read(data):
    r=client.post('/extract',files={'file':('test',data)})
    print(r.status_code,r.text[:420],flush=True)
    return r.json()['values']
values=read(pdf)
assert values==['Blue Pine Studio','BP-1042','2026-12-12','2027-01-11','29AABCT1234F1ZM','1800.00','11800.00']
assert client.post('/extract',files={'file':('bad',b'bad')}).status_code==422
res=client.post('/export',json=[values,['=1+1']+values[1:]])
sheet=load_workbook(io.BytesIO(res.content)).active
assert sheet['A3'].data_type=='s' and sheet['G2'].value==11800
with TemporaryDirectory() as tmp:
    p=Path(tmp)/'sample.pdf'
    p.write_bytes(pdf)
    run('pdftoppm','-png','-singlefile',p,p)
    assert read(Path(str(p)+'.png').read_bytes())==values
print('Passed')

from gst import choose,status
from app import parse,Canvas,Image
vendor='29AABCT1234F1ZM'
buyer='07AAACP0001D1ZE'
assert choose('Buyer GSTIN: '+buyer)[0]==''
assert choose('GSTIN: '+vendor+'\nGSTIN: '+buyer)[0]==''
assert choose('Supplier GSTIN/UIN: 29 AABCT 1234 F 1 Z M\nBill To\nGSTIN: '+buyer)[0]==vendor
assert choose('G5T1N: 29AABCTI234F12M',True)[0]==vendor
assert choose('GSTIN: 29AABCT1234F17ZM',True)[0]==vendor
assert choose('GST No.:\n29-AABCT-1234-F1ZM')[0]==vendor
assert status(choose('GSTIN: 27ABCDE1234F1Z5')[0])=='checksum'
assert parse('Sold by: Green Co\nInv. # XY/42\nBill Date: 23-Dec-26\nPayment Due Date: 24.01.2027\nIGST @ 18%: Rs. 18\nNet Payable: 118')==['Green Co','XY/42','2026-12-23','2027-01-24','','18','118']
assert parse('Invoice No: A-33   Invoice Date: 21/01/2026\nCGST (9%): 9   SGST (9%): 9')[1:6]==['A-33','2026-01-21','','','18']
with TemporaryDirectory() as tmp:
    f=Path(tmp)/'layout.pdf'
    doc=Canvas(str(f),pagesize=(550,400))
    doc.setFont('Courier-Bold',15)
    for i,line in enumerate(['Supplier: Sample Works','GSTIN/UIN: '+buyer,'Bill No: BK-41','Bill To: Demo Buyer','GSTIN: '+vendor,'IGST: INR 45','Net Payable: INR 295']):
        doc.drawString(30,360-45*i,line)
    doc.save()
    run('pdftoppm','-r','130','-png','-singlefile',f,f)
    with Image.open(str(f)+'.png') as im:
        for fmt in ('JPEG','PDF'):
            out=io.BytesIO()
            im.save(out,fmt,quality=85)
            result=read(out.getvalue())
            assert result[4]==buyer and result[6]=='295',result
print('Layout and scan tests passed')
legacy,note=choose('GSTIN: 27ABCDE1234F17Z5',True,'GSTIN: 27ABCDE1234F1Z5')
assert legacy=='27ABCDE1234F1Z5' and status(legacy)=='checksum' and note
print('Original inconsistent scan handled with warning')
