import json
import pytest
from benchmarks.lib import judges


class _FakeResp:
    def __init__(self, content):
        self.content = content


class _FakeLLM:
    def __init__(self, content):
        self._content = content
        self.last_prompt = None

    def invoke(self, prompt):
        self.last_prompt = prompt
        return _FakeResp(self._content)


def test_parse_judge_json_extracts_array():
    text = 'Sure! Here:\n[{"value": "Acme", "type": "ORG"}]\nDone.'
    out = judges.parse_judge_json(text)
    assert out == [{"value": "Acme", "type": "ORG"}]


def test_parse_judge_json_returns_empty_on_garbage():
    assert judges.parse_judge_json("no json here") == []


def test_parse_judge_json_skips_items_missing_value():
    text = '[{"type": "ORG"}, {"value": "Bob", "type": "PERSON"}]'
    assert judges.parse_judge_json(text) == [{"value": "Bob", "type": "PERSON"}]


def test_load_opus_judge_reads_file(tmp_path):
    p = tmp_path / "opus.json"
    p.write_text(json.dumps([{"value": "Jane Doe", "type": "PERSON"}]), encoding="utf-8")
    out = judges.load_opus_judge(str(p))
    assert out == [{"value": "Jane Doe", "type": "PERSON"}]


def test_load_opus_judge_raises_on_malformed(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{ not valid", encoding="utf-8")
    with pytest.raises(ValueError):
        judges.load_opus_judge(str(p))


def test_run_openai_judge_caps_text_and_parses():
    llm = _FakeLLM('[{"value": "Acme", "type": "ORG"}]')
    out = judges.run_openai_judge("X" * 50000, llm, max_chars=100)
    assert out == [{"value": "Acme", "type": "ORG"}]
    # prompt should contain only the capped slice of the document
    assert llm.last_prompt.count("X") == 100


def test_run_openai_judge_safe_success():
    llm = _FakeLLM('[{"value": "Acme", "type": "ORG"}]')
    fields, available = judges.run_openai_judge_safe("some text", llm)
    assert available is True
    assert fields == [{"value": "Acme", "type": "ORG"}]


class _FailLLM:
    def invoke(self, prompt):
        raise RuntimeError("boom")


def test_run_openai_judge_safe_handles_exception(capsys):
    llm = _FailLLM()
    fields, available = judges.run_openai_judge_safe("some text", llm)
    assert available is False
    assert fields == []
    captured = capsys.readouterr()
    assert "WARNING" in captured.err
