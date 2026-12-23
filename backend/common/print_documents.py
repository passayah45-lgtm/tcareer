"""Fixed-layout PDF exports. Only glyph IDs, not user strings, enter PDF operators."""
from io import BytesIO
from pathlib import Path
from unicodedata import bidirectional, combining, normalize

import png
from fontTools.ttLib import TTFont
from pydyf import PDF, Array, Dictionary, Stream, String


FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
NAVY = "0.09 0.16 0.26"
BLUE = "0.13 0.29 0.61"


def pdf_dict(**fields):
    return Dictionary(fields)


def reference(pdf, obj):
    pdf.add_object(obj)
    return obj.reference


class Document:
    def __init__(self, landscape=False):
        self.pdf = PDF()
        self.width, self.height = (842, 595) if landscape else (595, 842)
        self.pages = [[]]
        self.resources = Dictionary()
        self.font_data = FONT.read_bytes()
        self.font = TTFont(BytesIO(self.font_data))
        self.cmap = self.font.getBestCmap()
        self.scale = 1000 / self.font["head"].unitsPerEm
        self.glyphs = {}
        self.y = self.height - 56

    def glyph(self, char):
        # Never publish a corrupted name. The services retain the original record
        # and omit the export if the fixed-layout font cannot render it faithfully.
        name = self.cmap.get(ord(char))
        if not name or combining(char) or bidirectional(char) in {"R", "AL", "AN"}:
            raise ValueError("Unsupported document text")
        gid = self.font.getGlyphID(name)
        advance = round(self.font["hmtx"][name][0] * self.scale)
        if gid in self.glyphs and self.glyphs[gid][1] != char:
            raise ValueError("Ambiguous document glyph")
        self.glyphs[gid] = (advance, char)
        return gid, advance

    def lines(self, value, size, width):
        space, gap = self.glyph(" ")
        for paragraph in normalize("NFC", str(value)).splitlines():
            line, length = [], 0
            for word in paragraph.split():
                if len(word) > 4096:
                    raise ValueError("Word too long")
                letters = [self.glyph(char) for char in word]
                if line and (length + gap + sum(a for _, a in letters)) * size > width * 1000:
                    yield line, length * size / 1000
                    line, length = [], 0
                if line:
                    line.append(space)
                    length += gap
                for gid, advance in letters:
                    if (length + advance) * size > width * 1000:
                        yield line, length * size / 1000
                        line, length = [], 0
                    line.append(gid)
                    length += advance
            if line:
                yield line, length * size / 1000

    def text(self, value, size=11, color=NAVY, center=None, width=None):
        if not value:
            return
        for gids, length in self.lines(value, size, width or self.width - 90):
            if self.y < 54:
                if self.width > self.height or len(self.pages) >= 32:
                    raise ValueError("Document too long")
                self.pages.append([])
                self.y = self.height - 56
            x = 45 if center is None else center - length / 2
            encoded = "".join(f"{gid:04x}" for gid in gids)
            self.pages[-1].append(f"BT /F {size} Tf {color} rg {x:.2f} {self.y:.2f} Td <{encoded}> Tj ET")
            self.y -= size * 1.4

    def embed_font(self):
        # Use the same trusted font for layout and printing. ToUnicode keeps text searchable.
        data = self.font_data
        file = reference(self.pdf, Stream([data], {"Length1": len(data)}, compress=True))
        descriptor = reference(self.pdf, pdf_dict(
            Type="/FontDescriptor", FontName="/DejaVuSans", Flags=4, FontFile2=file,
            FontBBox=Array([round(getattr(self.font["head"], k) * self.scale)
                            for k in ("xMin", "yMin", "xMax", "yMax")]),
            Ascent=round(self.font["hhea"].ascent * self.scale),
            Descent=round(self.font["hhea"].descent * self.scale),
            CapHeight=round(self.font["glyf"]["H"].yMax * self.scale), StemV=80, ItalicAngle=0))
        widths, mapping = Array(), []
        for gid, (advance, char) in sorted(self.glyphs.items()):
            widths.extend([gid, Array([advance])])
            mapping.append(f"<{gid:04x}> <{char.encode('utf-16-be').hex()}>")
        system = pdf_dict(Registry=String("Adobe"), Ordering=String("Identity"), Supplement=0)
        descendant = reference(self.pdf, pdf_dict(
            Type="/Font", Subtype="/CIDFontType2", BaseFont="/DejaVuSans", W=widths,
            CIDToGIDMap="/Identity", CIDSystemInfo=system, FontDescriptor=descriptor))
        cmap = Stream(["/CIDInit /ProcSet findresource begin 12 dict begin begincmap",
                       "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
                       "/CMapName /TCUnicode def /CMapType 2 def",
                       "1 begincodespacerange <0000> <FFFF> endcodespacerange"], compress=True)
        for pos in range(0, len(mapping), 100):
            chunk = mapping[pos:pos+100]
            cmap.stream.extend([f"{len(chunk)} beginbfchar", *chunk, "endbfchar"])
        cmap.stream.append("endcmap CMapName currentdict /CMap defineresource pop end end")
        self.resources["Font"] = pdf_dict(F=reference(self.pdf, pdf_dict(
            Type="/Font", Subtype="/Type0", BaseFont="/DejaVuSans", Encoding="/Identity-H",
            DescendantFonts=Array([descendant]), ToUnicode=reference(self.pdf, cmap))))

    def finish(self):
        self.embed_font()
        self.font.close()
        for page in self.pages:
            self.pdf.add_page(pdf_dict(
                Type="/Page", Parent=self.pdf.pages.reference, Resources=self.resources,
                MediaBox=Array([0, 0, self.width, self.height]),
                Contents=reference(self.pdf, Stream(page, compress=True))))
        output = BytesIO()
        self.pdf.write(output)
        return output.getvalue()


def certificate_pdf(student, course, issued, number, qr):
    doc = Document(landscape=True)
    w, h, rows, _ = png.Reader(bytes=qr).asRGB8()
    if not 0 < w == h <= 2048:
        raise ValueError("Invalid verification QR")
    image = Stream([b"".join(bytes(row) for row in rows)], dict(
        Type="/XObject", Subtype="/Image", Width=w, Height=h,
        ColorSpace="/DeviceRGB", BitsPerComponent=8), compress=True)
    doc.resources["XObject"] = pdf_dict(QR=reference(doc.pdf, image))
    doc.pages[0].extend([f"{NAVY} RG 2 w 24 24 794 547 re S",
                         f"{BLUE} RG 0.6 w 36 36 770 523 re S",
                         "q 84 0 0 84 601 90 cm /QR Do Q"])
    doc.y = 513
    for value, size, color in (("T-Career", 18, BLUE), ("Certificate of Completion", 26, NAVY),
                               ("This certifies that", 12, NAVY), (student, 25, BLUE),
                               ("has successfully completed the course", 12, NAVY),
                               (course, 20, BLUE), (f"Issued on {issued}", 12, NAVY)):
        value = " ".join(str(value).split())
        while size > 10 and len(list(doc.lines(value, size, 700))) > 1:
            size -= 1
        doc.text(value, size, color, center=421, width=700)
        doc.y -= 8
    if doc.y < 174:
        raise ValueError("Certificate text exceeds available space")
    for x, label, detail in ((188, "Certificate ID", number), (415, "T-Career Platform", "AI-Powered Learning")):
        doc.y = 130
        doc.text(label, 13, BLUE, x, 210)
        doc.text(detail, 11, NAVY, x, 210)
    doc.y = 80
    doc.text("Scan to verify", 10, NAVY, 643)
    return doc.finish()


def resume_pdf(resume, skills, certificates):
    user = resume.user
    portfolio = getattr(user, "portfolio", None)

    def join(*values, sep=" | "):
        return sep.join(str(v) for v in values if v)

    entries = []
    for job in resume.experience or ():
        entries.append(dict(title=job.get("title") or "",
                            subtitle=join(job.get("company"), job.get("location")),
                            dates=join(job.get("start_date"), "Present" if job.get("is_current")
                                       else job.get("end_date"), sep=" - "),
                            description=job.get("description") or ""))
    education = []
    for item in resume.education or ():
        education.append(dict(title=item.get("institution") or "",
                              subtitle=join(item.get("degree"), item.get("field"), item.get("grade")),
                              dates=join(item.get("start_year"), item.get("end_year"), sep=" - "),
                              description=item.get("description") or ""))
    awards = [dict(title=c.course.title, subtitle=c.cert_number, dates=c.issued_at.strftime("%b %Y"),
                   description="T-Career") for c in certificates]
    doc = Document()
    doc.text(user.get_full_name(), 23, BLUE)
    doc.text(resume.target_role, 13)
    doc.text(join(user.email, *(getattr(portfolio, attr, "") for attr in
                               ("location", "linkedin_url", "github_url"))), 10)
    for label, value in (("Summary", resume.summary), ("Experience", entries),
                         ("Education", education), ("Skills", join(*skills)), ("Certificates", awards)):
        if not value:
            continue
        doc.y -= 15
        if doc.y < 105:
            doc.y = 0
        doc.text(label, 15, BLUE)
        if isinstance(value, str):
            doc.text(value)
            continue
        for entry in value:
            doc.text(join(entry["title"], entry["dates"]), 12)
            doc.text(entry["subtitle"], 10, BLUE)
            doc.text(entry["description"])
            doc.y -= 6
    doc.text("Generated by T-Career", 9, BLUE)
    return doc.finish()
