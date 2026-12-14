"""SK-038 narrow, exact-span identifier overlay; no identity or approval."""
import re
# Own-series names are explicit. Parenthesized markers are retained but do not
# supply a court or jurisdiction on their own.
H=r'[ \t]*'
HEAD=(r'(?:Crl\.?'+H+r'A\.?|Criminal[ \t]+Appeals?|C'+H+r'\.'+H+r'C\.?|S'+H+r'\.'+H+r'T\.?)'
      +H+r'(?:\([A-Za-z]{1,10}\)'+H+r'\.?'+H+r')?')
NUM=r'[0-9]{1,9}'
YEAR=r'(?:19|20)[0-9]{2}'
SEP=r'[ \t]*(?:&|,|and)[ \t]*'
SINGLE=re.compile(r'(?<![\w./-])(?P<head>'+HEAD+r'No\.?'+H+r'[:#]?'+H+r')(?P<n>'+NUM+r')'+H+r'(?:/|of[ \t]+)'+H+r'(?P<y>'+YEAR+r')(?![\w/-]|\.\d)',re.I)
SHARED=re.compile(r'(?<![\w./-])(?P<head>'+HEAD+r'Nos\.?'+H+r')(?P<nums>'+NUM+r'(?:'+SEP+NUM+r'){1,8})[ \t]+of[ \t]+(?P<y>'+YEAR+r')(?![\w/-]|\.\d)',re.I)
SPLIT=re.compile(r'(?<![\w./-])(?P<head>'+HEAD+r'Nos\.?'+H+r')(?P<nums>'+NUM+H+r'/'+H+YEAR+r'(?:'+SEP+NUM+H+r'/'+H+YEAR+r'){1,8})(?![\w/-]|\.\d)',re.I)
# Require a printed file cue plus a multi-component identifier, and at least
# one digit. A slash date after a bare "No." is never an agency-file match.
FILE=re.compile(r'(?<![\w./-])(?:(?:NCB|CBI|NIA|DRI|ED|CID|NIB[ \t]*-?[ \t]*CID)[ \t]+)?'
                r'(?:F\.?[ \t]*No\.?|File[ \t]+No\.?)[ \t]*[:#]?[ \t]*'
                r'(?P<id>[A-Z0-9][A-Z0-9-]{0,24}(?:/[A-Z0-9][A-Z0-9-]{0,24}){2,6})(?![\w/-]|\.\d)',re.I)
DATE_ONLY_FILE=re.compile(r'\d{1,2}/\d{1,2}/(?:19|20)\d{2}\Z')
def proposals(t):
    out=[]
    def add(a,b,typ,v,q,form,marker=None):
        assert 0<=q[0]<=a<b<=q[1]<=len(t)
        out.append(dict(start=a,end=b,type=typ,literal=t[a:b],normalized=v,quote=list(q),form=form,marker=marker))
    for m in SINGLE.finditer(t):
        head=m['head']; tag=re.search(r'\(([A-Za-z]+)\)',head)
        form='trial' if re.match(r'[CS][ \t]*\.',head,re.I) else 'appeal'
        add(*m.span(),'case',m['n']+'/'+m['y'],m.span(),form,tag[1] if tag else None)
    for m in SHARED.finditer(t):
        head=m['head']; form='trial' if re.match(r'[CS][ \t]*\.',head,re.I) else 'appeal'
        tag=re.search(r'\(([A-Za-z]+)\)',head)
        for w in re.finditer(NUM,m['nums']):
            add(m.start('nums')+w.start(),m.start('nums')+w.end(),'case',w[0]+'/'+m['y'],m.span(),form,tag[1] if tag else None)
    for m in SPLIT.finditer(t):
        head=m['head']; form='trial' if re.match(r'[CS][ \t]*\.',head,re.I) else 'appeal'
        tag=re.search(r'\(([A-Za-z]+)\)',head)
        for w in re.finditer(r'('+NUM+')'+H+r'/'+H+r'('+YEAR+')',m['nums']):
            add(m.start('nums')+w.start(),m.start('nums')+w.end(),'case',w[1]+'/'+w[2],m.span(),form,tag[1] if tag else None)
    for m in FILE.finditer(t):
        if not any(c.isdigit() for c in m['id']):continue
        if DATE_ONLY_FILE.fullmatch(m['id']):
            add(*m.span(),'untyped_file',None,m.span(),'file_unresolved');continue
        add(*m.span(),'agency_file',m['id'],m.span(),'file')
    return out
def overlay(t,records):
    added=proposals(t)
    new={(r['start'],r['end'],r['type']):r for r in added}
    for r in records:
        # Suppress a spurious date only inside positively parsed ID evidence.
        if r['type']=='date' and any(a['quote'][0]<=r['start'] and r['end']<=a['quote'][1] for a in added):continue
        k=(r['start'],r['end'],r['type'])
        if k not in new:new[k]=r
    return sorted(new.values(),key=lambda r:(r['start'],r['end'],r['type']))
