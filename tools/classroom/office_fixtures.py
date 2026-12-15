"""Generate small Open XML fixtures in memory with QA-only libraries."""
import base64
import io
import json
from docx import Document
from pptx import Presentation
from openpyxl import Workbook

doc=Document();doc.add_paragraph("Demo: practise introductions.")
deck=Presentation()
slide=deck.slides.add_slide(deck.slide_layouts[0]);slide.shapes.title.text="Demo lesson"
# The pilot accepts XML and images, not opaque printer-driver binaries.
for key,rel in list(deck.part.rels.items()):
    if rel.reltype.endswith("/printerSettings"):
        for element in list(deck.part._element.iter()):
            for attr,value in list(element.attrib.items()):
                if value==key: del element.attrib[attr]
        deck.part.drop_rel(key)
sheet=Workbook();sheet.active["A1"]="Vocabulary"
files={}
for suffix,obj in [("docx",doc),("pptx",deck),("xlsx",sheet)]:
    out=io.BytesIO();obj.save(out);files[suffix]=base64.b64encode(out.getvalue()).decode("ascii")
print(json.dumps(files))
