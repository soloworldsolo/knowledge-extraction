"""Bounded event comparison; prediction inputs contain no gold."""
import re

ACTION = re.compile(r'\b(?:filed|preferred|instituted|registered|issued|served|arrested|remanded|seized|seizure|recovered|submitted|stated|alleged|held|considered|directs?|directed|allowed|dismissed|acquitted|set\s+aside|entered\s+into|paid|handed\s+over|dealt\s+with|mortgaged|forged|purchased|deleted|sent|printed|marked|dispose|attend|deliver|withdrawn|cancelled|refunded|passed)\b',re.I)
DATE = re.compile(r'\b(?:\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4})\b',re.I)
SENT = re.compile(r'(?<=[?!])\s+|(?<=\.)\s+(?=[“"‘A-Z])|(?<=[:])\s+(?=[“"])')
CLAUSE = re.compile(r'[;:“”‘’"]|,\s*(?:which|wherein|whereas|while|however|on\s+this)\b|\b(?:that|but|whereas|wherein|however)\b|\b(?:and|or)\s+(?=(?:(?:subsequently|then|also|thereafter)\s+)?(?:\w+ed\b|shall\b|will\b))',re.I)
PRED = re.compile(r'\b(?:(?:had|has|have|was|were|is|are|been|be|must|shall|will|would|can|cannot|could|should|may|might|did|does|do|not|never|allegedly|hereby|also|then|subsequently|further|thereafter)\s+)+$',re.I)
CUTOFF = re.compile(r'\s+(?:by|on|vide|dated|under|within|before|after|without|which|wherein|who|that|as\s+under)\s+|[;:“”"]',re.I)
SPEECH = re.compile(r'\b(?:stated|submitted|contended|argued|alleged|testified|said)\b\s*(?:that\b)?',re.I)
NEST = re.compile(r'\b(?:[Iivx]+\)|\d+(?:\.\d+)*[.)])\s*$',re.I)
TRIM = re.compile(r'^[\s,"“”‘’():;]+|[\s,"“”‘’():;.]+$')
NEG = re.compile(r'\b(?:not|never|no|cannot)\b',re.I)

def stripspan(t,a,b):
    if b<=a:return None
    x=t[a:b]
    m=re.match(r'^[\s,"“”‘’():;]+',x)
    if m:a+=m.end()
    m=re.search(r'[\s,"“”‘’():;.]+$',t[a:b])
    if m:b=a+m.start()
    return (a,b) if b>a else None

def boundary(text,rx,lo,hi,s,e):
    left,right=lo,hi
    for m in rx.finditer(text,lo,hi):
        if m.end()<=s:left=m.end()
        elif m.start()>=e:right=m.start();break
    return left,right

def subject(t,a,b,safe):
    m=PRED.search(t[a:b])
    if m:b=a+m.start()
    # Leading enumerators do not identify actors.
    m=re.match(r'\s*(?:(?:\d+(?:\.\d+)*[.)]|[ivx]+\))\s*)+',t[a:b],re.I)
    if m:a+=m.end()
    part=t[a:b]
    if ',' in part:
        k=part.rfind(',')
        if len(re.findall(r'\w+',part[k+1:]))>=2:a+=k+1
    z=stripspan(t,a,b)
    if not z:return None
    part=t[z[0]:z[1]]
    if safe and (len(re.findall(r'\w+',part))>12 or re.search(r'\b(?:it|he|she|we|they|which|there|who|him|them|his|her)\b',part,re.I) or DATE.search(part) or ACTION.search(part)):
        return None
    return z

def extract(t, mode, inherited_quote=False):
    out=[]
    for m in ACTION.finditer(t):
        s,e=m.span(); norm=' '.join(m.group().lower().split())
        a,b=boundary(t,SENT,0,len(t),s,e)
        if mode=='B':lo,hi=boundary(t,CLAUSE,a,b,s,e)
        else:lo,hi=a,b
        left,right=t[lo:s],t[e:hi]
        # The benchmark measures words used as event triggers, not every
        # mention. The shared detector deliberately makes no role assertions.
        p=PRED.search(left)
        aux=p.group().lower() if p else ''
        passive=bool(re.search(r'\b(?:was|were|is|are|been|be)\b',aux)) and not norm in {'attend','deliver','dispose','directs','direct','entered into'}
        before=subject(t,lo,s,mode=='B')
        after=CUTOFF.search(right)
        obj=stripspan(t,e,e+(after.start() if after else len(right)))
        actor=before
        if passive:
            by=re.search(r'\bby\s+',right,re.I)
            actor=None
            if by:
                tail=right[by.end():]; stop=CUTOFF.search(tail)
                actor=stripspan(t,e+by.end(),e+by.end()+(stop.start() if stop else len(tail)))
                if mode=='B' and actor and re.match(r'(?i)^(?:order|operation|virtue|reason|means)\b',t[actor[0]:actor[1]]):actor=None
            obj=before
        if mode=='B' and obj and (len(re.findall(r'\w+',t[obj[0]:obj[1]]))>15 or ACTION.search(t[obj[0]:obj[1]])):obj=None
        dates=list(DATE.finditer(t,lo,hi))
        date=sorted(dates,key=lambda d:min(abs(d.start()-e),abs(s-d.end())))[0].span() if dates and (mode=='A' or len(dates)==1) else None
        reporter=None
        reporting=list(SPEECH.finditer(t,a,s))
        if reporting:
            q=reporting[-1]
            reporter=subject(t,a,q.start(),mode=='B')
        flags=t[a:s] if mode=='A' else left
        neg=bool(NEG.search(flags))
        if mode=='B' and reporter is None and norm in {'submitted','stated','alleged','held'}:reporter=before
        quoted=inherited_quote or (t[:s].count('“')>t[:s].count('”'))
        phase='recounted'
        if re.search(r'\balleged(?:ly)?\b',t[a:s],re.I):phase='alleged'
        elif re.search(r'\b(?:shall|will|would|must|may|might|could|ought)\b',flags,re.I):phase='proposed'
        elif norm.startswith('direct'):phase='directed'
        elif norm in {'allowed','dismissed','acquitted','set aside','dispose'}:phase='decided'
        elif reporting:phase='reported'
        if quoted:phase='quoted_'+phase
        out.append(dict(trigger=(s,e),actor=actor,object=obj,date=date,negation=neg,speaker=reporter,status=phase))
    return out
