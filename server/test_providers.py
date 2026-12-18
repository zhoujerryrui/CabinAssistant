"""Configuration and transport tests. All service responses are local test doubles."""

import json
import os
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from model_client import LLMClient, catalog, resolve_online, configure
from server import app


def response(choice, status=200):
    return httpx.Response(
        status, json={"choices": [choice]}, request=httpx.Request("POST", "https://example.org")
    )


def tool_response():
    return response(
        {
            "finish_reason": "tool_calls",
            "message": {
                "tool_calls": [
                    {
                        "function": {
                            "name": "propose",
                            "arguments": json.dumps({"tool": "set_fan", "area": 0, "value": 3}),
                        }
                    }
                ]
            },
        }
    )


def answer_response():
    return response(
        {
            "finish_reason": "stop",
            "message": {"content": json.dumps({"answer": "共五档", "refs": [1]})},
        }
    )


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        config = patch.dict(
            os.environ,
            {"CABIN_ONLINE": "1", "DEEPSEEK_API_KEY": "fake-A", "OPENAI_API_KEY": "fake-B"},
            clear=True,
        )
        config.start()
        self.addCleanup(config.stop)
        post = patch("model_client.httpx.post", return_value=tool_response())
        self.post = post.start()
        self.addCleanup(post.stop)

    def request(self, provider=None, path="/plan", **opts):
        return self.client.post(
            path,
            json={
                "message": "风速有几档" if path == "/manual" else "风速3档",
                "online": True,
                "provider": provider,
                **opts,
            },
        )

    def test_old_client_default(self):
        result = self.client.post("/plan", json={"message": "风速3档", "online": True}).json()
        self.assertEqual(result["mode"], "deepseek")
        self.assertEqual(result["provider"], "deepseek")
        self.assertEqual(result["actions"][0]["value"], 3)

    def test_multiple_providers_one_process(self):
        for name, model, key, url in [
            ("openai", "gpt-4.1-mini", "fake-B", "https://api.openai.com/v1"),
            ("deepseek", "deepseek-flash", "fake-A", "https://api.deepseek.com"),
            ("zhipu", "example", "fake-C", "https://open.bigmodel.cn/api/paas/v4"),
            ("modelscope", "example", "fake-D", "https://api-inference.modelscope.cn/v1"),
        ]:
            with self.subTest(name=name):
                if name in ("zhipu", "modelscope"):
                    os.environ[name.upper() + "_MODEL"] = model
                    os.environ[name.upper() + "_API_KEY"] = key
                for path in ("/plan", "/manual", "/demo/preview"):
                    self.post.return_value = (
                        answer_response() if path == "/manual" else tool_response()
                    )
                    result = self.request(name, path)
                    self.assertEqual(result.status_code, 200, result.text)
                    self.assertEqual(result.json()["provider"], name)
                    kwargs = self.post.call_args.kwargs
                    self.assertEqual(self.post.call_args.args[0], url + "/chat/completions")
                    self.assertEqual(kwargs["headers"]["Authorization"], "Bearer " + key)
                    self.assertFalse(kwargs["follow_redirects"])
                    self.assertEqual(kwargs["json"]["model"], model)
                    self.assertIn(
                        "tools" if path != "/manual" else "response_format", kwargs["json"]
                    )
                    self.assertNotIn(key, result.text)

    def test_api_does_not_accept_credentials_or_base_url(self):
        for fields in ({"api_key": "abc"}, {"base_url": "https://example.org"}, {"model": "other"}):
            self.assertEqual(self.request("openai", **fields).status_code, 422)
        self.post.assert_not_called()

    def test_offline_gate(self):
        os.environ["CABIN_ONLINE"] = "0"
        self.assertEqual(catalog(), [])
        self.assertEqual(self.request("openai").status_code, 503)
        self.assertEqual(self.request("deepseek", online=False).status_code, 422)
        self.post.assert_not_called()

    def test_preferred_model_and_redaction(self):
        os.environ.update(
            LLM_PROVIDER="openai", LLM_MODEL_ID="test-override", LLM_API_KEY="private-value"
        )
        health = self.client.get("/health")
        self.assertEqual(health.json()["providers"][0]["id"], "openai")
        for secret in ("private-value", "fake-A", "https://", "fake-B"):
            self.assertNotIn(secret, health.text + repr(resolve_online()))
        self.assertEqual(resolve_online().model, "test-override")
        self.assertEqual(resolve_online("deepseek").api_key, "fake-A")
        self.assertNotEqual(resolve_online("deepseek").model, "test-override")
        self.post.assert_not_called()

    def test_unknown_or_missing(self):
        self.assertEqual(self.request("random").status_code, 422)
        del os.environ["OPENAI_API_KEY"]
        self.assertEqual(self.request("openai").status_code, 503)
        self.post.assert_not_called()

    def test_allowlist(self):
        os.environ["CABIN_PROVIDERS"] = "openai"
        self.assertEqual([p["id"] for p in catalog()], ["openai"])
        self.assertEqual(resolve_online().provider, "openai")
        self.assertEqual(self.request("deepseek").status_code, 422)
        self.post.assert_not_called()

    def test_auto_url_and_key_isolation(self):
        os.environ.update(LLM_BASE_URL="https://example.org/api/v1/", LLM_MODEL_ID="my-model")
        with self.assertRaises(RuntimeError):
            resolve_online()
        os.environ["LLM_API_KEY"] = "private-custom"
        self.assertEqual(resolve_online().provider, "custom")
        self.assertEqual(self.request("custom").status_code, 200)
        self.assertEqual(self.post.call_args.args[0], "https://example.org/api/v1/chat/completions")
        self.assertEqual(
            self.post.call_args.kwargs["headers"]["Authorization"], "Bearer private-custom"
        )
        self.assertEqual(resolve_online("openai").api_key, "fake-B")

    def test_detect_official_base(self):
        os.environ.update(LLM_BASE_URL="https://api.openai.com/v1/", LLM_MODEL_ID="abc")
        self.assertEqual(resolve_online().provider, "openai")
        self.assertEqual(resolve_online().api_key, "fake-B")

    def test_local_providers(self):
        for name, port in (("ollama", 11434), ("vllm", 8000)):
            os.environ.update(LLM_BASE_URL=f"http://localhost:{port}/v1", LLM_MODEL_ID="local-test")
            self.assertEqual(resolve_online().provider, name)
            self.assertEqual(self.request(name).status_code, 200)
            self.assertNotIn("Authorization", self.post.call_args.kwargs["headers"])
            self.assertFalse(self.post.call_args.kwargs["trust_env"])

    def test_no_generic_secret_with_unknown_target(self):
        os.environ["LLM_API_KEY"] = "ambiguous"
        with self.assertRaises(ValueError):
            resolve_online()
        self.post.assert_not_called()

    def test_block_misconfigured_base(self):
        for url in (
            "http://external.test/v1",
            "https://user:pw@example.org",
            "https://example.org/v1?key=secret",
            "https://api.openai.com.evil.invalid/v1",
            "https://example.org/v1/chat/completions",
        ):
            os.environ.update(LLM_PROVIDER="openai", LLM_BASE_URL=url)
            with self.assertRaises(ValueError):
                resolve_online()
        self.post.assert_not_called()

    def test_errors_do_not_leak_or_retry(self):
        self.post.return_value = response({"message": "fake-A"}, 429)
        result = self.request("deepseek")
        self.assertEqual(result.status_code, 503)
        self.assertIn("429", result.text)
        self.assertNotIn("fake-A", result.text)
        self.post.assert_called_once()

    def test_invalid_answer(self):
        self.post.return_value = response(
            {"finish_reason": "stop", "message": {"content": "not JSON"}}
        )
        self.assertEqual(self.request("openai", "/manual").status_code, 422)

    def test_interactive_launcher(self):
        del os.environ["OPENAI_API_KEY"]
        with patch("sys.argv", ["model_client.py", "openai,deepseek"]), patch(
            "getpass.getpass", return_value="hidden-only"
        ), patch("os.execv") as start, patch("builtins.print") as output:
            configure()
            self.assertEqual([p["id"] for p in catalog()], ["openai", "deepseek"])
            self.assertEqual(resolve_online().api_key, "hidden-only")
            self.assertNotIn("hidden-only", str(start.call_args) + str(output.call_args))
            start.assert_called_once()

    def test_cli_never_rebinds_generic_key(self):
        os.environ.update(LLM_PROVIDER="openai", LLM_API_KEY="do-not-forward")
        with patch("sys.argv", ["model_client.py", "deepseek"]), self.assertRaises(SystemExit):
            configure()
        self.post.assert_not_called()

    def test_auto_detect_single_key(self):
        del os.environ["DEEPSEEK_API_KEY"]
        self.assertEqual(LLMClient.from_env().provider, "openai")


if __name__ == "__main__":
    unittest.main()
