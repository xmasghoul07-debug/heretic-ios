import json
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from app import ChatCompletionRequest, chat_completions


class ChatProxyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.environment = patch.dict(
            "os.environ",
            {
                "ARTEX_API_KEY": "worker-secret",
                "LLM_BASE_URL": "https://provider.example/v1",
                "LLM_API_KEY": "provider-secret",
                "LLM_MODEL": "provider-model",
            },
            clear=True,
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

    async def test_proxy_uses_server_config_and_does_not_forward_client_tools(self):
        captured = {}

        def provider(request):
            captured["url"] = str(request.url)
            captured["authorization"] = request.headers["authorization"]
            captured["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"role": "assistant", "content": "Generated code"}}
                    ]
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(provider))
        with patch("app._new_upstream_client", return_value=client):
            request = ChatCompletionRequest.model_validate(
                {
                    "model": "untrusted-client-model",
                    "messages": [{"role": "user", "content": "Write code"}],
                    "tools": [{"type": "function", "function": {"name": "eval_js"}}],
                    "stream": False,
                }
            )
            response = await chat_completions(
                request,
                authorization="Bearer worker-secret",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(captured["url"], "https://provider.example/v1/chat/completions")
        self.assertEqual(captured["authorization"], "Bearer provider-secret")
        self.assertEqual(captured["body"]["model"], "provider-model")
        self.assertNotIn("tools", captured["body"])
        self.assertEqual(json.loads(response.body)["choices"][0]["message"]["content"], "Generated code")

    async def test_proxy_forwards_streamed_provider_response(self):
        def provider(_request):
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                stream=httpx.ByteStream(b"data: {\"choices\":[]}\n\n"),
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(provider))
        with patch("app._new_upstream_client", return_value=client):
            request = ChatCompletionRequest.model_validate(
                {
                    "messages": [{"role": "user", "content": "Stream a response"}],
                    "stream": True,
                }
            )
            response = await chat_completions(
                request,
                authorization="Bearer worker-secret",
            )
            chunks = [chunk async for chunk in response.body_iterator]

        self.assertIn(b"text/event-stream", response.headers["content-type"].encode())
        self.assertEqual(b"".join(chunks), b"data: {\"choices\":[]}\n\n")

    async def test_chat_requires_worker_bearer_key(self):
        request = ChatCompletionRequest.model_validate(
            {"messages": [{"role": "user", "content": "Hello"}]}
        )
        with self.assertRaises(HTTPException) as raised:
            await chat_completions(request, authorization="Bearer wrong-key")
        self.assertEqual(raised.exception.status_code, 401)

    async def test_chat_requires_provider_configuration(self):
        with patch.dict("os.environ", {"ARTEX_API_KEY": "worker-secret"}, clear=True):
            request = ChatCompletionRequest.model_validate(
                {"messages": [{"role": "user", "content": "Hello"}]}
            )
            with self.assertRaises(HTTPException) as raised:
                await chat_completions(request, authorization="Bearer worker-secret")
        self.assertEqual(raised.exception.status_code, 503)

    async def test_chat_rejects_non_https_provider_urls(self):
        with patch.dict("os.environ", {"LLM_BASE_URL": "http://provider.example/v1"}):
            request = ChatCompletionRequest.model_validate(
                {"messages": [{"role": "user", "content": "Hello"}]}
            )
            with self.assertRaises(HTTPException) as raised:
                await chat_completions(request, authorization="Bearer worker-secret")
        self.assertEqual(raised.exception.status_code, 503)

    async def test_chat_rejects_tool_messages(self):
        with self.assertRaises(ValueError):
            ChatCompletionRequest.model_validate(
                {"messages": [{"role": "tool", "content": "run something"}]}
            )


if __name__ == "__main__":
    unittest.main()
