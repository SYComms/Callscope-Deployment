"""
Call Scope onboarding documents (A4 PDFs).

Three documents are built from one dictionary of customer details:
  - build_manager_pack(d)  : every login, for the main contact only
  - build_staff_guide(d)   : the staff portal only - safe to forward to everyone
  - build_login_cards(d)   : one cut-out card per extension

Colours and wording live at the top so they are easy to change.
"""
import functools
import io
import re
import threading
from xml.sax.saxutils import escape  # noqa: F401  (kept for callers)

from reportlab.lib.colors import HexColor, Color, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

W, H = A4
M = 46                      # page margin
CW = W - 2 * M              # content width

NAVY = HexColor("#0A0E1A")
NAVY_2 = HexColor("#161F33")
INDIGO = HexColor("#7971EA")      # Call Scope logo purple
INDIGO_SOFT = HexColor("#EEEDFD")
CYAN = HexColor("#B3ADF7")        # light purple highlight
TEXT = HexColor("#1B2333")
MUTED = HexColor("#5E6A82")
FAINT = HexColor("#8C98B0")
CARD = HexColor("#F5F7FC")
BORDER = HexColor("#DFE4F0")
GOOD = HexColor("#0E9F6E")
GOOD_SOFT = HexColor("#E3F7EF")
AMBER = HexColor("#B45309")
AMBER_SOFT = HexColor("#FDF1DC")

REG, BOLD, MONO = "Helvetica", "Helvetica-Bold", "Courier-Bold"

# Colour themes. "callscope" = Call Scope purple; "sycomms" = SY Communications deep purple + teal.
THEMES = {
    "callscope": dict(NAVY="#0A0E1A", NAVY_2="#161F33", INDIGO="#7971EA", INDIGO_SOFT="#EEEDFD", CYAN="#B3ADF7"),
    "sycomms": dict(NAVY="#1F1450", NAVY_2="#2D1F6E", INDIGO="#009C8D", INDIGO_SOFT="#DFF6F3", CYAN="#4FE0D0"),
    "syplus": dict(NAVY="#14213D", NAVY_2="#1F3157", INDIGO="#E8590C", INDIGO_SOFT="#FDEBDD", CYAN="#FF9F5A"),
    "swtelecoms": dict(NAVY="#0E2A23", NAVY_2="#173D33", INDIGO="#C62828", INDIGO_SOFT="#FBE4E4", CYAN="#F28B82"),
}
_LOCK = threading.RLock()


def themed(fn):
    """Builds the document in the colour theme named in d['theme']."""
    @functools.wraps(fn)
    def wrapper(d, *a, **k):
        with _LOCK:
            for name, value in THEMES.get(d.get("theme") or "callscope", THEMES["callscope"]).items():
                globals()[name] = HexColor(value)
            try:
                return fn(d, *a, **k)
            finally:
                for name, value in THEMES["callscope"].items():
                    globals()[name] = HexColor(value)
    return wrapper


def _lerp(c1, c2, t):
    return Color(c1.red + (c2.red - c1.red) * t,
                 c1.green + (c2.green - c1.green) * t,
                 c1.blue + (c2.blue - c1.blue) * t)


def _gradient(c, x, y, w, h, c1=None, c2=None, steps=80):
    c1 = c1 or INDIGO
    c2 = c2 or CYAN
    sw = w / steps
    for i in range(steps):
        c.setFillColor(_lerp(c1, c2, i / (steps - 1)))
        c.rect(x + i * sw, y, sw + 0.6, h, stroke=0, fill=1)


def _fit(c, text, font, size, max_w, min_size=6.5):
    while size > min_size and c.stringWidth(text, font, size) > max_w:
        size -= 0.25
    return size


class Doc:
    """Small page/cursor helper around a ReportLab canvas."""

    def __init__(self, d, title, subtitle, confidential, canvas_=None, follow=False, page_start=0):
        self.d = d
        self.title = title
        self.subtitle = subtitle
        self.confidential = confidential
        self.owns_canvas = canvas_ is None
        if self.owns_canvas:
            self.buf = io.BytesIO()
            self.c = canvas.Canvas(self.buf, pagesize=A4)
            self.c.setTitle(f"{d['brand']} - {title} - {d['company']}")
            self.c.setAuthor(d["brand"])
        else:
            self.c = canvas_
            if follow:
                self.c.showPage()
        self.page = page_start
        self.y = 0
        self.new_page(first=True)

    # ---- page furniture -------------------------------------------------
    def new_page(self, first=False):
        if self.page and not first:
            self.c.showPage()
        self.page += 1
        if first:
            self._hero()
        else:
            self._slim_header()
        self._footer()

    def _hero(self):
        c, d = self.c, self.d
        bh = 164
        c.setFillColor(NAVY)
        c.rect(0, H - bh, W, bh, stroke=0, fill=1)
        # soft glows
        c.saveState()
        p = c.beginPath()
        p.rect(0, H - bh, W, bh)
        c.clipPath(p, stroke=0, fill=0)
        c.setFillColor(INDIGO); c.setFillAlpha(0.22)
        c.circle(W - 70, H - 20, 150, stroke=0, fill=1)
        c.setFillColor(CYAN); c.setFillAlpha(0.10)
        c.circle(W - 190, H - bh - 30, 120, stroke=0, fill=1)
        c.restoreState()
        _gradient(c, 0, H - bh - 4, W, 4)

        # brand row
        logo = d.get("logo_path")
        x = M
        top = H - 42
        if logo:
            try:
                c.drawImage(logo, M, top - 12, height=34, width=150, preserveAspectRatio=True,
                            anchor="sw", mask="auto")
            except Exception:
                logo = None
        if not logo:
            _gradient(c, M, top - 6, 22, 22, steps=20)
            c.setFillColor(NAVY)
            c.setFont(BOLD, 12)
            c.drawCentredString(M + 11, top + 1, d["brand"][:1].upper())
            c.setFillColor(white)
            c.setFont(BOLD, 12.5)
            c.drawString(M + 31, top + 1, d["brand"])
        c.setFillColor(CYAN)
        c.setFont(BOLD, 7.5)
        c.drawRightString(W - M, top + 2, (d.get("eyebrow") or "CUSTOMER ONBOARDING").upper(), charSpace=1.6)

        c.setFillColor(white)
        size = _fit(c, self.title, BOLD, 29, CW)
        c.setFont(BOLD, size)
        c.drawString(M, H - 96, self.title)
        c.setFillColor(HexColor("#B8C1D9"))
        c.setFont(REG, 12)
        c.drawString(M, H - 116, self.subtitle)

        # meta row
        c.setFont(BOLD, 6.8)
        c.setFillColor(HexColor("#7F8BA6"))
        cols = [("PREPARED FOR", d["company"])]
        if self.confidential and d.get("contact_name"):
            cols.append(("ATTENTION", d["contact_name"]))
        cols.append(("DATE", d["date_str"]))
        xx = M
        for label, val in cols:
            c.setFont(BOLD, 6.8); c.setFillColor(HexColor("#7F8BA6"))
            c.drawString(xx, H - 139, label, charSpace=1.1)
            c.setFont(BOLD, 9.5); c.setFillColor(white)
            c.drawString(xx, H - 152, val[:44])
            xx += max(130, c.stringWidth(val[:44], BOLD, 9.5) + 34)
        self.y = H - bh - 4 - 24

    def _slim_header(self):
        c, d = self.c, self.d
        c.setFillColor(NAVY)
        c.rect(0, H - 40, W, 40, stroke=0, fill=1)
        _gradient(c, 0, H - 43, W, 3)
        drawn = False
        if d.get("logo_path"):
            try:
                c.drawImage(d["logo_path"], M, H - 31, height=20, width=90, preserveAspectRatio=True,
                            anchor="sw", mask="auto")
                drawn = True
            except Exception:
                pass
        if not drawn:
            c.setFillColor(white); c.setFont(BOLD, 10)
            c.drawString(M, H - 25, d["brand"])
        c.setFillColor(HexColor("#B8C1D9")); c.setFont(REG, 9)
        c.drawRightString(W - M, H - 25, f"{self.title}  |  {d['company']}")
        self.y = H - 43 - 30

    def _footer(self):
        c, d = self.c, self.d
        c.setStrokeColor(BORDER); c.setLineWidth(0.7)
        c.line(M, 40, W - M, 40)
        c.setFont(REG, 7.6); c.setFillColor(FAINT)
        bits = [d["brand"]] + [b for b in (d.get("support_email"), d.get("support_phone"), d.get("website")) if b]
        c.drawString(M, 27, "   |   ".join(bits))
        c.drawRightString(W - M, 27, f"Page {self.page}")
        if self.confidential:
            c.setFont(BOLD, 6.6); c.setFillColor(AMBER)
            c.drawCentredString(W / 2, 14, "CONFIDENTIAL - CONTAINS LOGIN DETAILS - PLEASE DO NOT FORWARD", charSpace=0.8)

    def need(self, h):
        if self.y - h < 46:
            self.new_page()

    # ---- content blocks -------------------------------------------------
    def para(self, text, size=10, color=TEXT, font=REG, leading=None, width=None, x=None, gap=10):
        c = self.c
        leading = leading or size * 1.5
        width = width or CW
        x = M if x is None else x
        lines = simpleSplit(text, font, size, width)
        self.need(len(lines) * leading + gap)
        c.setFont(font, size); c.setFillColor(color)
        for ln in lines:
            c.drawString(x, self.y - size, ln)
            self.y -= leading
        self.y -= gap

    def heading(self, text, sub=None):
        self.need(70)
        c = self.c
        _gradient(c, M, self.y - 13, 3.5, 15, steps=6)
        c.setFont(BOLD, 14); c.setFillColor(TEXT)
        c.drawString(M + 11, self.y - 11, text)
        self.y -= 22
        if sub:
            self.para(sub, size=9.2, color=MUTED, gap=6)
        else:
            self.y -= 4

    def chip(self, x_right, y, text, fg, bg):
        c = self.c
        w = c.stringWidth(text, BOLD, 6.8) + len(text) * 0.7 + 14
        c.setFillColor(bg)
        c.roundRect(x_right - w, y, w, 14, 7, stroke=0, fill=1)
        c.setFillColor(fg); c.setFont(BOLD, 6.8)
        c.drawString(x_right - w + 7, y + 4.3, text, charSpace=0.7)

    def field(self, x, y, w, label, value, mono=True, link=None):
        """Labelled value box; y is the top of the label."""
        c = self.c
        c.setFont(BOLD, 6.5); c.setFillColor(FAINT)
        c.drawString(x, y - 6.5, label.upper(), charSpace=0.9)
        by = y - 33
        c.setFillColor(white); c.setStrokeColor(BORDER); c.setLineWidth(0.8)
        c.roundRect(x, by, w, 22, 5, stroke=1, fill=1)
        font = MONO if mono else BOLD
        size = _fit(c, value, font, 11, w - 18)
        c.setFont(font, size)
        c.setFillColor(INDIGO if link else TEXT)
        c.drawString(x + 9, by + 7, value)
        if link:
            c.linkURL(link, (x, by, x + w, by + 22), relative=0)

    def portal_card(self, num, title, chip_text, chip_tone, desc, url, creds, bullets):
        """creds: list of (label, value) shown side by side under the web address."""
        c = self.c
        tw = CW - 36
        desc_lines = simpleSplit(desc, REG, 9, tw - 150)
        bl = []
        for b in bullets:
            bl.append(simpleSplit(b, REG, 8.8, tw - 14))
        h = 18 + 30 + len(desc_lines) * 12.5 + 8 + 40 + (44 if creds else 0) \
            + (16 + sum(len(x) for x in bl) * 12 if bl else 0) + 12
        self.need(h + 14)
        top = self.y
        c.setFillColor(CARD); c.setStrokeColor(BORDER); c.setLineWidth(0.8)
        c.roundRect(M, top - h, CW, h, 10, stroke=1, fill=1)
        x = M + 18
        y = top - 18
        # badge + title
        c.setFillColor(INDIGO_SOFT)
        c.roundRect(x, y - 24, 26, 24, 6, stroke=0, fill=1)
        c.setFillColor(INDIGO); c.setFont(BOLD, 10)
        c.drawCentredString(x + 13, y - 16, num)
        c.setFillColor(TEXT); c.setFont(BOLD, 13)
        c.drawString(x + 36, y - 16.5, title)
        fg, bg = {"amber": (AMBER, AMBER_SOFT), "good": (GOOD, GOOD_SOFT)}.get(chip_tone, (INDIGO, INDIGO_SOFT))
        self.chip(M + CW - 18, y - 19, chip_text.upper(), fg, bg)
        y -= 30
        c.setFont(REG, 9); c.setFillColor(MUTED)
        for ln in desc_lines:
            c.drawString(x + 36, y - 8, ln)
            y -= 12.5
        y -= 8
        self.field(x, y, tw, "Web address", url, link=url)
        y -= 40
        if creds:
            gap = 12
            fw = (tw - gap * (len(creds) - 1)) / len(creds)
            for i, (label, value) in enumerate(creds):
                self.field(x + i * (fw + gap), y, fw, label, value)
            y -= 44
        if bl:
            c.setFont(BOLD, 6.5); c.setFillColor(FAINT)
            c.drawString(x, y - 6.5, "WHAT YOU'LL FIND", charSpace=0.9)
            y -= 16
            for lines in bl:
                c.setFillColor(INDIGO)
                c.circle(x + 3, y - 5.2, 1.7, stroke=0, fill=1)
                c.setFont(REG, 8.8); c.setFillColor(TEXT)
                for ln in lines:
                    c.drawString(x + 12, y - 8, ln)
                    y -= 12
        self.y = top - h - 14

    def callout(self, title, text, tone="indigo"):
        c = self.c
        fg, bg = {"amber": (AMBER, AMBER_SOFT), "good": (GOOD, GOOD_SOFT)}.get(tone, (INDIGO, INDIGO_SOFT))
        lines = simpleSplit(text, REG, 9.2, CW - 40)
        h = 14 + 14 + len(lines) * 13 + 8
        self.need(h + 10)
        top = self.y
        c.setFillColor(bg)
        c.roundRect(M, top - h, CW, h, 9, stroke=0, fill=1)
        c.setFillColor(fg)
        c.roundRect(M, top - h, 4, h, 2, stroke=0, fill=1)
        c.setFont(BOLD, 10)
        c.drawString(M + 20, top - 22, title)
        c.setFont(REG, 9.2); c.setFillColor(TEXT)
        y = top - 37
        for ln in lines:
            c.drawString(M + 20, y, ln)
            y -= 13
        self.y = top - h - 10

    def formula(self, slug, example_ext, pattern):
        """Visual: [slug] + [your extension] = password"""
        c = self.c
        h = 78
        self.need(h + 12)
        top = self.y
        c.setFillColor(NAVY)
        c.roundRect(M, top - h, CW, h, 10, stroke=0, fill=1)
        c.setFont(BOLD, 6.8); c.setFillColor(CYAN)
        c.drawString(M + 20, top - 22, "HOW EVERY STAFF PASSWORD IS MADE", charSpace=1.2)
        y = top - 58
        x = M + 20

        def pill(x, text, sub, fill, fg, font=MONO):
            w = max(c.stringWidth(text, font, 13) + 26, c.stringWidth(sub, BOLD, 6.2) + 26)
            c.setFillColor(fill)
            c.roundRect(x, y, w, 28, 7, stroke=0, fill=1)
            c.setFillColor(fg); c.setFont(font, 13)
            c.drawCentredString(x + w / 2, y + 9.5, text)
            c.setFont(BOLD, 6.2); c.setFillColor(HexColor("#7F8BA6"))
            c.drawCentredString(x + w / 2, y - 10, sub.upper())
            return x + w

        def op(x, s):
            c.setFillColor(white); c.setFont(BOLD, 15)
            c.drawCentredString(x + 13, y + 9, s)
            return x + 26

        example_pw = pattern.replace("{slug}", slug).replace("{ext}", example_ext)
        x = pill(x, slug, "your site name", NAVY_2, white)
        x = op(x, "+")
        x = pill(x, example_ext, "your extension", NAVY_2, white)
        x = op(x, "=")
        x = pill(x, example_pw, "your password", CYAN, NAVY)
        self.y = top - h - 12

    def step(self, n, title, lines, value=None, link=None):
        c = self.c
        body = []
        for ln in lines:
            body += simpleSplit(ln, REG, 9.6, CW - 78)
        h = 18 + 16 + len(body) * 13.5 + (36 if value else 0) + 12
        self.need(h + 9)
        top = self.y
        c.setFillColor(CARD); c.setStrokeColor(BORDER); c.setLineWidth(0.8)
        c.roundRect(M, top - h, CW, h, 10, stroke=1, fill=1)
        _gradient(c, M + 18, top - 46, 28, 28, steps=24)
        c.setFillColor(NAVY); c.setFont(BOLD, 14)
        c.drawCentredString(M + 32, top - 37, str(n))
        x = M + 60
        c.setFillColor(TEXT); c.setFont(BOLD, 12.5)
        c.drawString(x, top - 30, title)
        y = top - 48
        c.setFont(REG, 9.6); c.setFillColor(MUTED)
        for ln in body:
            c.drawString(x, y, ln)
            y -= 13.5
        if value:
            by = y - 22
            w = CW - 78
            c.setFillColor(white); c.setStrokeColor(BORDER)
            c.roundRect(x, by, w, 24, 5, stroke=1, fill=1)
            size = _fit(c, value, MONO, 12, w - 18)
            c.setFont(MONO, size); c.setFillColor(INDIGO if link else TEXT)
            c.drawString(x + 9, by + 8, value)
            if link:
                c.linkURL(link, (x, by, x + w, by + 24), relative=0)
        self.y = top - h - 9

    def qr(self, x, y, size, url):
        """Draws a QR code with its bottom-left corner at (x, y)."""
        from reportlab.graphics import renderPDF
        from reportlab.graphics.barcode.qr import QrCodeWidget
        from reportlab.graphics.shapes import Drawing
        w = QrCodeWidget(url, barLevel="M")
        b = w.getBounds()
        bw, bh = b[2] - b[0], b[3] - b[1]
        dr = Drawing(size, size, transform=[size / bw, 0, 0, size / bh, 0, 0])
        dr.add(w)
        self.c.setFillColor(white); self.c.setStrokeColor(BORDER)
        self.c.roundRect(x - 5, y - 5, size + 10, size + 10, 6, stroke=1, fill=1)
        renderPDF.draw(dr, self.c, x, y)

    def step_fields(self, n, title, lines, fields=(), qr_url=None):
        """Numbered step card with one or more labelled value boxes and an optional QR code on the right.
        fields: list of (label, value, link_or_None)."""
        c = self.c
        qr_size = 74 if qr_url else 0
        tw = CW - 78 - (qr_size + 22 if qr_url else 0)
        body = []
        for ln in lines:
            body += simpleSplit(ln, REG, 9.6, tw)
        gap = 37                                   # distance from one box to the next
        h = 44 + len(body) * 13.5 + ((len(fields) - 1) * gap + 33 + 11 if fields else 2)
        if qr_url:
            h = max(h, qr_size + 46)
        self.need(h + 9)
        top = self.y
        c.setFillColor(CARD); c.setStrokeColor(BORDER); c.setLineWidth(0.8)
        c.roundRect(M, top - h, CW, h, 10, stroke=1, fill=1)
        _gradient(c, M + 18, top - 46, 28, 28, steps=24)
        c.setFillColor(NAVY); c.setFont(BOLD, 14)
        c.drawCentredString(M + 32, top - 37, str(n))
        x = M + 60
        c.setFillColor(TEXT); c.setFont(BOLD, 12.5)
        c.drawString(x, top - 30, title)
        y = top - 48
        c.setFont(REG, 9.6); c.setFillColor(MUTED)
        for ln in body:
            c.drawString(x, y, ln)
            y -= 13.5
        y += 4
        for label, value, link in fields:
            self.field(x, y, tw, label, value, link=link)
            y -= gap
        if qr_url:
            qx = M + CW - 18 - qr_size - 5
            qy = top - 20 - qr_size
            self.qr(qx, qy, qr_size, qr_url)
            c.setFont(BOLD, 6.2); c.setFillColor(FAINT)
            c.drawCentredString(qx + qr_size / 2, qy - 15, "SCAN WITH YOUR PHONE", charSpace=0.7)
        self.y = top - h - 7

    def bullets(self, items, size=9.4):
        c = self.c
        for it in items:
            lines = simpleSplit(it, REG, size, CW - 16)
            self.need(len(lines) * size * 1.45 + 4)
            c.setFillColor(INDIGO)
            c.circle(M + 3, self.y - size * 0.62, 1.9, stroke=0, fill=1)
            c.setFont(REG, size); c.setFillColor(TEXT)
            for ln in lines:
                c.drawString(M + 14, self.y - size, ln)
                self.y -= size * 1.45
            self.y -= 3
        self.y -= 4

    def ext_table(self, exts, show_pw):
        """Compact multi-column table of extension logins."""
        c = self.c
        has_names = any(n for _, n, _ in exts)
        ncols = 2 if has_names else 3
        gap = 14
        cw = (CW - gap * (ncols - 1)) / ncols
        row_h = 15
        i = 0
        while i < len(exts):
            self.need(row_h * 4 + 20)
            avail_rows = int((self.y - 62 - 18) // row_h)
            chunk = exts[i:i + avail_rows * ncols]
            rows = -(-len(chunk) // ncols)
            top = self.y
            for col in range(ncols):
                x = M + col * (cw + gap)
                part = chunk[col * rows:(col + 1) * rows]
                if not part:
                    continue
                c.setFillColor(NAVY)
                c.roundRect(x, top - 16, cw, 16, 4, stroke=0, fill=1)
                c.setFillColor(white); c.setFont(BOLD, 6.8)
                c.drawString(x + 8, top - 11, "USERNAME", charSpace=0.8)
                if has_names:
                    c.drawString(x + 62, top - 11, "NAME", charSpace=0.8)
                c.drawString(x + cw - (92 if has_names else cw - 78), top - 11, "PASSWORD", charSpace=0.8)
                y = top - 16
                for r, (ext, name, pw) in enumerate(part):
                    if r % 2 == 0:
                        c.setFillColor(CARD)
                        c.rect(x, y - row_h, cw, row_h, stroke=0, fill=1)
                    c.setFillColor(TEXT); c.setFont(MONO, 9)
                    c.drawString(x + 8, y - 10.5, ext)
                    if has_names:
                        c.setFont(REG, 8.6)
                        nm = name or "-"
                        while c.stringWidth(nm, REG, 8.6) > cw - 62 - 100 and len(nm) > 3:
                            nm = nm[:-2]
                        c.drawString(x + 62, y - 10.5, nm if nm == (name or "-") else nm + "...")
                    c.setFont(MONO, _fit(c, pw, MONO, 9, 86 if has_names else cw - 84))
                    c.setFillColor(TEXT if show_pw else FAINT)
                    c.drawString(x + cw - (92 if has_names else cw - 78), y - 10.5, pw if show_pw else "see rule above")
                    y -= row_h
            self.y = top - 16 - rows * row_h - 16
            i += len(chunk)

    def help_box(self, lead):
        c, d = self.c, self.d
        h = 62
        self.need(h)
        top = self.y
        c.setFillColor(NAVY)
        c.roundRect(M, top - h, CW, h, 10, stroke=0, fill=1)
        _gradient(c, M, top - h, CW, 3)
        c.setFillColor(white); c.setFont(BOLD, 12)
        c.drawString(M + 20, top - 26, "Need a hand?")
        c.setFont(REG, 9.2); c.setFillColor(HexColor("#B8C1D9"))
        c.drawString(M + 20, top - 42, lead)
        bits = [b for b in (d.get("support_email"), d.get("support_phone")) if b]
        c.setFillColor(CYAN); c.setFont(BOLD, 10)
        yy = top - 26 if len(bits) > 1 else top - 34
        for b in bits:
            c.drawRightString(M + CW - 20, yy, b)
            yy -= 16
        self.y = top - h - 14

    def finish(self):
        if not self.owns_canvas:
            return None
        self.c.save()
        return self.buf.getvalue()


# ---------------------------------------------------------------------------
def _example(d):
    exts = d.get("exts") or []
    ext = exts[0][0] if exts else "1000"
    return ext, d["pw_pattern"].replace("{slug}", d["slug"]).replace("{ext}", ext)


@themed
def build_manager_pack(d):
    show = d.get("show_passwords", True)
    hidden = "Sent separately"
    doc = Doc(d, f"Welcome to {d['brand']}", "Your access pack - everything you need to get started", True)
    first = (d.get("contact_name") or "").split(" ")[0]
    doc.para(f"Hi {first}," if first else "Hello,", size=11.5, font=BOLD, gap=4)
    n_portals = 3 if d.get("mgr_url") else 2
    doc.para(
        f"Your {d['brand']} service for {d['company']} is live. You have {'three' if n_portals == 3 else 'two'} "
        f"places to log in, each built for a different job. This pack is for you as the main contact - it holds the "
        f"administrator details, so please keep it to yourself. A separate Staff Guide is included that is safe to "
        f"share with your whole team.", size=10, color=MUTED, gap=14)

    doc.heading("Your logins")
    n = 1
    doc.portal_card(
        f"{n:02d}", d["rec_title"], "Admin only", "amber", d["rec_desc"], d["rec_url"],
        [("Username", d["rec_user"]), ("Password", d["rec_pass"] if show else hidden)], d["rec_bullets"])
    if d.get("mgr_url"):
        n += 1
        creds = []
        if d.get("mgr_user"):
            creds.append(("Username", d["mgr_user"]))
        creds.append(("Password", d["mgr_pass"] if show else hidden))
        doc.portal_card(f"{n:02d}", d["mgr_title"], "Managers", "indigo", d["mgr_desc"], d["mgr_url"],
                        creds, d["mgr_bullets"])
    n += 1
    ext, pw = _example(d)
    doc.portal_card(
        f"{n:02d}", d["ai_title"], "All staff", "good", d["ai_desc"], d["ai_url"],
        [("Username", "Their extension number"), ("Password", f"{d['slug']} + extension")], d["ai_bullets"])

    doc.heading("Getting your team started",
                "Every member of staff has their own login to the staff portal. There is nothing to set up - "
                "each login follows the same simple rule.")
    doc.formula(d["slug"], ext, d["pw_pattern"])
    exts = d.get("exts") or []
    if exts and len(exts) <= d.get("table_limit", 180):
        doc.para(f"Your {len(exts)} staff logins", size=10.5, font=BOLD, gap=6)
        doc.ext_table(exts, show)
    elif exts:
        doc.para(f"Your site has {len(exts)} extensions ({exts[0][0]} to {exts[-1][0]}). Every one follows the rule above.",
                 size=9.6, color=MUTED)
    doc.callout("Sharing with your team",
                "Send the Staff Guide to your team - it only covers the staff portal and how each person works out "
                "their own login. Please keep this access pack private, as it contains the administrator"
                + (" and manager dashboard" if d.get("mgr_url") else "") + " details.", "amber")
    doc.help_box("We're here to help you get the most from your service.")
    return doc.finish()


@themed
def build_staff_guide(d, person=None):
    """person=(extension, name, password) makes a personal copy with that login filled in."""
    if person:
        ext, name, pw = person
        doc = Doc(d, f"Your {d['brand']} login", f"Personal login for {name}" if name else f"Personal login for extension {ext}", False)
        first = (name or "").split(" ")[0]
        doc.para(f"Hi {first}," if first else "Hello,", size=11.5, font=BOLD, gap=4)
        doc.para(f"{d['company']} now uses {d['brand']}, and your personal login is ready. "
                 f"It takes about a minute to get in - just follow the three steps below.", size=10.5, color=MUTED, gap=10)
        doc.step(1, "Open your portal", ["Go to this address in your web browser. It's worth saving as a bookmark."],
                 value=d["ai_url"], link=d["ai_url"])
        doc.step(2, "Enter your username", ["Your username is your extension number."], value=ext)
        doc.step(3, "Enter your password", ["Type it exactly as shown - all lower case, no spaces."], value=pw)
    else:
        doc = Doc(d, f"Your {d['brand']} login", f"Staff quick-start guide for {d['company']}", False)
        ext, pw = _example(d)
        doc.para(f"{d['company']} now uses {d['brand']}. You have your own personal login - it takes about a minute "
                 f"to get in. Just follow the three steps below.", size=10.5, color=MUTED, gap=10)
        doc.step(1, "Open your portal", ["Go to this address in your web browser. It's worth saving as a bookmark."],
                 value=d["ai_url"], link=d["ai_url"])
        doc.step(2, "Enter your username",
                 [f"Your username is your own extension number - for example {ext}.",
                  "Not sure what your extension is? Ask your manager."])
        doc.step(3, "Enter your password",
                 [f"Your password is the word \"{d['slug']}\" followed straight away by your extension number - "
                  f"all lower case, no spaces."])
        doc.formula(d["slug"], ext, d["pw_pattern"])
    if d.get("ai_bullets"):
        doc.heading("What you'll find inside")
        doc.bullets(d["ai_bullets"])
    doc.callout("Keep it personal", "Your login shows your own calls, so please don't share it with colleagues. "
                "If you have any trouble logging in, speak to your manager first.", "indigo")
    doc.help_box("Your manager can contact us at any time.")
    return doc.finish()


@themed
def build_login_cards(d):
    """Cut-out cards, 8 per A4 page."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"{d['brand']} - Staff login cards - {d['company']}")
    cols, rows = 2, 4
    gx, gy = 16, 14
    cw = (W - 2 * 34 - gx) / cols
    ch = (H - 2 * 34 - gy * (rows - 1)) / rows
    exts = d.get("exts") or []
    for i, (ext, name, pw) in enumerate(exts):
        k = i % (cols * rows)
        if i and k == 0:
            c.showPage()
        col, row = k % cols, k // cols
        x = 34 + col * (cw + gx)
        top = H - 34 - row * (ch + gy)
        c.setFillColor(white); c.setStrokeColor(FAINT); c.setLineWidth(0.6); c.setDash(3, 3)
        c.roundRect(x, top - ch, cw, ch, 10, stroke=1, fill=1)
        c.setDash()
        # header band
        c.saveState()
        p = c.beginPath(); p.roundRect(x + 1, top - ch + 1, cw - 2, ch - 2, 9)
        c.clipPath(p, stroke=0, fill=0)
        c.setFillColor(NAVY); c.rect(x, top - 48, cw, 48, stroke=0, fill=1)
        _gradient(c, x, top - 51, cw, 3)
        c.restoreState()
        if d.get("logo_path"):
            try:
                c.drawImage(d["logo_path"], x + cw - 16 - 70, top - 33, height=17, width=70, preserveAspectRatio=True,
                            anchor="se", mask="auto")
            except Exception:
                pass
        c.setFillColor(CYAN); c.setFont(BOLD, 6.5)
        c.drawString(x + 16, top - 19, "YOUR LOGIN", charSpace=1.2)
        c.setFillColor(white)
        title = name or f"Extension {ext}"
        c.setFont(BOLD, _fit(c, title, BOLD, 13, cw - 32 - (80 if d.get("logo_path") else 0)))
        c.drawString(x + 16, top - 37, title)
        y = top - 66
        for label, val, link in (("Web address", d["ai_url"], True), ("Username", ext, False), ("Password", pw, False)):
            c.setFont(BOLD, 6.2); c.setFillColor(FAINT)
            c.drawString(x + 16, y, label.upper(), charSpace=0.9)
            c.setFont(MONO, _fit(c, val, MONO, 10.5, cw - 32))
            c.setFillColor(INDIGO if link else TEXT)
            c.drawString(x + 16, y - 14, val)
            y -= 34
        c.setFont(REG, 6.8); c.setFillColor(FAINT)
        c.drawString(x + 16, top - ch + 12, f"{d['company']}  |  Personal login - please don't share")
    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Wave softphone
# ---------------------------------------------------------------------------
def _wave_steps(doc, d, ext_value, pw_value, personal):
    doc.step_fields(1, "Download Wave",
                    ["Scan the code with your phone camera, or open the link below. The page has the app for "
                     "iPhone, Android, Windows and Mac."],
                    [("Download link", d["download_url"], d["download_url"])], qr_url=d["download_url"])
    doc.step_fields(2, "Enter the server address",
                    ["Open Wave and type the server address. It is slightly different on a phone and on a computer."],
                    [("On your mobile", d["server_mobile"], None), ("On your PC or Mac", d["server_pc"], None)])
    doc.step_fields(3, "Sign in",
                    ["Use your extension number and password." if personal else
                     "Use your own extension number and the password your manager gives you."],
                    [("User / extension", ext_value, None), ("Password", pw_value, None)])


def _wave_guide(d, person=None, canvas_=None, follow=False):
    intro = (f"Wave turns your mobile or computer into your {d['company']} phone - make and take work calls "
             f"on your office extension wherever you are. Setting it up takes three steps.")
    if person:
        ext, name, pw = person
        doc = Doc(d, "Get started with Wave", f"Personal setup guide for {name}" if name else f"Setup guide for extension {ext}",
                  False, canvas_=canvas_, follow=follow)
        first = (name or "").split(" ")[0]
        doc.para(f"Hi {first}," if first else "Hello,", size=11.5, font=BOLD, gap=3)
        doc.para(intro, size=10.2, color=MUTED, gap=6)
        _wave_steps(doc, d, ext, pw, True)
    else:
        doc = Doc(d, "Get started with Wave", f"Setup guide for {d['company']}", False, canvas_=canvas_, follow=follow)
        doc.para(intro, size=10.2, color=MUTED, gap=8)
        _wave_steps(doc, d, "Your extension number", "Provided by your manager", False)
    doc.callout("Two quick tips", "Allow notifications and the microphone when Wave asks, so calls can ring. "
                "Keep your login to yourself.", "indigo")
    doc.help_box("Any trouble signing in? Speak to your manager, or contact us.")
    return doc


@themed
def build_wave_user_guide(d, person=None):
    """Blank guide (no login filled in) or, with person=(extension, name, password), a personal copy."""
    return _wave_guide(d, person).finish()


@themed
def build_wave_personal_set(d):
    """One PDF holding every user's personal guide, one page each, with their extension and password filled in."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Wave personal setup guides - {d['company']}")
    c.setAuthor(d["brand"])
    for i, person in enumerate(d.get("exts") or []):
        _wave_guide(d, person, canvas_=c, follow=i > 0)
    c.save()
    return buf.getvalue()


@themed
def build_wave_admin_pack(d):
    show = d.get("show_passwords", True)
    doc = Doc(d, "Your Wave rollout pack", "Everything you need to get your team onto Wave", True)
    first = (d.get("contact_name") or "").split(" ")[0]
    doc.para(f"Hi {first}," if first else "Hello,", size=11.5, font=BOLD, gap=4)
    doc.para(f"Wave is the softphone app for your {d['company']} phone system. It puts each person's office extension "
             f"on their mobile or computer. This pack is for you as the main contact - it lists every user's sign-in "
             f"details, so please keep it to yourself. A separate Setup Guide is included that is safe to share.",
             size=10, color=MUTED, gap=14)
    doc.heading("How everyone gets set up")
    exts = d.get("exts") or []
    ex = exts[0] if exts else ("1000", "", "")
    doc.step_fields(1, "Download Wave",
                    ["One page has the app for iPhone, Android, Windows and Mac."],
                    [("Download link", d["download_url"], d["download_url"])], qr_url=d["download_url"])
    doc.step_fields(2, "Enter the server address",
                    ["The same for everyone at your company."],
                    [("On a mobile", d["server_mobile"], None), ("On a PC or Mac", d["server_pc"], None)])
    doc.step_fields(3, "Sign in", ["Each person uses their own extension number and password, listed below."], [])
    if exts:
        doc.y -= 8
        doc.need(60 + 15 * min(-(-len(exts) // 2), 12))
        doc.heading(f"Your {len(exts)} Wave user{'s' if len(exts) != 1 else ''}")
        doc.ext_table(exts, show)
    doc.callout("Sharing with your team",
                "Send the Setup Guide to your team and give each person their extension number and password - or ask us "
                "to email everyone their own personal guide. Please keep this pack private.", "amber")
    doc.help_box("We're here to help you get the most from your phone system.")
    return doc.finish()


# ---------------------------------------------------------------------------
# Phone and app quick guides (one A4 page each)
# Text in [square brackets] is drawn as a button, e.g. "press [Hold]".
# ---------------------------------------------------------------------------
TONES = {"good": ("#0E9F6E", "#E3F7EF"), "amber": ("#B45309", "#FDF1DC"),
         "indigo": ("#2563EB", "#E4EDFD"), "muted": ("#5E6A82", "#EEF1F7")}

PHONE_GUIDES = {
    "grp26": {
        "name": "Grandstream GRP26 desk phone",
        "short": "Grandstream GRP26 desk phones",
        "models": "GRP2612, GRP2613, GRP2614, GRP2615, GRP2624 and similar",
        "intro": "Your desk phone has dedicated HOLD and TRANSFER buttons. The labels on the screen just above the four "
                 "buttons under it are called softkeys - they change to show what you can do next.",
        "cards": [
            ("answer", "Answer & end a call", "good", [
                "Lift the handset, or press [Speaker] for hands-free, or press the flashing [Line] key.",
                "Using a headset? Press [Headset].",
                "To end the call, hang up or press the [EndCall] softkey."]),
            ("hold", "Hold & resume", "amber", [
                "During a call, press [Hold]. The line key flashes while your caller waits.",
                "To pick the call back up, press the flashing [Line] key."]),
            ("blind", "Transfer straight through", "indigo", [
                "During the call, press [Transfer]. Your caller is put on hold.",
                "Dial the extension or number.",
                "Press the [BlindTrnf] softkey. The call goes straight through and you are free."]),
            ("attended", "Transfer with an introduction", "indigo", [
                "During the call, press [Transfer]. Your caller is put on hold.",
                "Dial the extension or number, then press the [AttTrnf] softkey to call them.",
                "When they answer, introduce the caller, then press the [Transfer] softkey."]),
        ],
        "extra": ("voicemail", "Voicemail", [
            "A flashing light means you have a new message. Press [Message] and follow the spoken menu."]),
    },
    "dp720": {
        "name": "Grandstream DP720 cordless phone",
        "short": "Grandstream DP720 DECT cordless phones",
        "models": "DP720 handsets on a DP750 or DP752 base",
        "intro": "Your cordless handset has a green call key, a red end key and two softkeys under the screen. Most "
                 "call features live behind the left softkey while you're on a call.",
        "cards": [
            ("answer", "Answer & end a call", "good", [
                "Press the green [Call] key or the [Answer] softkey.",
                "For hands-free, press the [Speaker] key instead.",
                "To end the call, press the red [End] key."]),
            ("hold", "Hold & resume", "amber", [
                "During a call, press the [Hold] softkey on the right.",
                "Press the same softkey again to take the call off hold.",
                "Don't see it? Press [Options] and choose Hold."]),
            ("blind", "Transfer straight through", "indigo", [
                "During the call, press [Options] and choose Blind Transfer. Your caller is put on hold.",
                "Dial the extension or number.",
                "Press the green [Call] key to send the call across."]),
            ("attended", "Transfer with an introduction", "indigo", [
                "During the call, press [Options] and choose Attended Transfer. Your caller is put on hold.",
                "Dial the extension or number and press the green [Call] key.",
                "When they answer, introduce the caller, then press [Transfer]."]),
        ],
        "extra": ("voicemail", "Voicemail", [
            "Press [Menu], choose Voice Mail, then Play Message."]),
    },
    "yealink_t7": {
        "name": "Yealink T7 series desk phone",
        "short": "Yealink T7 series desk phones",
        "models": "T73, T74, T77 and similar",
        "intro": "Your desk phone has dedicated HOLD and TRANSFER keys. The labels along the bottom of the screen are "
                 "softkeys - press the button underneath to use them.",
        "cards": [
            ("answer", "Answer & end a call", "good", [
                "Lift the handset, or press [Speaker] for hands-free, or press [Headset].",
                "To end the call, hang up or press the [End Call] softkey."]),
            ("hold", "Hold & resume", "amber", [
                "During a call, press [Hold].",
                "Press [Hold] again or the [Resume] softkey to carry on.",
                "Several calls waiting? Use the arrow keys to pick one, then press [Resume]."]),
            ("blind", "Transfer straight through", "indigo", [
                "During the call, press [Transfer]. Your caller is put on hold.",
                "Dial the extension or number.",
                "Press the [B Transfer] softkey. The call goes straight through."]),
            ("attended", "Transfer with an introduction", "indigo", [
                "During the call, press [Transfer]. Your caller is put on hold.",
                "Dial the extension or number, then press [#] to call them.",
                "When they answer, introduce the caller, then press [Transfer] again."]),
        ],
        "extra": ("voicemail", "Voicemail", [
            "A flashing light means you have a new message. Press [Message] and follow the spoken menu."]),
    },
    "wave_mobile": {
        "name": "Wave on your mobile",
        "short": "Wave mobile app (iPhone and Android)",
        "models": "iPhone and Android",
        "intro": "Wave puts your office extension on your mobile, so you can make and take work calls wherever you are. "
                 "Calls to your extension ring in the app just like your desk phone.",
        "cards": [
            ("answer", "Answer & end a call", "good", [
                "Wave rings even when the app is closed. Tap the green [Answer] button.",
                "To end the call, tap the red [End call] button."]),
            ("hold", "Hold & resume", "amber", [
                "During a call, tap [Hold].",
                "Tap [Hold] again to carry on with the call."]),
            ("blind", "Transfer straight through", "indigo", [
                "During the call, tap [Transfer].",
                "Type the extension or number, or pick a contact.",
                "Choose [Blind]. The call goes straight through."]),
            ("attended", "Transfer with an introduction", "indigo", [
                "During the call, tap [Transfer], type the number or pick a contact, then choose [Attended].",
                "Your caller is put on hold while your colleague's phone rings.",
                "When they answer, introduce the caller, then tap [End call] to hand it over. Or tap [Transfer now] "
                "to send it before they answer."]),
        ],
        "extra": ("tip", "Not ringing?", [
            "Allow notifications and the microphone for Wave. On Android, also turn off battery optimisation for "
            "Wave so it can ring in the background."]),
    },
    "wave_desktop": {
        "name": "Wave on your Windows PC",
        "short": "Wave for Windows (desktop app)",
        "models": "Windows 10 or later (also available for Mac)",
        "intro": "Wave puts your office extension on your computer - a USB headset gives the best sound. Sign in with the "
                 "server address, your extension and password, and tick Log In Automatically.",
        "cards": [
            ("answer", "Answer & end a call", "good", [
                "A call pops up in the bottom-right corner of your screen. Click it, then click the green answer button.",
                "To end the call, click the red [End call] button."]),
            ("hold", "Hold & resume", "amber", [
                "During a call, click [More], then [Hold].",
                "Click the same button again to carry on with the call."]),
            ("blind", "Transfer straight through", "indigo", [
                "During the call, click [More], then [Transfer].",
                "Type the number or name and choose the person from the list.",
                "Click [Blind]. You drop off and the call rings through to them."]),
            ("attended", "Transfer with an introduction", "indigo", [
                "During the call, click [More], then [Transfer], and choose the person.",
                "Choose the attended option. Your caller hears hold music while your colleague's phone rings.",
                "Click [Transfer Now] to hand it over, or [Cancel Transfer] to go back to your caller."]),
        ],
        "extra": ("tip", "Handy to know", [
            "Accept updates when Wave offers them. If calls don't ring, check Windows hasn't muted Wave's notifications."]),
    },
}
GUIDE_ORDER = ["grp26", "dp720", "yealink_t7", "wave_mobile", "wave_desktop"]


def _hex(v):
    return v if not isinstance(v, str) else HexColor(v)


def _rich_tokens(text):
    out = []
    for part in re.split(r"(\[[^\]]+\])", text):
        if not part:
            continue
        if part.startswith("[") and part.endswith("]"):
            out.append(("key", part[1:-1]))
        else:
            glue = bool(out) and out[-1][0] == "key" and part[:1] in ".,;:!?)"
            for i, w in enumerate(part.split(" ")):
                if w:
                    out.append(("glue" if (glue and i == 0) else "word", w))
    return out


def _rich_layout(c, text, size, width):
    """Wraps text containing [Key] chips. Returns lines of (kind, text, width)."""
    space = c.stringWidth(" ", REG, size)
    lines, line, used = [], [], 0.0
    for kind, t in _rich_tokens(text):
        w = (c.stringWidth(t, BOLD, size - 1.4) + 11) if kind == "key" else c.stringWidth(t, REG, size)
        add = w + (space if line and kind != "glue" else 0)
        if line and used + add > width:
            lines.append(line); line, used = [], 0.0
            add = w
        if not line and kind == "glue":
            kind = "word"
        line.append((kind, t, w)); used += add
    if line:
        lines.append(line)
    return lines


def _draw_rich(c, x, y, lines, size, leading, color):
    """y = baseline of the first line."""
    space = c.stringWidth(" ", REG, size)
    for ln in lines:
        xx = x
        for i, (kind, t, w) in enumerate(ln):
            if i and kind != "glue":
                xx += space
            if kind == "key":
                h = size + 5
                c.setFillColor(HexColor("#D5DBE8"))
                c.roundRect(xx, y - 4.2, w, h, 3.5, stroke=0, fill=1)          # key shadow
                c.setFillColor(white); c.setStrokeColor(HexColor("#C3CADA")); c.setLineWidth(0.6)
                c.roundRect(xx, y - 3.2, w, h - 0.6, 3.5, stroke=1, fill=1)
                c.setFillColor(NAVY); c.setFont(BOLD, size - 1.4)
                c.drawCentredString(xx + w / 2, y, t)
            else:
                c.setFillColor(color); c.setFont(REG, size)
                c.drawString(xx, y, t)
            xx += w
        y -= leading
    return y


def _icon(c, kind, cx, cy, r, fg, bg):
    c.setFillColor(bg)
    c.circle(cx, cy, r, stroke=0, fill=1)
    c.setFillColor(fg); c.setStrokeColor(fg)
    if kind == "answer":                    # handset
        c.saveState()
        c.translate(cx, cy); c.rotate(-40)
        c.setLineWidth(r * 0.26); c.setLineCap(1)
        c.arc(-r * 0.62, -r * 0.62, r * 0.62, r * 0.62, 200, 140)
        for ang in (200, 340):
            import math
            a = math.radians(ang)
            c.circle(r * 0.62 * math.cos(a), r * 0.62 * math.sin(a), r * 0.24, stroke=0, fill=1)
        c.restoreState()
    elif kind == "hold":                    # pause bars
        bw, bh = r * 0.26, r * 0.95
        c.roundRect(cx - bw * 1.6, cy - bh / 2, bw, bh, 1, stroke=0, fill=1)
        c.roundRect(cx + bw * 0.6, cy - bh / 2, bw, bh, 1, stroke=0, fill=1)
    elif kind in ("blind", "attended"):     # arrow
        c.setLineWidth(r * 0.18); c.setLineCap(1)
        c.line(cx - r * 0.5, cy, cx + r * 0.35, cy)
        p = c.beginPath()
        p.moveTo(cx + r * 0.55, cy); p.lineTo(cx + r * 0.12, cy + r * 0.38); p.lineTo(cx + r * 0.12, cy - r * 0.38); p.close()
        c.drawPath(p, stroke=0, fill=1)
        if kind == "attended":              # small speech dot
            c.circle(cx - r * 0.5, cy + r * 0.42, r * 0.17, stroke=0, fill=1)
        c.setLineCap(0)
    elif kind == "voicemail":               # envelope
        w, h = r * 1.15, r * 0.8
        c.setLineWidth(r * 0.12)
        c.rect(cx - w / 2, cy - h / 2, w, h, stroke=1, fill=0)
        c.line(cx - w / 2, cy + h / 2, cx, cy - h * 0.05); c.line(cx, cy - h * 0.05, cx + w / 2, cy + h / 2)
    else:                                   # tip: lightbulb-ish "i"
        c.setFont(BOLD, r * 1.2)
        c.drawCentredString(cx, cy - r * 0.42, "i")


def _tone(tone):
    fg, bg = TONES.get(tone, (None, None))
    return (_hex(fg) if fg else INDIGO), (_hex(bg) if bg else INDIGO_SOFT)


def _guide_card(c, x, top, w, icon, title, tone, steps, size=9.6, measure=False, height=None):
    leading = size * 1.62
    inner = w - 32 - 18
    laid = [_rich_layout(c, s, size, inner) for s in steps]
    h = 22 + 26 + sum(len(l) * leading for l in laid) + (len(laid) - 1) * 4 + 10
    if measure:
        return h
    h = max(h, height or 0)
    fg, bg = _tone(tone)
    c.setFillColor(CARD); c.setStrokeColor(BORDER); c.setLineWidth(0.8)
    c.roundRect(x, top - h, w, h, 10, stroke=1, fill=1)
    c.setFillColor(fg)
    c.roundRect(x, top - h, 4, h, 2, stroke=0, fill=1)
    _icon(c, icon, x + 30, top - 25, 12, fg, bg)
    c.setFillColor(TEXT); c.setFont(BOLD, 11.5)
    c.drawString(x + 50, top - 29, title)
    y = top - 52
    for i, lines in enumerate(laid):
        if len(laid) > 1:
            c.setFillColor(fg); c.setFont(BOLD, 8.5)
            c.drawRightString(x + 27, y, f"{i + 1}")
        y = _draw_rich(c, x + 32, y, lines, size, leading, TEXT) - 4
    return h


def _device_page(d, key, canvas_=None, follow=False, page_start=0):
    g = PHONE_GUIDES[key]
    doc = Doc(dict(d, eyebrow="Quick guide"), g["name"], "The everyday basics: answer, hold and transfer", False,
              canvas_=canvas_, follow=follow, page_start=page_start)
    c = doc.c
    doc.para(g["intro"], size=9.8, color=MUTED, gap=4)
    doc.para(f"Covers: {g['models']}", size=8, color=FAINT, gap=8)
    gap = 12
    cw = (CW - gap) / 2
    cards = g["cards"]
    for row in range(0, len(cards), 2):
        pair = cards[row:row + 2]
        hs = [_guide_card(c, 0, 0, cw, *card, measure=True) for card in pair]
        rh = max(hs)
        doc.need(rh + gap)
        for i, card in enumerate(pair):
            _guide_card(c, M + i * (cw + gap), doc.y, cw, *card, height=rh)
        doc.y -= rh + gap
    ic, title, steps = g["extra"]
    h = _guide_card(c, 0, 0, CW, ic, title, "muted", steps, measure=True)
    doc.need(h + gap)
    _guide_card(c, M, doc.y, CW, ic, title, "muted", steps)
    doc.y -= h + gap
    note = "Buttons and on-screen options are shown like [this]. The exact wording can vary slightly with your software version."
    lines = _rich_layout(c, note, 8.2, CW)
    doc.need(len(lines) * 14 + 10)
    doc.y = _draw_rich(c, M, doc.y - 9, lines, 8.2, 14, FAINT) - 6
    doc.help_box("Stuck? Speak to your manager, or contact us.")
    return doc


@themed
def build_device_guide(d, key):
    return _device_page(d, key).finish()


@themed
def build_device_guides(d, keys):
    """One PDF, one page per chosen guide, in the standard order."""
    keys = [k for k in GUIDE_ORDER if k in keys]
    if not keys:
        return None
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Phone and app quick guides - {d['company']}")
    c.setAuthor(d["brand"])
    for i, k in enumerate(keys):
        _device_page(d, k, canvas_=c, follow=i > 0, page_start=i)
    c.save()
    return buf.getvalue()
