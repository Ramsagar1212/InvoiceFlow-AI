from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from app import app
import history
import sqlite3


def run():
    client = TestClient(app)
    sample = ['Pine Studio', 'A-1', '2026-03-31', '', '29AABCT1234F1ZM', '18.10', '118.10']

    def post(*values):
        return client.post('/clients/1/history', json={'values': values})

    def report(**params):
        return client.get('/clients/1/history', params=params).json()

    assert not report()['rows']
    for idx, bad in [(0,''), (1,''), (2,'2026-02-30'), (4,'INVALID'), (5,'119'), (6,'0.123')]:
        invalid = sample.copy()
        invalid[idx] = bad
        assert post(*invalid).status_code == 422
    with ThreadPoolExecutor(2) as executor:
        attempts = list(executor.map(lambda _: post(*sample).status_code, range(2)))
    assert sorted(attempts) == [200,409]
    assert post('Different spelling','a- 1',*sample[2:]).status_code == 409
    assert post(' PINE  studio ','a-1',sample[2],'','','','99').status_code == 409
    assert post(*sample[:2],'2026-04-01',*sample[3:]).is_success
    key = post('=1+1','A-1',sample[2],'','','','10.01').json()['id']
    assert post('PINE studio','A-2',sample[2],'',sample[4],'0','0.01').is_success
    data = report()
    assert data['overall'] == [dict(label='All',count=4,total=24622,gst=3620,missing=1,no_id=1)]
    assert [r['total'] for r in data['months']] == [11810,12812]
    assert [r['total'] for r in data['vendors']] == [23621,1001]
    assert len(report(review=True)['rows']) == 1
    assert len(report(q='aabct',vendor='pine studio',start=sample[2],end=sample[2])['rows']) == 2
    assert not report(q='xyz')['overall']
    assert client.get('/clients/1/history?start=2026-04-01&end=2026-03-01').status_code == 422
    book = load_workbook(BytesIO(client.get('/clients/1/history?xlsx=true&review=true').content))
    assert book.sheetnames == ['Invoices','Monthly GST','Vendor totals']
    assert book.active.max_row == 2 and book.active['A2'].data_type == 's'
    assert book.active['F2'].value is None and book['Monthly GST']['C2'].value == 10.01
    assert client.delete(f'/clients/1/history/{key}').is_success
    assert not report(review=True)['rows']
    assert client.get('/history').status_code == 404
    assert client.get('/clients/99/history').status_code == 404
    assert client.put('/clients/1/archive?archived=true').status_code == 409
    assert client.put('/clients/1', json={'name':'First client'}).is_success
    second = {'name':'Second client', 'gstin':'07AAACP0001D1ZE'}
    assert client.post('/clients', json=second).json()['id'] == 2
    assert client.post('/clients', json={'name':' SECOND  Client '}).status_code == 409
    assert client.post('/clients', json={**second,'name':'Other'}).status_code == 409
    path = '/clients/2/history'
    assert client.get(path).json()['options'] == []
    assert client.post(path, json={'values':sample}).is_success
    assert client.post(path, json={'values':sample}).status_code == 409
    first_key = report()['rows'][0]['id']
    assert client.delete(f'{path}/{first_key}').status_code == 404
    assert len(report()['rows']) == 3
    for group in ['months','vendors','overall']:
        assert client.get(path).json()[group][0]['total'] == 11810
    export = client.get(path+'?xlsx=true')
    assert 'Second-client' in export.headers['content-disposition']
    for sheet in load_workbook(BytesIO(export.content)):
        assert sheet.max_row == 2
        assert [c.value for c in sheet[2][-2:]] == list(second.values())
    assert client.put('/clients/2/archive?archived=true').is_success
    assert client.get(path).status_code == 404
    assert client.post(path,json={'values':sample}).status_code == 404
    assert client.put('/clients/2/archive?archived=false').is_success
    assert len(client.get(path).json()['rows']) == 1
    print('History and business separation tests passed')


def legacy():
    with sqlite3.connect(history.DB) as db:
        db.execute("""CREATE TABLE invoices(id INTEGER PRIMARY KEY, vendor,vendor_key,
            number,number_key,issued,due,fy,gstin,gst,total,saved)""")
        db.execute("""INSERT INTO invoices VALUES
            (42,'Older','older','X','x','2025-01-01','',2024,'',NULL,901,'2025-02-01')""")
    client = TestClient(app)
    assert client.get('/clients').json()[0]['id'] == 1
    assert client.get('/clients/1/history').json()['rows'][0]['id'] == 42
    with sqlite3.connect(history.DB) as db:
        assert db.execute('SELECT client_id,total,saved FROM invoices').fetchall() == [(1,901,'2025-02-01')]
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
    print('Legacy migration passed')


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        history.DB = Path(folder)/'ledger.sqlite3'
        run()
        history.DB = Path(folder)/'old.sqlite3'
        legacy()
