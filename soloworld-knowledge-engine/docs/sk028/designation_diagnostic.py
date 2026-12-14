"""SK-028 English printed-title diagnostic. No person/office linkage."""
import re
TOKEN = re.compile(r"\w+(?:[-’']\w+)*|[^\w\s]", re.UNICODE)
HEAD = frozenset(("advocate attorney counsel judge justice magistrate officer inspector superintendent commissioner collector registrar director secretary minister engineer clerk constable prosecutor lawyer governor president chairman chairperson manager doctor surgeon accountant auditor member lieutenant captain architect treasurer sheriff controller").split())
MOD = frozenset(("acting additional assistant associate chief civil criminal deputy district executive general government honorary investigating judicial junior learned legal local metropolitan municipal police principal public regional retired senior special standing state sub subordinate superintending supervising technical union vigilance zonal sessions session high court labour labor medical revenue administrative divisional joint election financial finance education development block village station town army naval assistant").split())
POST = frozenset(("general in-charge designate elect").split())
# Status/rhetorical modifiers are not part of an office.
MOD -= {"learned","honorary"}  # heuristic scope, not ontology
AMBIG = frozenset(("justice member president doctor director manager officer counsel").split())
def predict(text):
    ts=[(m.group().lower(),m.start(),m.end()) for m in TOKEN.finditer(text)]
    caps={i for i,(_,a,b) in enumerate(ts) if text[a:b][:1].isupper()}
    out=[]
    def linked(i,j):
        return "\n\n" not in text[ts[i][2]:ts[j][1]] and 0<=ts[j][1]-ts[i][2]<=12
    for i,(word,a,b) in enumerate(ts):
        if word not in HEAD:continue
        lo=hi=i
        while lo>0 and i-lo<4 and ts[lo-1][0] in MOD and linked(lo-1,lo):lo-=1
        if i+1<len(ts) and ts[i+1][0] in POST and linked(i,i+1):hi=i+1
        if i+1<len(ts) and ts[i+1][0] in HEAD and ts[i+1][0] not in AMBIG and linked(i,i+1):continue
        if word=='justice' and lo==i and (i not in caps or i+1>=len(ts) or i+1 not in caps):continue
        if word in AMBIG-{'justice','counsel'} and lo==hi==i:
            prev=ts[i-1][0] if i else ""
            if prev not in {'the','a','an','as'} and i not in caps:continue
        a,b=ts[lo][1],ts[hi][2]
        out.append((a,b))
    spans=set(out)
    return { (a,b) for a,b in spans if not any(c<=a<b<=d and (c,d)!=(a,b) for c,d in spans)}
