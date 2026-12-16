import io
from uuid import uuid4
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from apps.profiles.test_classroom_chat import ready, logged, live, action, url, post, payload, calendar_offer_fixture, booked_lesson_fixture
from apps.profiles.classroom_models import ClassroomAttachment
from apps.users.tests.factories import UserFactory
from apps.profiles.lesson_files import codec

pytestmark=pytest.mark.django_db

def stage(c,path,name,content,key=None,kind="file"):
    return c.post(path+"uploads/",{"kind":kind,"client_id":str(key or uuid4()),"file":SimpleUploadedFile(name,content)},format="multipart")

def test_file_authority_retry_quota_archive(ready,settings,tmp_path):
    settings.CLASSROOM_FILES_ROOT=tmp_path
    b,student,instructor,_=ready
    teacher,learner=logged(instructor),logged(student)
    root=url(b)+"classroom/"
    t,l=[root+c.post(root).data["lease"]+"/chat/" for c in (teacher,learner)]; key=uuid4()
    assert stage(learner,t,"notes.txt",b"Notes").status_code==404
    a=stage(teacher,t,"notes.txt",b"Notes",key)
    assert a.status_code==201,a.data
    assert stage(teacher,t,"notes.txt",b"Notes",key).data==a.data
    assert stage(teacher,t,"notes.txt",b"Other",key).status_code==400
    settings.CLASSROOM_LESSON_FILE_BYTES=5
    assert stage(learner,l,"x.txt",b"x").status_code==400
    row=ClassroomAttachment.objects.get(); download=url(b)+"materials/"+str(row.room_id)+"/files/"+str(row.pk)+"/"
    assert learner.get(download).status_code==404
    msg={"attachments":[str(row.pk)],"client_id":str(uuid4())}
    assert action(learner,l,msg).status_code==400
    assert action(teacher,t,{**msg,"attachments":[str(row.pk)]*6}).status_code==400
    assert action(teacher,t,msg).status_code==201
    assert action(teacher,t,msg).status_code==200
    assert learner.get(l).data["messages"][0]["attachments"]==[a.data]
    assert logged(UserFactory()).get(download).status_code==404
    from apps.profiles.test_lesson_extensions import create_other
    other=create_other(b)
    assert teacher.get(download.replace(str(b.pk),str(other.pk))).status_code==404
    assert post(b,b.instructor.user,payload(b,b.instructor.user,"cancel",urgent=True,reason="Private")).status_code==200
    for c,path in [(teacher,t),(learner,l)]:
        assert stage(c,path,"new.txt",b"new").status_code==403
        resp=c.get(download);assert b"".join(resp.streaming_content)==b"Notes"
        assert "attachment" in resp["Content-Disposition"] and resp["X-Content-Type-Options"]=="nosniff"

def test_file_types_and_discard(live,settings,tmp_path):
    settings.CLASSROOM_FILES_ROOT=tmp_path
    _,(teacher,_),paths,_=live
    path=paths[0]+"chat/"
    for name in ["wrong.png","ordinary.pdf","not-office.docx","no.exe","unknown.zip","macro.xlsm"]:
        assert stage(teacher,path,name,b"ordinary text").status_code==400
    for name in ["CON.txt",".hidden.txt","misleading:notes.txt"]:
        assert stage(teacher,path,name,b"Ordinary text").status_code==400
    settings.CLASSROOM_FILE_BYTES=3
    assert stage(teacher,path,"long.txt",b"long").status_code==400
    settings.CLASSROOM_FILE_BYTES=25*1024**2
    key=uuid4(); buffer=io.BytesIO();Image.new("RGB",(16,16)).save(buffer,"PNG")
    assert stage(teacher,path,"sample.png",buffer.getvalue(),key).status_code==201
    assert teacher.delete(path+"uploads/"+str(key)+"/").status_code==204
    assert not ClassroomAttachment.objects.exists()

def test_pdf_and_opus_validation():
    from pypdf import PdfWriter
    import av
    from rest_framework.exceptions import ValidationError
    doc=PdfWriter();doc.add_blank_page(100,100);b=io.BytesIO();doc.write(b)
    assert codec(b.getvalue(),"pdf")[1]["pages"]==1
    assert codec(b.getvalue(),"page:1")[0].startswith(b"\x89PNG")
    out=io.BytesIO()
    with av.open(out,"w",format="ogg") as container:
        track=container.add_stream("libopus",rate=48000);track.layout="mono"
        for i in range(100):
            frame=av.AudioFrame(format="s16",layout="mono",samples=960)
            frame.sample_rate=48000;frame.planes[0].update(bytes(frame.planes[0].buffer_size))
            for pkt in track.encode(frame):container.mux(pkt)
        for pkt in track.encode(None):container.mux(pkt)
    data,meta=codec(out.getvalue(),"voice")
    assert 1950<=meta["duration_ms"]<=2050 and data.startswith(b"OggS")
    from django.test import override_settings
    with override_settings(CLASSROOM_VOICE_SECONDS=1),pytest.raises(ValidationError):codec(out.getvalue(),"voice")
    with pytest.raises(ValidationError):codec(b"not audio","voice")


def test_extended_lesson_file_access_after_expiry(live,settings,tmp_path):
    from datetime import timedelta
    from apps.profiles.test_lesson_extensions import ask, decide
    settings.CLASSROOM_FILES_ROOT=tmp_path
    booking,clients,paths,clock=live
    assert decide(live,ask(live).data["id"]).status_code==200
    clock[0]=booking.end+timedelta(seconds=1)
    path=paths[1]+"chat/"
    file=stage(clients[1],path,"worksheet.txt",b"Test worksheet")
    assert file.status_code==201
    assert action(clients[1],path,{"client_id":str(uuid4()),"attachments":[file.data["id"]]}).status_code==201
    row=ClassroomAttachment.objects.get()
    download=url(booking)+f"materials/{row.room_id}/files/{row.pk}/"
    clock[0]=booking.end+timedelta(minutes=15)
    for client,lease in zip(clients,paths):
        assert stage(client,lease+"chat/","new.txt",b"New").status_code==403
        assert b"".join(client.get(download).streaming_content)==b"Test worksheet"


@pytest.mark.django_db(transaction=True)
def test_concurrent_staging_and_abandoned_cleanup(ready,settings,tmp_path):
    from datetime import timedelta
    from django.core.management import call_command
    from django.utils import timezone
    from apps.profiles.test_lesson_extensions import race
    settings.CLASSROOM_FILES_ROOT=tmp_path;settings.CLASSROOM_LESSON_FILE_BYTES=5
    b,student,instructor,_=ready
    family=str(uuid4()); root=url(b)+"classroom/"
    t=root+logged(instructor,family).post(root).data["lease"]+"/chat/"
    key=uuid4()
    def same():return stage(logged(instructor,family),t,"x.txt",b"1234",key).status_code
    assert sorted(race(same,same))==[200,201]
    row=ClassroomAttachment.objects.get()
    assert len(list(tmp_path.iterdir()))==1
    l=logged(student);path=root+l.post(root).data["lease"]+"/chat/"
    def other():return stage(l,path,"word.txt",b"B").status_code
    def another():return stage(logged(instructor,family),t,"word.txt",b"A").status_code
    assert sorted(race(other,another))==[201,400]
    assert action(logged(instructor,family),t,{"client_id":str(uuid4()),"attachments":[str(row.pk)]}).status_code==201
    ClassroomAttachment.objects.update(created_at=timezone.now()-timedelta(hours=3))
    call_command("expire_lesson_uploads")
    assert list(ClassroomAttachment.objects.values_list("pk",flat=True))==[row.pk]
    assert (tmp_path/row.blob).exists() and len(list(tmp_path.iterdir()))==1
