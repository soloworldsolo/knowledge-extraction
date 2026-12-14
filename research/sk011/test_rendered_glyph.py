"""Fresh synthetic PDFs, with declared paint intent before native extraction.

Ground truth is the authored visible glyph/operator, not parser output.
An external review remains necessary for real PDF use.
"""
from dataclasses import replace
from pathlib import Path
import os
import re
import unittest

import fitz

from rendered_glyph import VisualReview, assess, inspect_pdf, render_review_region


def fixture(font, symbol, mode=0, cover=False, false_unicode=False, missing=False, rotate=False):
    with fitz.open() as doc:
        page = doc.new_page(width=250, height=120)
        page.insert_text((25, 55), f"{symbol} 1,23,456.00", fontsize=24, fontname="Fx",
                         fontfile=font, render_mode=mode)
        if cover:
            page.draw_rect(fitz.Rect(20, 30, 42, 65), color=None, fill=(1, 1, 1), overlay=True)
        if rotate:
            page.set_rotation(90)
        if false_unicode or missing:
            content_xref = page.get_contents()[0]
            stream = doc.xref_stream(content_xref)
            m = re.search(rb"<([0-9a-f]{4})", stream)
            expected_source_code = m.group(1)
            if missing:
                stream = stream[:m.start(1)] + b"0000" + stream[m.end(1):]
                doc.update_stream(content_xref, stream)
                expected_source_code = b"0000"
            font_xref = page.get_fonts()[0][0]
            cmap_xref = int(doc.xref_get_key(font_xref, "ToUnicode")[1].split()[0])
            directive = b"1 beginbfchar\n<" + expected_source_code + b"> <20B9>\nendbfchar"
            custom = b"""begincmap
/CIDSystemInfo <</Registry (Adobe) /Ordering (UCS) /Supplement 0>> def
/CMapName /Adversarial def
/CMapType 2 def
1 begincodespacerange
<0000> <FFFF>
endcodespacerange
""" + directive + b"\nendcmap\n"
            doc.update_stream(cmap_xref, custom)
        return doc.tobytes(garbage=4)


def review(e, visible):
    return VisualReview(e.pdf_sha256, e.physical_page, e.trace_index, e.char_index,
                        e.raster_sha256, visible)


class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        supplied = os.environ.get("SK011_TEST_TTF", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        if not Path(supplied).is_file():
            raise unittest.SkipTest("fixture font unavailable; set SK011_TEST_TTF to DejaVuSans.ttf")
        cls.font = supplied

    def witness(self, symbol, **kw):
        data = fixture(self.font, symbol, **kw)
        obs = inspect_pdf(data, 1)
        self.assertEqual(len(obs), 1)
        self.assertTrue(render_review_region(data, obs[0]).startswith(b"\x89PNG"))
        return data, obs[0]

    def test_printed_rupee(self):
        _, ev = self.witness("₹")
        self.assertEqual(ev.native_status, "mapped_outline")
        self.assertEqual(assess(ev, "1,23,456.00").render_status, "rendered_symbol_unreviewed")
        self.assertEqual(assess(ev, "1,23,456.00", review(ev, "₹")).verified_symbol, "₹")

    def test_printed_euro_rotated(self):
        _, ev = self.witness("€", rotate=True)
        self.assertEqual(assess(ev, "1,23,456.00", review(ev, "€")).verified_symbol, "€")

    def test_invisible(self):
        _, ev = self.witness("₹", mode=3)
        self.assertEqual(ev.native_unicode, "₹")
        self.assertEqual(assess(ev, "1,23,456.00", review(ev, "₹")).render_status,
                         "invisible_or_unsupported_paint")

    def test_occluded_ink_even_when_paint_operator_exists(self):
        data, ev = self.witness("₹", cover=True)
        self.assertEqual(ev.native_status, "mapped_outline")
        pm = fitz.Pixmap(render_review_region(data, ev))
        self.assertEqual(set(pm.samples), {255})
        self.assertEqual(assess(ev, "1,23,456.00", review(ev, None)).render_status,
                         "rendered_symbol_not_visible_or_unreadable")

    def test_native_renders_different_character(self):
        data, ev = self.witness("$", false_unicode=True)
        truth_data, truth = self.witness("$")
        self.assertEqual(ev.native_unicode, "₹")
        self.assertEqual(ev.native_status, "font_unicode_conflict")
        self.assertEqual(ev.raster_sha256, truth.raster_sha256)  # identical source paint
        self.assertNotEqual(data, truth_data)
        self.assertIsNone(assess(ev, "1,23,456.00", review(ev, "$")).verified_symbol)

    def test_missing_font_glyph(self):
        _, ev = self.witness("$", missing=True)
        self.assertEqual((ev.native_unicode, ev.glyph_id, ev.glyph_name), ("₹", 0, ".notdef"))
        result = assess(ev, "-1,23,456.00", review(ev, "₹"))
        self.assertEqual(result.render_status, "missing_glyph")
        self.assertEqual(result.numeric_literal, "-1,23,456.00")
        self.assertIsNone(result.verified_symbol)

    def test_rendered_conflict_and_replay_rejection(self):
        data, ev = self.witness("₹")
        self.assertEqual(assess(ev, "2.50", review(ev, "$")).render_status, "rendered_unicode_conflict")
        for mismatch in ({"physical_page": 2}, {"trace_index": 7}, {"char_index": 3},
                         {"raster_sha256": "0"*64}, {"pdf_sha256": "0"*64}):
            self.assertEqual(assess(ev, "2.50", replace(review(ev, "₹"), **mismatch)).render_status,
                             "review_binding_mismatch")
        with self.assertRaises(ValueError):
            render_review_region(fixture(self.font, "€"), ev)


if __name__ == "__main__":
    unittest.main()
