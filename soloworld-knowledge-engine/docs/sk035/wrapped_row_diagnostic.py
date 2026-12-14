"""Offline native filled-strip adapter; no production enrollment."""
import ast, collections, hashlib, pathlib, re, sys
import pymupdf as fitz
from src.ingestion.native_coordinates import CoordinateFrame as Frame, transform_box
from collections import defaultdict
def sha(b):return hashlib.sha256(b).hexdigest()
def faces_impl(source):
    root=ast.parse(pathlib.Path(source).read_text())
    picked=[x for x in root.body if isinstance(x,ast.FunctionDef) and x.name in {'_coverage','_faces'}]
    assert len(picked)==2
    env={'defaultdict':defaultdict};exec(compile(ast.Module(body=picked,type_ignores=[]),str(source),'exec'),env)
    return env['_faces']
def covered(items,a,b,tol=.61):
    upto=a
    for x,y in sorted(items):
        if y<upto:continue
        if x>upto+tol:return False
        upto=max(upto,y)
        if upto>=b-tol:return True
    return False
def buckets(seq,tol=.12):
    ans=[]
    for k,p in sorted(seq,key=lambda w:w[0]):
        if ans and k-ans[-1][0]<=tol:ans[-1][1].append(p)
        else:ans.append((k,[p]))
    return ans
def grid(pg,faces,drop=False):
    if fitz.VersionBind!='1.28.0' or pg.get_image_info() or pg.rotation or pg.cropbox!=pg.mediabox:
        return None
    v=[];h=[]
    for draw in pg.get_drawings():
        if draw.get('fill')!=(0.,0.,0.) or draw.get('fill_opacity')!=1:continue
        for piece in draw['items']:
            if piece[0]!='re':continue
            x0,y0,x1,y1=transform_box(pg,piece[1],Frame.NATIVE,Frame.DISPLAY)
            w,hg=x1-x0,y1-y0
            if .18<=w<=.75 and hg>=20:v.append(((x0+x1)/2,(y0,y1)))
            if .18<=hg<=.75 and w>=20:h.append(((y0+y1)/2,(x0,x1)))
    vv=buckets(v); hh=buckets(h)
    if not 4<=len(vv)<=15:return None
    xs=[x for x,_ in vv]; ys=[y for y,spans in hh if covered(spans,xs[0],xs[-1])]
    if len(ys)<3:return None
    if drop:ys.pop(2)
    rules=[]
    for j,y in enumerate(ys):
        for i in range(len(xs)-1):rules.append((i,j,i+1,j))
    for i,(_,spans) in enumerate(vv):
        for j,(top,bot) in enumerate(zip(ys,ys[1:])):
            if covered(spans,top,bot):rules.append((i,j,i,j+1))
    fs=faces(tuple(range(len(xs))),tuple(range(len(ys))),tuple(rules))
    if not fs:return None
    words=[];cursor=0
    for w in pg.get_text('words',sort=False):
        box=tuple(transform_box(pg,w[:4],Frame.NATIVE,Frame.DISPLAY))
        words.append((box,w[4],cursor,cursor+len(w[4])));cursor+=len(w[4])+1
    projection=' '.join(w[1] for w in words)
    dig=sha(projection.encode())
    def cell(i,j):
        if (i,j,i+1,j+1) not in fs:return []
        lx,rx,ty,by=xs[i],xs[i+1],ys[j],ys[j+1]
        overlaps=[w for w in words if w[0][0]<rx and w[0][2]>lx and w[0][1]<by and w[0][3]>ty]
        if any(not(lx<w[0][0]<w[0][2]<rx and ty<w[0][1]<w[0][3]<by) for w in overlaps):return []
        return sorted(overlaps,key=lambda w:(round(w[0][1],1),w[0][0]))
    def normal(ls):return re.sub(r'[^a-z]','',''.join(w[1].lower() for w in ls))
    header=[]
    for i in range(len(xs)-1):
        ws=cell(i,0);key=normal(ws)
        if key=='shopno':header.append(('shop',i,ws))
        if key=='upsetpricerspermonth':header.append(('amount',i,ws))
        if key=='slno':header.append(('ordinal',i,ws))
    schema={k:(i,ws) for k,i,ws in header} if len(header)==3 else None
    return (xs,ys,cell,dig,schema,projection)
NUM=re.compile(r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{2})*,[0-9]{3})\Z')
def claims(view,schema,source,page,header_page,header_digest,header_words,startrow=0):
    xs,ys,cell,dig,local,text=view
    out=[];held=[]
    for j in range(startrow,len(ys)-1):
        wo,ws,wa=[cell(schema[k],j) for k in ('ordinal','shop','amount')]
        if not(len(wo)==len(ws)==len(wa)==1 and wo[0][1].isdigit() and ws[0][1].isdigit() and NUM.fullmatch(wa[0][1])):
            held.append(j);continue
        for w in (wo[0],ws[0],wa[0]):assert text[w[2]:w[3]]==w[1]
        out.append(dict(row=int(wo[0][1]),shop=ws[0][1],amount=wa[0][1],source=source,page=page,projection_digest=dig,
            row_band=[ys[j],ys[j+1]],column=[xs[schema['amount']],xs[schema['amount']+1]],words=[wo[0],ws[0],wa[0]],
            header_page=header_page,header_digest=header_digest,header_words=header_words))
    return out,held
def run(path,digest,faces,scope):
    b=pathlib.Path(path).read_bytes();assert sha(b)==digest
    with fitz.open(stream=b,filetype='pdf') as doc:
        pnums=scope['pages'];views={n:grid(doc[n-1],faces) for n in pnums}
        head=views[pnums[0]]
        if head is None or not head[4]:return dict(status='no_header',all=[],standalone=[],cells_held=[])
        x0,_,_,hd,hs,ht=head
        schema={k:i for k,(i,ws) in hs.items()}
        headers=[[k,[w for w in ws]] for k,(i,ws) in hs.items()]
        for _,ww in headers:
            for w in ww:assert ht[w[2]:w[3]]==w[1]
        def aligned(v):return v and len(v[0])==len(x0) and all(abs(a-b)<=.2 for a,b in zip(v[0],x0))
        ordinary=[];scoped=[];holes=[]
        for n in pnums:
            v=views[n]
            if not aligned(v):holes.append((n,'grid_scope'));break
            if n!=pnums[0] and v[4] is not None:holes.append((n,'unexpected_new_header'));break
            rr,held=claims(v,schema,digest,n,pnums[0],hd,headers,1 if n==pnums[0] else 0)
            if n==pnums[0]:ordinary=rr[:]
            # Sequence continuity is an extra guard, never a schema source.
            if not rr or held or (scoped and rr[0]['row']!=scoped[-1]['row']+1) or any(b['row']!=a['row']+1 for a,b in zip(rr,rr[1:])):
                holes.append((n,'row_sequence_or_ambiguous_cell'));break
            scoped.extend(rr)
        altered=grid(doc[pnums[0]-1],faces,drop=True)
        neg,held=claims(altered,schema,digest,pnums[0],pnums[0],hd,headers,1) if altered else ([],[0])
        return dict(status='complete' if not holes else 'partial',all=scoped,standalone=ordinary,cells_held=holes,
                    negative_removed_boundary={'emitted_rows':[x['row'] for x in neg],'withheld_bands':len(held)})
