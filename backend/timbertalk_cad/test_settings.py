"""Schlüssel der KIs in .env."""

from timbertalk_cad.settings import get_settings, read_key


def test_env_file_with_ai_keys_does_not_break_start(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TIMBERTALK_DEEPSEEK_API_KEY")
    monkeypatch.delenv("TIMBERTALK_FREECADCMD", raising=False)
    (tmp_path / ".env").write_text(
        "TIMBERTALK_FREECADCMD=/x/freecadcmd\nTIMBERTALK_DEEPSEEK_API_KEY=a$b{c}\nTIMBERTALK_OPENAI_API_KEY=x\n")

    settings = get_settings()

    assert settings.freecadcmd == "/x/freecadcmd"
    assert "a$b" not in repr(settings)
    assert read_key("TIMBERTALK_DEEPSEEK_API_KEY") == "a$b{c}"
    assert read_key("TIMBERTALK_GIBT_ES_NICHT") == ""


def test_empty_environment_variable_wins(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("TIMBERTALK_OPENAI_API_KEY=aus-datei\n")
    assert read_key("TIMBERTALK_OPENAI_API_KEY") == ""  # conftest setzt sie leer
    monkeypatch.setenv("TIMBERTALK_OPENAI_API_KEY", " neu ")
    assert read_key("TIMBERTALK_OPENAI_API_KEY") == "neu"
