from rag_pipeline.service import small_talk_reply


def test_greetings_get_direct_reply():
    assert small_talk_reply("hi") is not None
    assert small_talk_reply("Hello!") is not None
    assert small_talk_reply("good morning") is not None


def test_thanks_farewell_help_get_direct_reply():
    assert small_talk_reply("thanks") is not None
    assert small_talk_reply("thank you very much!") is not None
    assert small_talk_reply("bye") is not None
    assert small_talk_reply("what can you do?") is not None


def test_real_questions_are_not_small_talk():
    assert small_talk_reply("What is this document about?") is None
    assert small_talk_reply("hi, what are the key points?") is None
    assert small_talk_reply("history of the company") is None
