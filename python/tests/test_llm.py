from app import llm


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {"message": {"content": "{}"}, "total_duration": 2_500_000_000,
                "prompt_eval_count": 100, "eval_count": 50}


def test_request_matches_n8n(monkeypatch):
    sent = {}

    def fake_post(url, json, timeout):
        sent.update(url=url, body=json)
        return FakeResponse()

    monkeypatch.setattr(llm.httpx, "post", fake_post)   # zamiast prawdziwego HTTP

    result = llm.extract_invoice("tekst faktury")

    body = sent["body"]
    assert sent["url"].endswith("/api/chat")
    assert body["model"] == "qwen3:8b"
    assert body["think"] is False
    assert body["options"] == {"temperature": 0, "num_ctx": 8192}
    assert body["format"] == llm.SCHEMA
    assert body["messages"][1]["content"] == "tekst faktury"
    assert result.duration_ms == 2500