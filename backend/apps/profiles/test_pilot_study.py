from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier

import pytest
from django.db import close_old_connections, connections
from django.utils import timezone
from apps.profiles.education_models import AcademicItem, AcademicRelease, PracticeAttempt
from apps.profiles.test_english_education import BASE, people, resource
from apps.profiles.test_trial_booking import client
from apps.geo.models import Language

pytestmark=pytest.mark.django_db


def published(t,limit=3,item=None,number=1):
    en,_=Language.objects.get_or_create(code="en",defaults={"name_en":"English"})
    item=item or AcademicItem.objects.create(author=t,kind="resource",language=en)
    r=resource(t)
    r.definition["content"]["questions"][0]["hint"]="Think about the subject."
    r.save()
    edition=AcademicRelease.objects.create(item=item,content={"attempt_limit":limit},number=number,
        practice=r,reviewer=r.reviewer,publisher=t)
    item.live=edition;item.save()
    return r,item


def start(user,r):
    return client(user).post(f"{BASE}practice/{r.pk}/start/")


def put(user,id,answers,version=1,submit=True):
    return client(user).put(f"{BASE}attempts/{id}/",dict(version=version,submit=submit,answers=answers),format="json")


@pytest.mark.parametrize("limit",(2,3))
def test_disclosure_and_versioned_allowance(people,limit):
    a,b,t=people
    r,item=published(t,limit)
    old=[]
    for n in range(1,limit+1):
        first=start(a,r).data
        assert first["policy"]["remaining"]==limit-n+1
        assert start(a,r).data["id"]==first["id"]
        assert put(a,first["id"],["I am ready.","Thanks"],submit=False).status_code==200
        assert start(a,r).data["version"]==2
        out=put(a,first["id"],["I am ready.","Thanks"],version=2)
        assert out.status_code==200 and out.data["result"]["correct"]==0
        assert put(a,first["id"],["I am ready.","Thanks"],version=2).status_code==409
        assert client(b).get(f"{BASE}attempts/{first['id']}/").status_code==404
        q=out.data["content"]["questions"][0]
        if n<limit:
            assert "expected" not in q and "explanation" not in q and q["hint"]=="Think about the subject."
        else:
            assert q["expected"]==["am"] and q["explanation"]
        old.append(first["id"])
        if n==1:
            r,_=published(t,limit,item,2)
    assert start(a,r).status_code==409
    assert client(a).get(f"{BASE}attempts/{old[0]}/").data["content"]["questions"][0]["expected"]==["am"]
    assert start(b,r).data["policy"]["used"]==0


def test_released_and_historical_results_not_new_evidence(people):
    a,b,t=people
    r,_=published(t)
    original=start(a,r).data
    done=put(a,original["id"],["am","A request."]).data
    assert done["policy"]["released"] and done["result"]["number"]==1
    revision=start(a,r).data
    out=put(a,revision["id"],["am","Please."]).data
    assert out["result"]["mode"]=="revision" and out["result"]["possible"]==0
    historic={"possible":1,"correct":0,"results":[False,None]}
    for _ in range(4):
        PracticeAttempt.objects.create(learner=b,resource=r,submitted_at=timezone.now(),result=historic)
    assert start(b,r).status_code==409
    assert all(x==historic for x in PracticeAttempt.objects.filter(learner=b).values_list("result",flat=True))


def test_week_details_match_first_completions_and_zone(people):
    from apps.profiles.models import LearnerLanguageProfile
    a,b,t=people
    r,item=published(t)
    LearnerLanguageProfile.objects.create(user=a,language=item.language,target_level="B1",timezone="Asia/Kolkata")
    for d in (datetime(2026,1,4,19,tzinfo=UTC),datetime(2026,1,5,19,tzinfo=UTC)):
        PracticeAttempt.objects.create(learner=a,resource=r,result={"correct":0,"possible":1},submitted_at=d)
    path=BASE+"development/week/"
    get=lambda user,kind,week="2026-01-05":client(user).get(path+kind+"/",{"week":week})
    assert get(a,"days").data["count"]==2
    assert get(a,"activities").data["count"]==1
    assert str(get(a,"activities").data["results"][0]["day"])=="2026-01-05"
    assert get(a,"reviews").data["count"]==0 and get(b,"activities").data["count"]==0
    assert get(t,"days").status_code==403 and get(None,"days").status_code==401
    assert get(a,"days","2026-01-06").status_code==400
    first=get(a,"activities").data["results"][0]["id"]
    detail=lambda user,**extra:client(user).get(path+"activities/",{"week":"2026-01-05",**extra})
    assert detail(a,history=first).data["count"]==2
    assert detail(b,history=first).status_code==404
    assert detail(a,day="2026-01-06").data["count"]==1
    assert detail(a,day="2026-01-12").status_code==400


@pytest.mark.django_db(transaction=True)
def test_two_devices_cannot_consume_last_attempt_twice(people):
    a,_,t=people
    r,_=published(t,2)
    assert put(a,start(a,r).data["id"],["wrong","Please"]).status_code==200
    pk=start(a,r).data["id"]
    barrier=Barrier(2)
    def submit():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return put(a,pk,["wrong","Please"]).status_code
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=[pool.submit(submit) for _ in range(2)]
        assert sorted(v.result(timeout=20) for v in results)==[200,409]
    assert PracticeAttempt.objects.filter(learner=a,submitted_at__isnull=False).count()==2
    assert start(a,r).status_code==409
