"""OpenAI Chat Completions transport. Credentials and endpoints stay on the server."""

import json
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx


@dataclass(frozen=True)
class Provider:
    label: str
    url: str
    model: str = ""
    local: bool = False


# Registry order is also the fallback order for legacy clients using online=true.
PROVIDERS = {
    "deepseek": Provider("DeepSeek", "https://api.deepseek.com", "deepseek-flash"),
    "openai": Provider("OpenAI", "https://api.openai.com/v1", "gpt-4.1-mini"),
    "zhipu": Provider("智谱", "https://open.bigmodel.cn/api/paas/v4"),
    "modelscope": Provider("ModelScope", "https://api-inference.modelscope.cn/v1"),
    "ollama": Provider("Ollama", "http://127.0.0.1:11434/v1", local=True),
    "vllm": Provider("vLLM", "http://127.0.0.1:8000/v1", local=True),
    "custom": Provider("自定义兼容服务", ""),
}
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def env(name):
    return os.getenv(name, "").strip()


def normalize_url(url):
    url = url.strip().rstrip("/")
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
        if (
            not host
            or parts.username is not None
            or parts.query
            or parts.fragment
            or "\\" in url
            or any(c.isspace() for c in url)
            or parts.path.endswith("/chat/completions")
            or (parts.scheme != "https" and not (parts.scheme == "http" and host in LOOPBACK))
        ):
            raise ValueError()
        # Reject ambiguous URLs interpreted differently by the HTTP client.
        checked = httpx.URL(url)
        if checked.host != host or port == 0:
            raise ValueError()
        return str(checked).rstrip("/")
    except (httpx.InvalidURL, ValueError):
        raise ValueError(
            "模型地址须为 HTTPS 或本机 HTTP 基址，不含凭据、查询串或 chat/completions"
        ) from None


def detect_url(url):
    base = normalize_url(url)
    if base == "https://api.deepseek.com/v1":
        return "deepseek"
    for name, spec in PROVIDERS.items():
        if base == spec.url:
            return name
    parts = urlsplit(base)
    if parts.hostname in LOOPBACK and parts.path == "/v1":
        return {11434: "ollama", 8000: "vllm"}.get(parts.port, "custom")
    return "custom"


def provider_list():
    raw = env("CABIN_PROVIDERS")
    if not raw:
        return list(PROVIDERS)
    names = list(dict.fromkeys(p.strip().lower() for p in raw.split(",")))
    if not all(n in PROVIDERS for n in names):
        raise ValueError("CABIN_PROVIDERS 含未知提供商")
    return names


def preferred():
    """Bind generic credentials to one provider, never reuse them when switching."""
    name = env("LLM_PROVIDER").lower() or "auto"
    url = env("LLM_BASE_URL")
    if name == "auto":
        if url:
            return detect_url(url)
        if env("LLM_API_KEY"):
            raise ValueError("使用通用密钥时请设置 LLM_PROVIDER 或 LLM_BASE_URL")
        return None
    if name not in PROVIDERS:
        raise ValueError("LLM_PROVIDER 未知")
    if url and name != "custom" and detect_url(url) != name:
        raise ValueError("LLM_BASE_URL 与提供商不匹配，自定义网关请使用 custom")
    return name


@dataclass(frozen=True)
class LLMClient:
    provider: str
    model: str
    base_url: str = field(repr=False)
    api_key: str = field(repr=False)

    @classmethod
    def from_env(cls, provider="auto"):
        allowed = provider_list()
        default = preferred()
        if default and default not in allowed:
            raise ValueError("默认提供商不在 CABIN_PROVIDERS 内")
        if provider in ("auto", None):
            if default:
                provider = default
            else:
                for name in allowed:
                    try:
                        return cls.from_env(name)
                    except RuntimeError:
                        continue
                raise RuntimeError("没有可用的模型配置，请检查服务端密钥和模型名")
        if provider not in allowed:
            raise ValueError("未知或未启用的模型提供商")
        spec = PROVIDERS[provider]
        prefix = provider.upper()
        generic = provider == default
        url = (env("LLM_BASE_URL") if generic else "") or spec.url
        if not url:
            raise RuntimeError("自定义服务需要配置 LLM_BASE_URL")
        url = normalize_url(url)
        model = (env("LLM_MODEL_ID") if generic else "") or env(prefix + "_MODEL") or spec.model
        key = (env("LLM_API_KEY") if generic else "") or env(prefix + "_API_KEY")
        if not model:
            raise RuntimeError("请配置 " + prefix + "_MODEL")
        if not key and urlsplit(url).hostname not in LOOPBACK:
            raise RuntimeError("请配置 " + prefix + "_API_KEY")
        if key and (not key.isascii() or not key.isprintable() or " " in key):
            raise RuntimeError("模型密钥格式无效")
        return cls(provider, model, url, key)

    def complete(self, system, data, tools=None):
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
            ],
        }
        if self.provider == "openai":
            payload["max_completion_tokens"] = 1800
        else:
            payload["max_tokens"] = 1800
            payload["temperature"] = 0.1
        if self.provider == "deepseek":
            payload["thinking"] = {"type": "disabled"}
        if tools:
            payload["tools"] = tools
        else:
            payload["response_format"] = {"type": "json_object"}
        headers = {"Authorization": "Bearer " + self.api_key} if self.api_key else {}
        try:
            res = httpx.post(
                self.base_url + "/chat/completions",
                json=payload,
                headers=headers,
                timeout=35,
                follow_redirects=False,
                trust_env=urlsplit(self.base_url).hostname not in LOOPBACK,
            )
            res.raise_for_status()
            choice = res.json()["choices"][0]
            msg = choice["message"]
            if tools and choice["finish_reason"] == "tool_calls":
                return [x["function"] for x in msg["tool_calls"]]
            if not tools and choice["finish_reason"] == "stop":
                obj = json.loads(msg["content"])
                if isinstance(obj, dict):
                    return obj
        except httpx.HTTPStatusError as error:
            raise RuntimeError(
                f"{self.provider} 返回 HTTP {error.response.status_code}，请检查模型、权限与额度"
            ) from None
        except httpx.HTTPError:
            raise RuntimeError(f"{self.provider} 连接失败或超时") from None
        except (ValueError, KeyError, TypeError, IndexError):
            raise ValueError("模型响应无效，请检查工具调用与 JSON 支持") from None
        raise ValueError("模型未返回完整结果，请检查模型能力或重新描述")


def catalog():
    """Public metadata only. No network probe and no raw environment in /health."""
    if env("CABIN_ONLINE") != "1":
        return []
    options = []
    try:
        default = preferred()
        names = provider_list()
        if default in names:
            names.remove(default)
            names.insert(0, default)
        for name in names:
            try:
                client = LLMClient.from_env(name)
            except RuntimeError:
                continue
            options.append({"id": name, "label": PROVIDERS[name].label, "model": client.model})
    except ValueError:
        return []
    return options


def enabled():
    return bool(catalog())


def resolve_online(provider=None):
    if env("CABIN_ONLINE") != "1":
        raise RuntimeError("服务端未启用模型，请选择离线模式")
    return LLMClient.from_env(provider)


def complete(system, data, tools=None, *, provider=None):
    return resolve_online(provider).complete(system, data, tools)


def configure():
    """Interactive setup for start.command. Never write keys to disk or accept them via argv."""
    import getpass
    import sys

    if len(sys.argv) > 2:
        raise SystemExit("提供商名称请用英文逗号连接，例如 deepseek,openai")
    if len(sys.argv) > 1:
        os.environ["CABIN_PROVIDERS"] = sys.argv[1]
        names = provider_list()
        if preferred() and preferred() not in names:
            raise SystemExit("当前 LLM_PROVIDER 或 LLM_BASE_URL 不在指定列表中，请先核对模型配置")
    else:
        names = (
            provider_list()
            if env("CABIN_PROVIDERS")
            else ([x["id"] for x in catalog()] or [preferred() or provider_list()[0]])
        )
    for name in names:
        spec = PROVIDERS[name]
        prefix = name.upper()
        if name == "custom" and preferred() not in ("custom", None):
            raise SystemExit("custom 需要独立的 LLM_BASE_URL，请将 LLM_PROVIDER 设为 custom")
        if name == "custom" and not env("LLM_BASE_URL"):
            os.environ["LLM_PROVIDER"] = "custom"
            os.environ["LLM_BASE_URL"] = input("兼容服务的 API 基址 > ").strip()
        if not (
            spec.model or env(prefix + "_MODEL") or (name == preferred() and env("LLM_MODEL_ID"))
        ):
            os.environ[prefix + "_MODEL"] = input(spec.label + " 模型名 > ").strip()
        if not spec.local and not (
            env(prefix + "_API_KEY") or (name == preferred() and env("LLM_API_KEY"))
        ):
            os.environ[prefix + "_API_KEY"] = getpass.getpass(
                spec.label + " API Key（隐藏输入，留空跳过）> "
            ).strip()
    print(
        "可选模型",
        ", ".join(x["label"] + " / " + x["model"] for x in catalog()) or "仅离线",
        flush=True,
    )
    os.execv(sys.executable, [sys.executable, "server.py"])


if __name__ == "__main__":
    try:
        configure()
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from None
