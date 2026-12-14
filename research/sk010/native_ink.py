"""Physical-only embedded TrueType outline witnesses (offline research)."""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
import re

import fitz
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

def contained(r,x):
    return r.x0<=x.x0<x.x1<=r.x1 and r.y0<=x.y0<x.y1<=r.y1

def matches(a,b,eps=0.025):
    return all(abs(x-y)<=eps for x,y in zip(a,b))

def anchor_in(r,x):
    return r.x0<x[0]<r.x1 and r.y0<x[1]<r.y1

# Under Identity-H with Identity CIDToGIDMap the source character code, CID and
# embedded glyph index agree. Restrict to explicit bijective single-Unicode
# bfchar values. Do not try to reconstruct an unexposed font mapping.
def identity_map(d, xref):
    if d.xref_get_key(xref,"Encoding")!=("name","/Identity-H"):
        return {}
    kind,ds=d.xref_get_key(xref,"DescendantFonts")
    m=re.fullmatch(r"\[\s*(\d+)\s+0\s+R\s*\]",ds)
    if kind!="array" or not m:return {}
    f=int(m.group(1))
    if d.xref_get_key(f,"Subtype")!=("name","/CIDFontType2"):return {}
    if d.xref_get_key(f,"CIDToGIDMap")!=("name","/Identity"):return {}
    kind,p=d.xref_get_key(xref,"ToUnicode")
    if kind!="xref":return {}
    src=d.xref_stream(int(p.split()[0]))
    if not src or b"beginbfrange" in src or b"usecmap" in src:return {}
    cmap={}
    for region in re.findall(rb"beginbfchar(.*?)endbfchar",src,re.S):
        for cid,unicode in re.findall(rb"<([0-9A-Fa-f]{4})>\s*<([0-9A-Fa-f]{4})>",region):
            c=int(cid,16); u=int(unicode,16)
            if c in cmap:return {}
            cmap[c]=u
    return cmap

@dataclass
class Atom:
    key: tuple
    char: str
    envelope: object
    origin: object
    line: tuple
    ordinal: int
    ink: object|None
    visible: bool
    font_receipt: tuple|None

class OutlineWitness:
    def __init__(self,p):
        self.p=p
        m=p.rotation_matrix
        traces=defaultdict(list)
        for sp in p.get_texttrace():
            dx,dy=sp["dir"]
            if not (abs(dx*m.b+dy*m.d)<=1e-4 and dx*m.a+dy*m.c>=.999):continue
            for k,c in enumerate(sp["chars"]):
                if c[0]<0 or c[0]>0x10ffff:continue
                traces[(c[0],round(c[2][0],2),round(c[2][1],2))].append((sp,c,k))
        # Ignore visible state of unknown char encodings only by holding, never by admission.
        fonts=defaultdict(list)
        for xref,_,_,pdfname,*_ in p.get_fonts():
            base=re.sub(r"^[A-Z]{6}\+","",pdfname)
            if xref>0 and xref not in fonts[base]:fonts[base].append(xref)
        self.fonts=fonts
        self.atoms=[]
        flags=fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES
        for bi,b in enumerate(p.get_text("rawdict",flags=flags)["blocks"]):
            for li,line in enumerate(b.get("lines",[])):
                for si,sp in enumerate(line["spans"]):
                    for ci,raw in enumerate(sp["chars"]):
                        text=raw["c"]
                        if not text or text.isspace():continue
                        xo,yo=raw["origin"]
                        r=fitz.Rect(raw["bbox"])*m
                        o=fitz.Point(raw["origin"])*m
                        close=[v for v in traces.get((ord(text),round(xo,2),round(yo,2)),())
                               if matches(v[1][2],raw["origin"]) and v[0]["type"]==0 and v[0]["opacity"]==1] if len(text)==1 else []
                        visible=not raw.get("synthetic",False) and len(close)==1
                        outline=provenance=None
                        if visible:
                            outline,provenance=self.outline(*close[0])
                        self.atoms.append(Atom((bi,li,si,ci),text,r,o,(bi,li),ci,outline,visible,provenance))

    @lru_cache(maxsize=64)
    def font(self,xref):
        doc=self.p.parent; font_info=doc.extract_font(xref)
        cmap=identity_map(doc,xref)
        if not cmap or font_info[1]!="ttf" or not font_info[3]:return None
        try:
            f=TTFont(BytesIO(font_info[3]),lazy=False)
            if not all(x in f for x in ["head","glyf","hmtx"]):return None
            return f,cmap
        except Exception:
            return None

    @lru_cache(maxsize=4096)
    def glyph(self,xref,gid,cp):
        ff=self.font(xref)
        if ff is None:return None
        f,cmap=ff
        go=f.getGlyphOrder()
        if cmap.get(gid)!=cp or not 0<gid<len(go):return None
        try:
            glyph_name=go[gid];gs=f.getGlyphSet(); bp=BoundsPen(gs)
            gs[glyph_name].draw(bp)
            if bp.bounds is None:return None
            return bp.bounds,f["head"].unitsPerEm,f["hmtx"][glyph_name][0]
        except Exception:return None

    def outline(self,span,char,k):
        code,gid,origin,bbox=char
        candidates=[]
        # Horizontal 1:1 source frame only for outline fallback. Fully-contained
        # rendered glyph envelopes can still be used kinematically on rotated pages.
        # Add no inferred y-scale for distorted or arbitrarily rotated text.
        if self.p.rotation!=0 or not matches(span["dir"],(1.,0.),1e-5):return None,None
        for xref in self.fonts[span["font"]]:
            found=self.glyph(xref,gid,code)
            if found is None:continue
            xy,upem,advance=found
            scale=span["size"]/upem
            # Guard horizontal metrics and only use font ink fully contained by
            # the observed native metric envelope. Never compensate by padding.
            width=(bbox[2]-bbox[0])
            if abs(width-advance*scale)>.08:continue
            x,y=origin; a,b,c,d=xy
            q=fitz.Rect(x+a*scale,y-d*scale,x+c*scale,y-b*scale)
            env=fitz.Rect(bbox)
            if contained(env,q):candidates.append((q,(xref,gid,span["seqno"],k)))
        return candidates[0] if len(candidates)==1 else (None,None)

    def cell(self,box,literal,*,rows=1):
        """Exact ordered witness; no clipping enlargement. Hold overlapping actual ink or unknown boundaries."""
        if not literal or "/" in literal and rows>1:return None
        rect=fitz.Rect(box); groups=defaultdict(list)
        for a in self.atoms:
            if not a.envelope.intersects(rect) and (a.ink is None or not a.ink.intersects(rect)):
                continue
            if a.ink is not None:
                if not a.ink.intersects(rect):
                    # Neighboring metric extent, not ink; exclusion has positive evidence.
                    continue
                if not contained(rect,a.ink) or not anchor_in(rect,a.origin):return None
            elif not contained(rect,a.envelope) or not anchor_in(rect,a.origin):
                return None
            if not a.visible:return None
            groups[a.line].append(a)
        if not 0<len(groups)<=rows:return None
        items=sorted(groups.values(),key=lambda line: min(x.origin.y for x in line))
        if len(items)>1:
            by=[(min(a.origin.y for a in line),max(a.origin.y for a in line)) for line in items]
            if any(b>=c for (_,b),(c,_) in zip(by,by[1:])):return None
        for line in items:
            if any(a.origin.x>=b.origin.x for a,b in zip(line,line[1:])):return None
        # Direct glyph stream omits space; matching uses the exact cell literal as
        # supplied by the separately parsed ruled grid, never as expected gold.
        # Preserve exact printable chars and physical line breaks, do not edit digits.
        expected=literal.split("\n")
        if len(expected)!=len(items):return None
        if any("".join(a.char for a in line)!="".join(e.split()) for line,e in zip(items,expected)):return None
        return [a for row in items for a in row]
