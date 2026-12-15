"""Synthetic assets for the explicitly requested disposable insight-review fixture."""
import base64
import hashlib
import io
from pathlib import Path
import subprocess
from uuid import uuid4
import av
from PIL import Image
from pypdf import PdfWriter
from django.core.files.base import ContentFile
from apps.profiles.activity_content import evaluate
from apps.profiles.classroom_models import ClassroomActivity, ClassroomAttachment, TeachingPage
from apps.profiles.lesson_files import codec, storage
from video_fixtures import clip


def populate(room, message):
    script = Path(__file__).resolve().parents[3] / "frontend/tests/insight-example-page.mjs"
    snapshot = base64.b64decode(subprocess.check_output(["node", str(script)]), validate=True)
    TeachingPage.objects.create(room=room, title="Daily routines", snapshot=snapshot, revision=1,
                                modified_at=room.end, has_notes=True, has_drawing=True)
    TeachingPage.objects.create(room=room, title="Practice", number=2, position=2, has_notes=False, has_drawing=False)
    questions = [
        ("choice", "She ___ daily.", ["read", "reads"], ["reads"], "Use reads with she."),
        ("multi", "Select the verbs.", ["read", "write", "blue"], ["read","write"], "Read and write describe actions."),
        ("short", "Describe a morning habit.", [], ["I read each morning."], "Use the present simple."),
    ]
    content={"questions":[dict(kind=k,prompt=p,choices=c,expected=e,explanation=x) for k,p,c,e,x in questions]}
    answers=["reads",["read","blue"],"I read each morning."]
    feedback="Your written sentence describes a daily habit clearly."
    ClassroomActivity.objects.create(room=room,client_id=uuid4(),page=1,position=2,state="completed",
        definition=dict(kind="quiz",title="QA: daily routines",instructions="Choose or write your answers.",reveal="manual",content=content),
        answers=answers,grade=evaluate(content,answers),released=True,feedback=feedback,shared_feedback=feedback)
    pdf=io.BytesIO();writer=PdfWriter();writer.add_blank_page(160,200);writer.write(pdf)
    png=io.BytesIO();Image.new("RGB",(120,80),"#b8deee").save(png,format="PNG")
    audio=io.BytesIO()
    with av.open(audio,"w",format="ogg") as container:
        stream=container.add_stream("libopus",rate=48000);stream.layout="mono"
        for _ in range(64):
            frame=av.AudioFrame(format="s16",layout="mono",samples=960);frame.sample_rate=48000
            frame.planes[0].update(bytes(frame.planes[0].buffer_size))
            for packet in stream.encode(frame):container.mux(packet)
        for packet in stream.encode(None):container.mux(packet)
    for name,kind,raw in [("QA worksheet.pdf","pdf",pdf.getvalue()),("QA color sample.png","png",png.getvalue()),
                          ("QA silent audio.ogg","voice",audio.getvalue()),("QA video sample.mp4","mp4",clip("mp4"))]:
        data,meta=codec(raw,kind)
        blob=storage().save(uuid4().hex,ContentFile(data))
        ClassroomAttachment.objects.create(room=room,sender=message.sender,message=message,client_id=uuid4(),
            name=name,blob=blob,size=len(data),digest=hashlib.sha256(raw).hexdigest(),**meta)

