"""Local editorial handoff only. Run in the guarded Django shell, never a web endpoint."""
import json
import os
from pathlib import Path
import subprocess

from django.conf import settings
from django.contrib.auth import authenticate
from django.db import connection, transaction

from apps.profiles.academics import staff_rows, rights
from qa_clock.pilot_pack import MODULES, SUPPLEMENTS, AUDIO_DRAFTS, PRONUNCIATION_DRAFTS


def require_private_folder(dest):
    # Refuse an inherited/shared DACL; a new child file must inherit only the owner grant.
    acl_check = r"""
    $ErrorActionPreference = 'Stop'
    $a = [System.IO.Directory]::GetAccessControl($env:TCAREER_ACADEMIC_DEST)
    $t = [System.Security.Principal.SecurityIdentifier]
    $me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
    $rules = @($a.GetAccessRules($true, $true, $t))
    if (!$a.AreAccessRulesProtected -or !$a.GetOwner($t).Equals($me) -or $rules.Count -ne 1) { exit 1 }
    $r = $rules[0]
    if (!$r.IdentityReference.Equals($me) -or $r.AccessControlType -ne 'Allow' -or
        !($r.InheritanceFlags -band [System.Security.AccessControl.InheritanceFlags]::ObjectInherit) -or
        $r.PropagationFlags -ne 'None') { exit 1 }
    """
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", acl_check],
                            env={**os.environ, "TCAREER_ACADEMIC_DEST": str(dest)}, capture_output=True)
    if result.returncode:
        raise RuntimeError("Private owner-only Windows folder required for the academic review files.")


def export():
    db=connection.settings_dict
    if (settings.SETTINGS_MODULE, db["NAME"], db["HOST"])!=("classroom_settings","tcareer_classroom_dev","127.0.0.1"):
        raise RuntimeError("Local academic acceptance database required.")
    dest=(Path(os.environ["TCAREER_EVIDENCE_DIR"])/"private-academic").resolve(strict=True)
    if dest.parents[1]!=Path("D:/T-Career-Development/evidence") or any(dest.iterdir()):
        raise RuntimeError("Use a new private evidence directory.")
    require_private_folder(dest)
    private=Path(os.environ["LOCALAPPDATA"])/"TCareer-Classroom-Private"/"academic-author-qa.json"
    cred=json.loads(private.read_text())
    if cred["email"]!="academic-author-qa@classroom.example.test":raise RuntimeError("Wrong QA identity.")
    user=authenticate(username=cred["email"],password=cred["password"])
    if not user:raise RuntimeError("Could not authenticate local academic author.")
    names={"Pilot demo: "+m.title for m in MODULES+SUPPLEMENTS}
    names.update("Pilot demo: "+m.title+" - a closer look" for m in MODULES if m.kind=="grammar")
    names.update("Pilot demo: "+s for s in ("A1 everyday English","A2 everyday English","B1 everyday English","First conversations"))
    held={"Pilot draft: "+row[1] for row in AUDIO_DRAFTS+PRONUNCIATION_DRAFTS}
    pack=["# Private academic review copy","Local QA editions only. Not for learner distribution, publication or certification."]
    recordings=["# Recording brief: four held drafts","Proposed levels. No recording, consent or rights approval is implied.",
        "Record only after script and speaker approval. Obtain written permission covering voice, edits, transcript, accessibility, territories, retention and withdrawal. Do not use learner audio or imitate identifiable people.",
        "Suggested master: clean mono PCM WAV, 48 kHz, 16 or 24 bit, no background music; retain a lossless master and a reviewed WAV/MP3 delivery copy. These are production recommendations, not a new validator. Use the existing approved audio registry and protected player. No guessed IPA.",
        "Record at a natural, intelligible pace with short pauses between prompts. Review for clipping, noise, clarity, model variety and alignment. The academic reviewer checks every prompt against the final audio before publication.",
        "Do not publish the listening script or key as pre-attempt help. The owned submitted attempt releases the transcript only when its assessment disclosure policy permits it. Pronunciation scripts are teaching models, not assessments of accent."]
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        items=list(staff_rows(user).filter(author=user,local_qa=True,draft__title__in=names|held).select_related("live","live__practice"))
        if len(items)!=29 or {i.draft["title"] for i in items}!=names|held:raise RuntimeError("The pilot inventory needs editorial review.")
        for i in sorted(items,key=lambda item:(item.draft["level"],item.kind,item.draft["title"])):
            d=i.live.content if i.live_id else i.draft
            if not rights(user,d["pathway"])["author"] or ((d["title"] in held)!=(i.state=="draft" and not i.live_id)):
                raise RuntimeError("Stop: pilot scope or review state changed.")
            h="## "+d["title"]
            meta=f"Proposed {d['level']} | {d['pathway']} | {', '.join(d['skills'])} | "+(f"QA edition {i.live.number}" if i.live_id else "held draft")
            pack.extend([h,meta,"Objective: "+d["objective"],"Source: "+d["source"],"Rights: "+d["licence"]])
            definition=i.live.practice.definition if i.live_id and i.live.practice_id else d.get("definition",{})
            content=definition.get("content",{})
            for key in ("description","audience","entry_level","completion","rules","examples","mistakes","corrected","preparation","guidance"):
                if d.get(key):pack.append(key.replace("_"," ").title()+": "+d[key])
            for module in d.get("modules",[]):pack.append("- "+module["title"]+": "+module["objective"])
            if definition:pack.append("Instructions: "+definition["instructions"])
            for key in ("passage","vocabulary","topic","expressions","criteria"):
                if content.get(key):pack.append(key.title()+": "+content[key])
            for card in content.get("cards",[]):pack.append("- "+" | ".join(card[k] for k in ("word","part_of_speech","definition","example","usage") if card.get(k)))
            questions=content.get("questions",[]) or ([d["question"]] if d.get("question") else [])
            for n,q in enumerate(questions,1):
                pack.extend([f"{n}. {q['prompt']}","Choices: "+", ".join(q.get("choices",[])) if q.get("choices") else "Response: "+q["kind"],
                    "Accepted: "+", ".join(q["expected"]) if q.get("expected") else "Qualitative response; no automatic grade.",
                    q.get("explanation","") or "Reviewer: check against the stated task criteria."])
                if q.get("hint"):pack.append("Progressive hint: "+q["hint"])
            if d["title"] in held:
                recordings.extend([h,meta,"Objective: "+d["objective"]])
                if d.get("transcript"):
                    recordings.extend(["Read verbatim: "+d["transcript"],"Checks: "+"; ".join(q["prompt"] for q in questions)])
                elif "Hearing two different words" in h:
                    recordings.extend(["Proposed takes: 'ship'; 'sheep'; 'a ship'; 'a sheep'; 'I can see a ship'; 'I can see a sheep'. Randomize comparison order only after the reviewer has approved the matching key.",
                        "Listener checks: Which picture matches each phrase? Can a listener identify the speaker's intended word in a new phrase? No automatic pronunciation score."])
                else:
                    recordings.extend(["Proposed takes: 'appointment'; 'an appointment'; 'Tuesday, not Thursday'; 'At TWO, not at TEN'; 'At two?' Capital letters are direction for contrast, not spelling to pronounce.",
                        "Listener checks: Which detail is corrected? Which utterance checks understanding? Specialist must approve stress and intonation in the chosen variety."])
                if d.get("guidance"):recordings.append(d["guidance"])
                recordings.append("Rights: "+d["licence"])
    for filename,parts in (("review-workbook.md",pack),("recording-brief.md",recordings)):
        with (dest/filename).open("x",encoding="utf8") as out:out.write("\n\n".join(parts)+"\n")
    print(f"Prepared 29 scoped items and four recording briefs at {dest}. No content published.")
