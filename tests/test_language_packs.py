"""Language packs hold the words and voices: moving them out changed no behaviour."""

import re

import pytest

from ultron import languages, ultron_voice
from ultron.server import assistant_tools, ultron_brain


def test_english_loads_first_then_hindi_and_korean():
    assert list(languages.packs()) == ["en", "hi", "ko"]
    assert all(p["checked_by"] for p in languages.packs().values())


def test_the_confirmation_pattern_is_exactly_what_it_was_before_the_packs():
    old = (
        r"^\s*(yes|yeah|yep|yup|ok(ay)?|sure|send( it| now)?|go ahead|"
        r"confirm(ed)?|do it|"
        r"haan?|ha|ji|bhej( do|o)?|haan bhej( do)?|"
        r"네|예|응|그래|좋아|진행해|보내|해줘|허락해|허락할게|허용해|써도 ?돼)\b[\s.!,]*"
        r"((please|sir|ultron)[\s.!,]*){0,2}$"
    )
    assert ultron_brain._YES.pattern == old
    assert (
        ultron_brain._NO.pattern
        == r"^\s*(no|nope|nah|cancel|stop|don'?t|mat|nahi|rehne do|아니요|아니|아뇨|안 ?돼|하지 ?마|취소|그만)\b"
    )
    assert (
        ultron_brain._YES_AND.pattern
        == r"^\s*(yes|yeah|yep|ok(ay)?|sure|go ahead|haan?|네|응|그래)\b[\s,.!]*(.*)$"
    )


@pytest.mark.parametrize(
    "said", ["yes", "Yes, please, Ultron", "haan bhej do", "ji", "go ahead sir", "네", "보내", "진행해", "해줘", "허락해"]
)
def test_yes_phrases_still_approve(said):
    assert ultron_brain._YES.match(said)


@pytest.mark.parametrize(
    "said", ["ok what will that do", "open notepad", "nahi", "아니", "네이버 열어", "메일 보내지 마"]
)
def test_other_phrases_do_not_approve(said):
    assert not ultron_brain._YES.match(said)


def test_remember_forget_remind_words_are_unchanged():
    for kind, said in [
        ("remember", "please remember my plate"),
        ("remember", "yaad rakh lo"),
        ("forget", "forget the code"),
        ("forget", "bhool jao"),
        ("remind", "remind me at five"),
        ("remind", "yaad dila dena"),
    ]:
        assert re.search(rf"\b({languages.phrases(kind)})\b", said, re.I), said
    assert not re.search(rf"\b({languages.phrases('forget')})\b", "open my mail")
    assert assistant_tools.languages is languages


def test_the_hindi_voice_and_detection_come_from_the_pack():
    assert ultron_voice.HINDI_VOICE == "hi-IN-MadhurNeural"
    assert ultron_voice.is_hindi("नमस्ते सर")
    assert ultron_voice.is_hindi("Haan, sir, Vishal sir ne kiya hai. Koi aur baat?")
    assert not ultron_voice.is_hindi("Open my email and read the latest message.")


@pytest.mark.parametrize(
    "tool, args, refusal",
    [
        ("forget", {"fact": "x"}, "Only forget things when the user asks."),
        ("set_reminder", {"text": "x"}, "Only set reminders the user asked for."),
    ],
)
def test_the_tools_check_the_words_from_the_packs(tool, args, refusal):
    assert assistant_tools.run(tool, args, said="open my mail") == refusal
