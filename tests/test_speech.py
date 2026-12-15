from helpers import load

speech = load("speech_under_test", "Curse/utils/speech.py")


def test_parse_plain_text():
    assert speech.parse_tts_request("Hello there") == ("en", "Hello there")


def test_parse_language_name():
    assert speech.parse_tts_request("hindi Namaste doston") == ("hi", "Namaste doston")
    assert speech.parse_tts_request("japanese Konnichiwa") == ("ja", "Konnichiwa")


def test_parse_language_code():
    assert speech.parse_tts_request("es Hola amigo") == ("es", "Hola amigo")


def test_reply_text_is_used_when_no_argument():
    assert speech.parse_tts_request("", "Speak this") == ("en", "Speak this")


def test_language_alone_falls_back_to_english_text():
    assert speech.parse_tts_request("hindi") == ("en", "hindi")


def test_text_for_speech_caps_without_cutting_words():
    result = speech.text_for_speech("word " * 200, limit=25)
    assert len(result) <= 26
    assert result.endswith("…")
    assert "  " not in result


def test_cleanup_ignores_missing_file():
    speech.cleanup("/tmp/definitely-not-a-zara-file.mp3")
    speech.cleanup(None)
