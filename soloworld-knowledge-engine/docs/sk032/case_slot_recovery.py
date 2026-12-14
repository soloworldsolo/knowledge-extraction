"""Source-bounded case-slot recovery. No answer literals or reference values."""
import re
CASE=re.compile(r'\b(?:Criminal\s+Appeal|Crl\.?\s*A\.?|S\s*\.\s*T\s*\.|C\s*\.\s*C\s*\.)\s*No\.?\s*\d+\s*(?:of|/)\s*\d{4}\b',re.I)
HC=re.compile(r'High\s+Court(?:\d+)?\s+in\s+(?P<ident>Criminal\s+Appeal\s+No\.?\s*\d+\s+of\s+\d{4})\b',re.I)
TR=re.compile(r'Trial\s+Court\s+dated\s+\d{1,2}[./-]\d{1,2}[./-]\d{4}\s+in\s+(?P<ident>S\s*\.\s*T\s*\.\s*No\.?\s*\d+\s+of\s+\d{4})\b',re.I)
FIR_SCOPE=re.compile(r'\b(?:Crime|Cr\.?)\s*No\.?\s*\d+\s*(?:of|/)\s*\d{4}\s+(?:of|registered\s+at|on\s+the\s+file\s+of)\s+(?P<station>[^.\n;]{3,90}\bPolice\s+Station)\b',re.I)
DATE_ROLE=re.compile(r'\border\s+of\s+detention\s+dated\s+(?P<date>\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4})\b',re.I)
def check(text, a,b,expected):
    if not 0<=a<b<=len(text) or text[a:b]!=expected:raise ValueError('source mismatch')
def recover(text, locator, wanted):
    if wanted not in {'lower_appeal','trial'}:raise ValueError('unsupported attribute')
    a,b=locator
    if not 0<=a<b<=len(text) or b-a>420:raise ValueError('unsupported scope')
    pattern=HC if wanted=='lower_appeal' else TR
    m=list(pattern.finditer(text,a,b))
    if len(m)!=1:return None
    lo,hi=m[0].span('ident');return lo,hi,text[lo:hi]
