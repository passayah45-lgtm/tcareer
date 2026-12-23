"""Local, time-limited lesson file decoder. Never print participant content."""
import io
import json
import logging
import math
from pathlib import Path, PurePosixPath
import sys
import zipfile

from defusedxml import ElementTree
if __package__:
    from .still_image import EXT, still
else:
    from still_image import EXT, still

OFFICE = {
    "docx": ("word/document.xml", "wordprocessingml.document", "document"),
    "pptx": ("ppt/presentation.xml", "presentationml.presentation", "presentation"),
    "xlsx": ("xl/workbook.xml", "spreadsheetml.sheet", "workbook"),
}


def require(condition):
    if not condition:
        raise ValueError("Unsupported lesson material")


def image(data, ext):
    require(ext in ("png", "jpg", "jpeg"))
    return still(data, EXT[ext])


def office(data, ext):
    part, kind, root=OFFICE[ext]
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries=z.infolist()
        require(len(entries)<=2000 and sum(e.file_size for e in entries)<=64*1024**2)
        names=z.namelist()
        require(len({n.casefold() for n in names})==len(names))
        main="application/vnd.openxmlformats-officedocument."+kind
        manifest=ElementTree.fromstring(z.read("[Content_Types].xml"))
        require(any(e.get("PartName")=="/"+part and e.get("ContentType")==main+".main+xml" for e in manifest))
        require(ElementTree.fromstring(z.read(part)).tag.endswith("}"+root))
        require(any(e.get("Type","").endswith("/officeDocument") and e.get("Target","").lstrip("/")==part
                    for e in ElementTree.fromstring(z.read("_rels/.rels"))))
        for e in entries:
            n=e.filename
            require(not (e.flag_bits&1 or n.startswith("/") or "\\" in n or ":" in n or ".." in PurePosixPath(n).parts))
            require(not any(k in n.lower() for k in ("vbaproject","activex","embeddings/","externallinks/","macrosheets/","connections.xml")))
            if e.is_dir(): continue
            suffix=".rels" if n.endswith(".rels") else PurePosixPath(n).suffix.lower()
            if suffix in (".png",".jpeg",".jpg"):
                image(z.read(e),suffix[1:])
            else:
                require(suffix in (".xml",".rels"))
                tree=ElementTree.fromstring(z.read(e))
                if suffix==".rels":
                    require(all(x.get("TargetMode","").lower()!="external" and ":" not in x.get("Target","") for x in tree))
                if n=="[Content_Types].xml":
                    require(all(not any(w in x.get("ContentType","").lower() for w in ("macroenabled","vba","activex","oleobject")) for x in tree))
                if ext=="docx":
                    require(not any(x.tag.rsplit("}",1)[-1] in ("fldSimple","instrText","altChunk") for x in tree.iter()))
                if ext=="xlsx":
                    require(not any(x.tag.rsplit("}",1)[-1] in ("ddeLink","oleLink","externalReference") or
                                    (x.tag.rsplit("}",1)[-1] in ("f","definedName") and
                                    any(t in (x.text or "").upper() for t in ("[","|","WEBSERVICE","HYPERLINK","RTD(","DDE(","CALL(","REGISTER.ID")))
                                    for x in tree.iter()))
        return main


def pdf(data):
    from pypdf import PdfReader
    from pypdf.generic import DictionaryObject, ArrayObject, IndirectObject
    require(data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF"))
    doc=PdfReader(io.BytesIO(data),strict=True)
    require(not doc.is_encrypted and 0<len(doc.pages)<=500)
    forbidden={"/JS","/JavaScript","/AA","/OpenAction","/Launch","/RichMedia","/EmbeddedFiles","/EF","/XFA","/AcroForm","/A","/Filespec","/Movie","/Sound","/3D"}
    todo=[doc.trailer];seen=set();budget=100000
    while todo:
        item=todo.pop();budget-=1;require(budget>0)
        if isinstance(item,IndirectObject):
            key=(item.idnum,item.generation)
            if key not in seen:
                seen.add(key);todo.append(item.get_object())
        elif isinstance(item,DictionaryObject):
            require(not forbidden.intersection(item) and str(item.get("/Type")) not in forbidden and str(item.get("/Subtype")) not in forbidden)
            if hasattr(item,"get_data"): require("/F" not in item)
            todo.extend(item.values())
        elif isinstance(item,ArrayObject): todo.extend(item)
    return len(doc.pages)


def pdf_preview(data,number):
    import png
    import pypdfium2 as pdfium
    with pdfium.PdfDocument(data) as doc:
        page=doc[number-1]
        try:
            width,height=page.get_size()
            require(0<min(width,height) and math.isfinite(max(width,height)))
            bitmap=page.render(scale=min(2,1400/max(width,height)), rev_byteorder=True,
                               force_bitmap_format=pdfium.raw.FPDFBitmap_BGR)
            try:
                buf=io.BytesIO()
                rows = (bytes(bitmap.buffer[i:i+bitmap.width*3])
                        for i in range(0, bitmap.height*bitmap.stride, bitmap.stride))
                png.Writer(bitmap.width, bitmap.height, greyscale=False).write(buf, rows)
                return buf.getvalue()
            finally: bitmap.close()
        finally: page.close()


def voice(data,limit):
    import av
    require(data.startswith(b"\x1aE\xdf\xa3") or data.startswith(b"OggS"))
    output=io.BytesIO()
    with av.open(io.BytesIO(data),format="ogg" if data.startswith(b"OggS") else "matroska") as src:
        require(len(src.streams)==1 and len(src.streams.audio)==1 and src.streams.audio[0].codec_context.name=="opus")
        with av.open(output,"w",format="ogg") as dst:
            track=dst.add_stream("libopus",rate=48000);track.layout="mono";track.bit_rate=48000
            convert=av.AudioResampler(format="s16",layout="mono",rate=48000)
            count=0
            def encode(frames):
                nonlocal count
                for f in frames:
                    f.pts=count;count+=f.samples
                    require(count<=48000*limit)
                    for packet in track.encode(f): dst.mux(packet)
            for frame in src.decode(audio=0):
                frame.pts=None;encode(convert.resample(frame))
            encode(convert.resample(None));require(count>0)
            for packet in track.encode(None): dst.mux(packet)
    return output.getvalue(),max(1,round(count/48))


def video(data,kind,seconds):
    import av
    if kind=="webm":
        require(data.startswith(b"\x1aE\xdf\xa3") and b"\x42\x82\x84webm" in data[:256])
    else:
        require(data[4:8]==b"ftyp" and data[8:12] in (b"isom",b"iso2",b"mp41",b"mp42",b"avc1",b"iso5",b"iso6",b"M4V "))
    with av.open(io.BytesIO(data),format="mov" if kind=="mp4" else "matroska",
                 options={"protocol_whitelist":"pipe","enable_drefs":"0"}) as src:
        require(len(src.streams.video)==1 and len(src.streams.audio)<=1 and len(src.streams)==1+len(src.streams.audio))
        stream=src.streams.video[0]
        require(stream.codec_context.name in (("h264","av1") if kind=="mp4" else ("vp8","vp9","av1")))
        require(0<stream.width*stream.height<=4096*2160)
        if src.streams.audio: require(src.streams.audio[0].codec_context.name in ("opus","aac","vorbis"))
        require(src.duration is None or 0<src.duration<=seconds*av.time_base)
        first,last,frames=None,None,0
        for packet in src.demux():
            if not packet.size: continue
            require(packet.pts is not None and packet.time_base)
            start=float(packet.pts*packet.time_base)
            end=start+float(max(0,packet.duration or 0)*packet.time_base)
            first=start if first is None else min(first,start)
            last=end if last is None else max(last,end)
            require(last-first<=seconds+0.1)
            if packet.stream.type=="video":
                for frame in packet.decode():
                    require(0<frame.width*frame.height<=4096*2160)
                    frames+=1
                    require(frames<=seconds*120)
        frames+=sum(1 for _ in stream.codec_context.decode(None))
        require(frames and first is not None)
        duration=max((src.duration or 0)/av.time_base,last-max(0,first))
        require(0<duration<=seconds)
        return round(duration*1000)


def process(source,target,kind,limit):
    data=source.read_bytes(); meta={}
    if kind.startswith("page:"):
        data=pdf_preview(data,int(kind.split(":")[1]));mime="image/png"
    elif kind in ("png","jpg","jpeg"):
        data=image(data,kind);mime="image/png" if kind=="png" else "image/jpeg"
    elif kind in OFFICE: mime=office(data,kind)
    elif kind=="pdf": meta["pages"]=pdf(data);mime="application/pdf"
    elif kind=="txt":
        text=data.decode("utf-8-sig")
        require(all(c.isprintable() or c in "\n\r\t" for c in text) and not text.lstrip().lower().startswith(("<html","<!doctype","<script","<svg","#!","<?xml","%pdf")))
        mime="text/plain"
    elif kind in ("mp4","webm"):
        meta["duration_ms"]=video(data,kind,limit);mime="video/"+kind
    elif kind=="voice":
        data,meta["duration_ms"]=voice(data,limit);mime="audio/ogg"
    else: raise ValueError()
    target.write_bytes(data)
    return {"mime":mime,**meta}


if __name__=="__main__":
    logging.disable(logging.CRITICAL)
    try: print(json.dumps(process(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]))))
    except Exception: sys.exit(1)
