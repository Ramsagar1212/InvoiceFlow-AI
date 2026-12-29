"""Local supplier GSTIN extraction for standard PAN-based identifiers."""
import re
from stdnum import luhn

ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
FORMAT = re.compile(r'[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[A-Z0-9]')
ROLE = re.compile(r"\b(SUPPLIER|VENDOR|SELLER|SOLD BY|BILL FROM|BUYER|CUSTOMER|RECIPIENT|BILL(?:ED)? TO|SHIP(?:PED)? TO|CONSIGNEE)\b")
LABEL = re.compile(r"\bG[5S]T\s*(?:[I1L]N(?:\s*/\s*UIN)?|REG(?:ISTRATION)?\.?|NO\.?)\s*(?:NO\.?|NUMBER)?\s*[:.#=|–-]*\s*")
TOKEN = re.compile(r'([A-Z0-9](?:[ \t-]*[A-Z0-9]){14,15})(?![A-Z0-9])')
DIGITS = str.maketrans('OQILZSBG','00112586')
LETTERS = str.maketrans('012568','OIZSGB')

def status(value):
    if not value:
        return 'missing'
    if not FORMAT.fullmatch(value):
        return 'format'
    return 'ok' if luhn.is_valid(value, ALPHABET) else 'checksum'

def repairs(raw):
    # Never invent a checksum or replace a plausible character just to pass it.
    variants = [raw]
    if len(raw)==16:
        variants = [raw[:i]+raw[i+1:] for i in range(16)]
    for v in variants:
        chars=list(v)
        for i in range(12):
            chars[i]=v[i].translate(DIGITS if i in (0,1,7,8,9,10) else LETTERS)
        if chars[13] in '27':
            chars[13]='Z'
        fixed=''.join(chars)
        if sum(a!=b for a,b in zip(v,fixed))<=2 and status(fixed)=='ok':
            yield fixed

def readings(text):
    role=0
    lines=text.upper().splitlines()
    for i,line in enumerate(lines):
        if not line.strip():
            continue
        events=sorted([*ROLE.finditer(line),*LABEL.finditer(line)],key=lambda m:m.start())
        for event in events:
            if event.re is ROLE:
                role=1 if event[1] in ('SUPPLIER','VENDOR','SELLER','SOLD BY','BILL FROM') else -1
                continue
            tail=line[event.end():].strip()
            if not tail and i+1<len(lines):
                tail=lines[i+1].strip()
            # Keep same-line invoice labels out of the identifier.
            tail=re.split(r'\s+(?=[A-Z]{2,}\s*[:#]|INVOICE\b|BUYER\b|CUSTOMER\b|SUPPLIER\b)',tail)[0]
            m=TOKEN.match(tail)
            if m and role>=0:
                value=re.sub('[^A-Z0-9]','',m[1])
                if len(value)==16 and re.match(r'^\S{15}\s',tail):
                    value=value[:15]
                yield role,value

def choose(text,ocr=False,alternate=''):
    found=list(readings(text))+list(readings(alternate))
    if not found:
        return '', 'No clear supplier GSTIN. Check the original.'
    best=max(role for role,_ in found)
    raw={v for role,v in found if role==best}
    valid={v for v in raw if status(v)=='ok'}
    if ocr and not valid:
        valid={v for value in raw for v in repairs(value)}
    if len(valid)==1:
        result=valid.pop()
        note='' if raw=={result} else 'OCR readings differed or were corrected. Verify the GSTIN against the original.'
        return result,note
    formatted={v for v in raw if FORMAT.fullmatch(v)}
    if len(formatted)==1 and not valid:
        candidate=formatted.pop()
        # Display a literal 15-character reading only if any longer readings
        # agree after dropping a single surplus character. Never fix its check digit.
        if all(v==candidate or (len(v)==16 and any(v[:i]+v[i+1:]==candidate for i in range(16))) for v in raw):
            return candidate, 'Verify the original before exporting. The printed value may contain an error.'
    return '', 'Uncertain supplier GSTIN. Check these readings: '+', '.join(sorted(raw)[:4])
