import builtins
import benchmarks.lib.bootstrap as bootstrap


def test_build_llm_clients_falls_back_when_settings_invalid(monkeypatch):
    # Settings() raises (missing Azure Search/Storage) -> use direct fallback.
    def boom():
        raise ValueError("Missing required environment variables")
    monkeypatch.setattr(bootstrap, "Settings", boom)

    created = []

    class FakeAzureChatOpenAI:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setattr(bootstrap, "AzureChatOpenAI", FakeAzureChatOpenAI)
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://x.openai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "key")
    monkeypatch.setenv("AZURE_OPENAI_CHAT_DEPLOYMENT_SMART", "gpt-4")
    monkeypatch.setenv("AZURE_OPENAI_CHAT_DEPLOYMENT_FAST", "gpt-35-turbo")

    smart, fast = bootstrap.build_llm_clients()
    assert isinstance(smart, FakeAzureChatOpenAI)
    assert isinstance(fast, FakeAzureChatOpenAI)
    assert created[0]["azure_deployment"] == "gpt-4"
    assert created[1]["azure_deployment"] == "gpt-35-turbo"


def test_build_llm_clients_uses_settings_when_valid(monkeypatch):
    class FakeProvider:
        def __init__(self, settings):
            pass
        def get_llm(self, kind):
            return f"llm-{kind}"

    monkeypatch.setattr(bootstrap, "Settings", lambda: object())
    monkeypatch.setattr(bootstrap, "LLMProvider", FakeProvider)

    smart, fast = bootstrap.build_llm_clients()
    assert smart == "llm-smart"
    assert fast == "llm-fast"
