from app.agent.pipeline import normalize_text, normalize_list, expand_abbreviations


def test_normalize_text_whitespace():
    assert normalize_text("  hello   world  ") == "hello world"


def test_normalize_text_empty():
    assert normalize_text("") == ""
    assert normalize_text(None) == ""


def test_normalize_text_control_chars():
    assert normalize_text("hello\x00world") == "helloworld"


def test_normalize_list_json_string():
    result = normalize_list('["yoga", "meditation"]')
    assert result == ["yoga", "meditation"]


def test_normalize_list_comma_separated():
    result = normalize_list("yoga, meditation, breathwork")
    assert result == ["yoga", "meditation", "breathwork"]


def test_normalize_list_already_list():
    result = normalize_list(["yoga", "meditation"])
    assert result == ["yoga", "meditation"]


def test_expand_abbreviations():
    result = expand_abbreviations(["LCSW", "cpt", "Yoga"])
    assert result == ["Licensed Clinical Social Worker", "Certified Personal Trainer", "Yoga"]


def test_expand_abbreviations_unknown():
    result = expand_abbreviations(["Unknown Cert"])
    assert result == ["Unknown Cert"]
