import pytest
from rest_framework.exceptions import ValidationError
from common.english import validated
from .activity_content import Definition, evaluate, public_content, start_fields


@pytest.mark.parametrize("rows", [
    [{}, {}, {"expected": {0: ["invalid"]}}],
    {2: {"expected": {0: ["invalid"]}}},
    {"2": {"expected": {0: ["invalid"]}}},
])
def test_draft_validation_preserves_sparse_question_position(rows):
    from apps.profiles.classroom_activities import draft_errors
    assert list(draft_errors({"questions": rows})) == ["expected-2"]
    assert list(draft_errors({"cards": {3: {"definition": ["invalid"]}}})) == ["card-3-definition"]


def exercise(kind, questions):
    return validated(Definition, {"kind":kind,"title":"Practice","content":{"questions":questions}})["content"]


def test_private_keys_and_manual_review():
    content=exercise("quiz",[
        {"kind":"choice","prompt":"Choose","choices":["Alice","Bob"],"expected":["Bob"],"explanation":"Private key"},
        {"kind":"boolean","prompt":"True?","expected":["False"]},
        {"kind":"short","prompt":"Explain","expected":["Example"]}])
    safe=public_content(content,False)
    assert all(set(q)=={"kind","prompt","choices"} for q in safe["questions"])
    assert public_content(content,True)==content
    assert evaluate(content,["Bob","True","My own words"])=={
        "submitted":3,"possible":2,"correct":1,"incorrect":1,"results":[True,False,None]}
    with pytest.raises(ValidationError):evaluate(content,["Forged","False","My own words"])


@pytest.mark.parametrize("spaces,case,result",[(True,True,True),(True,False,False),(False,True,False)])
def test_grammar_matching(spaces,case,result):
    content=exercise("grammar",[{"kind":"blank","prompt":"Fill","expected":["can swim","can dance"],
        "normalize_spaces":spaces,"ignore_case":case},{"kind":"construction","prompt":"Write a sentence"}])
    assert evaluate(content,["Can  dance","Another valid sentence."])["results"]==[result,None]


def test_bounded_authoring(settings):
    for question in [{"kind":"blank","expected":["x"]},{"kind":"choice","choices":["a","b"],"expected":["c"]},
                     {"kind":"short","learner_score":100}]:
        with pytest.raises(ValidationError):exercise("quiz",[{"prompt":"Q",**question}])
    settings.CLASSROOM_ACTIVITY_BYTES=80
    with pytest.raises(ValidationError):exercise("quiz",[{"prompt":"Q"*100,"kind":"short"}])


@pytest.mark.parametrize("kind", ["quiz", "reading", "grammar"])
def test_choice_formats_and_confidentiality(kind):
    content = {"questions": [
        {"kind":"choice","prompt":"She ___ her homework.","choices":["do","does"],"expected":["does"]},
        {"kind":"multi","prompt":"Choose verbs","choices":["go","run","red"],"expected":["go","run"],
         "explanation":"A verb expresses an action."},
        {"kind":"short","prompt":"Write a sentence","expected":["I run."]},
    ]}
    if kind == "reading":
        content.update(passage="We go for a run.", passage_title="After school")
    definition = validated(Definition, {"kind":kind, "title":"Practice", "content":content})
    stored = definition["content"]
    assert not start_fields(definition)
    assert all(set(q) == {"kind","prompt","choices"} for q in public_content(stored,False)["questions"])
    assert evaluate(stored,["does",["run","go"],"Another valid answer."]) == {
        "submitted":3,"possible":2,"correct":2,"incorrect":0,"results":[True,True,None]}
    assert evaluate(stored,["do",["run"],"I go."])["results"] == [False,False,None]
    for invalid in [[],["run","run"],["unknown"],"run"]:
        with pytest.raises(ValidationError):
            evaluate(stored,["does",invalid,"I go."])
    with pytest.raises(ValidationError):
        evaluate(stored,["does",["go"],["I go."]])
    for key in [[],["missing"],["go","go"]]:
        stored["questions"][1]["expected"] = key
        assert "answer-1" in start_fields(definition)
        with pytest.raises(ValidationError):
            validated(Definition,definition)


@pytest.mark.parametrize("kind,content,required",[
    ("flashcards",{"cards":[{"word":"","example":"","definition":""}]},{"card-0-word","card-0-example","card-0-definition"}),
    ("quiz",{"questions":[{"kind":"choice","prompt":"","choices":["",""],"expected":[]}]},
        {"prompt-0","choice-0-0","choice-0-1","answer-0"}),
    ("grammar",{"questions":[{"kind":"blank","prompt":"","expected":["  ",""]}]},{"prompt-0","expected-0"}),
    ("reading",{"passage":"","passage_title":"","questions":[{"kind":"short","prompt":""}]},
        {"passage","passageTitle","prompt-0"}),
    ("speaking",{"topic":"","duration_minutes":None},{"topic","duration"}),
])
def test_private_drafts_allow_incomplete_fields_but_start_reports_each(kind,content,required):
    d=Definition(data={"kind":kind,"title":"","content":content},context={"draft":True})
    assert d.is_valid(),d.errors
    assert set(start_fields(d.validated_data))==required|{"title"}
    with pytest.raises(ValidationError):
        validated(Definition,d.validated_data)
