"""Offline PDF currency glyph witness. Not an extractor or eligibility rule."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import re
import unicodedata

import fitz
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

_RASTER_SCALE = 3  # independent review clip; this is not OCR preprocessing


@dataclass(frozen=True)
class NativeGlyph:
    pdf_sha256: str
    physical_page: int
    seqno: int
    trace_index: int
    char_index: int
    native_unicode: str
    origin: tuple[float, ...]
    bbox_unrotated: tuple[float, ...]
    native_font: str
    font_xref: int | None
    font_sha256: str | None
    glyph_id: int
    glyph_name: str | None
    paint_type: int
    opacity: float
    native_status: str
    raster_sha256: str | None


@dataclass(frozen=True)
class VisualReview:
    """Caller-supplied local human readback of this exact rendered region.

    Not an authenticity protocol: caller must keep review authorities separate.
    The raster/locator binding only prevents accidental reuse across occurrences.
    """
    pdf_sha256: str
    physical_page: int
    trace_index: int
    char_index: int
    raster_sha256: str
    rendered_symbol: str | None


@dataclass(frozen=True)
class CurrencyWitness:
    native: NativeGlyph
    numeric_literal: str
    render_status: str
    verified_symbol: str | None
    bound_review: VisualReview | None


def _hash(data):
    return sha256(data).hexdigest()


def _base(s):
    return re.sub(r"^[A-Z]{6}\+", "", s)


def _font(doc, xrefs, cp, gid):
    # No accidental selection among colliding names/Form XObjects. Supports
    # embedded TrueType only; higher coverage is not a goal of this checkpoint.
    if len(xrefs) != 1:
        return None, None, None, "unresolved_font_identity"
    xref = next(iter(xrefs))
    _, ext, _, data = doc.extract_font(xref)
    if ext != "ttf" or not data:
        return xref, None, None, "unsupported_font"
    digest = _hash(data)
    try:
        with TTFont(BytesIO(data), lazy=False) as font:
            order = font.getGlyphOrder()
            name = order[gid] if 0 <= gid < len(order) else None
            if gid == 0 or name == ".notdef":
                return xref, digest, name, "missing_glyph"
            if name is None:
                return xref, digest, None, "unresolved_glyph"
            cmap = font.getBestCmap()
            if cmap is None or cp not in cmap:
                return xref, digest, name, "unresolved_font_mapping"
            if cmap[cp] != name:
                return xref, digest, name, "font_unicode_conflict"
            gs = font.getGlyphSet()
            pen = BoundsPen(gs)
            gs[name].draw(pen)
            if pen.bounds is None:
                return xref, digest, name, "empty_glyph_outline"
            return xref, digest, name, "mapped_outline"
    except Exception:
        return xref, digest, None, "unresolved_embedded_font"


def _raster(page, bbox):
    clip = fitz.Rect(bbox) * page.rotation_matrix
    if clip.is_empty or not page.rect.contains(clip):
        return None
    return page.get_pixmap(matrix=fitz.Matrix(_RASTER_SCALE, _RASTER_SCALE),
                           clip=clip, colorspace=fitz.csRGB, alpha=False, annots=True)


def _pixel_hash(pm):
    # Hash dimensions and decoded samples; avoid PNG container metadata.
    return _hash(f"RGB:{pm.x}:{pm.y}:{pm.width}:{pm.height}:".encode() + pm.samples)


def inspect_pdf(pdf_bytes: bytes, physical_page: int) -> list[NativeGlyph]:
    """Inventories literal currency symbols (Unicode Sc) from the native trace.

    Bboxes and origins are in PyMuPDF's *unrotated* page frame. No API/canonical
    offsets are claimed. A mapped glyph outline does not establish visibility:
    later paint, clipping, or a false font cmap may contradict it.
    """
    out = []
    digest = _hash(pdf_bytes)
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if not 1 <= physical_page <= len(doc):
            raise ValueError("physical page out of bounds")
        page = doc[physical_page - 1]
        fonts = {}
        for xref, ext, _, name, *_ in page.get_fonts(full=True):
            if not xref:
                continue
            names = {_base(name)}
            if ext == "ttf":
                try:
                    with TTFont(BytesIO(doc.extract_font(xref)[3]), lazy=True) as font:
                        ps = font["name"].getDebugName(6)
                        if ps:
                            names.add(_base(ps))
                except Exception:
                    pass
            for alias in names:
                fonts.setdefault(alias, set()).add(xref)
        for i, span in enumerate(page.get_texttrace()):
            for j, (cp, gid, origin, bbox) in enumerate(span["chars"]):
                if not 0 <= cp <= 0x10FFFF or unicodedata.category(chr(cp)) != "Sc":
                    continue
                xref, fh, name, status = _font(doc, fonts.get(span["font"], ()), cp, gid)
                pm = _raster(page, bbox)
                out.append(NativeGlyph(digest, physical_page, span["seqno"], i, j, chr(cp),
                                       tuple(origin), tuple(bbox), span["font"], xref, fh, gid, name,
                                       span["type"], span["opacity"], status,
                                       None if pm is None else _pixel_hash(pm)))
    return out


def render_review_region(pdf_bytes: bytes, evidence: NativeGlyph) -> bytes:
    """Return PNG for independent review, while rechecking the native receipt."""
    if evidence not in inspect_pdf(pdf_bytes, evidence.physical_page):
        raise ValueError("source/evidence mismatch")
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        pm = _raster(doc[evidence.physical_page - 1], evidence.bbox_unrotated)
        if pm is None or _pixel_hash(pm) != evidence.raster_sha256:
            raise ValueError("no matching review raster")
        return pm.tobytes("png")


def assess(evidence: NativeGlyph, numeric_literal: str, review: VisualReview | None = None):
    """Hold absent, invalid, or conflicting currency support; never modify amount.

    Numeric provenance and ownership must be verified by the independent caller.
    This result does not alter any page gate or attach a currency to a record.
    """
    v = None
    bound = review if (review is not None and evidence.raster_sha256 and
                       (review.pdf_sha256, review.physical_page, review.trace_index, review.char_index,
                        review.raster_sha256) ==
                       (evidence.pdf_sha256, evidence.physical_page, evidence.trace_index,
                        evidence.char_index, evidence.raster_sha256)) else None
    if evidence.paint_type not in (0, 1) or evidence.opacity <= 0:
        reason = "invisible_or_unsupported_paint"
    elif evidence.native_status != "mapped_outline":
        reason = evidence.native_status
    elif review is None:
        reason = "rendered_symbol_unreviewed"
    elif bound is None:
        reason = "review_binding_mismatch"
    elif review.rendered_symbol is None:
        reason = "rendered_symbol_not_visible_or_unreadable"
    elif review.rendered_symbol != evidence.native_unicode:
        reason = "rendered_unicode_conflict"
    else:
        reason = "rendered_verified"
        v = evidence.native_unicode
    return CurrencyWitness(evidence, numeric_literal, reason, v, bound)
