# 模型提供商与后端配置

## 快速体验

关闭先前运行的座舱后端，双击 [start-multi.command](server/start-multi.command)。根据终端提示分别输入 DeepSeek 和 OpenAI 的密钥，缺少其中一家的密钥时直接回车跳过。关闭终端后，脚本输入的凭据不会保存。普通 [start.command](server/start.command) 保留离线启动行为。

打开 [网页仿真台](http://127.0.0.1:8766)，在预览按钮旁的下拉菜单选择模型。Android 需要安装 2.1 版 APK，先执行 `adb reverse tcp:8766 tcp:8766`，然后在“一句话控制”或“查手册”弹窗里选择。网页切换提供商会取消当前预览。Android 每次打开弹窗从离线模式开始。修改服务端配置后重启服务，网页需刷新，Android 重新打开弹窗即可。

![Android 模型菜单，使用本地模拟服务测试](docs/多提供商选择.png)

## 通过终端启动

选择下面任意一种命令，在工程根目录执行。用英文逗号分隔提供商名称。脚本只提示输入缺失的参数。

```bash
./server/start.command --online deepseek,openai
./server/start.command --online zhipu,modelscope
./server/start.command --online ollama,vllm
./server/start.command --online custom
```

| 标识 | 模型环境变量 | 密钥环境变量 | 默认值或要求 |
|---|---|---|---|
| deepseek | DEEPSEEK_MODEL | DEEPSEEK_API_KEY | deepseek-flash |
| openai | OPENAI_MODEL | OPENAI_API_KEY | gpt-4.1-mini |
| zhipu | ZHIPU_MODEL | ZHIPU_API_KEY | 输入智谱账号可用模型 ID |
| modelscope | MODELSCOPE_MODEL | MODELSCOPE_API_KEY | 输入 ModelScope 服务模型 ID |
| ollama | OLLAMA_MODEL | OLLAMA_API_KEY | 默认使用本机 11434 端口，需先启动服务并准备模型 |
| vllm | VLLM_MODEL | VLLM_API_KEY | 默认使用本机 8000 端口，填写部署的模型名 |
| custom | CUSTOM_MODEL | CUSTOM_API_KEY | 需指定 LLM_BASE_URL，基址包含必要的路径前缀，如 /v1 |

本机回环服务可免密钥。远程兼容服务要求 HTTPS 和独立凭据。模型需支持 Chat Completions、工具调用和 JSON 对象输出。部分模型不支持并行工具调用，长指令建议先拆分验证。启用一个提供商只表示本地配置齐全，权限、额度、模型能力与实际连通性仍需请求验证。

## 自动检测与隔离

- 参考 Hello-Agents 第七章的提供商抽象。server/model_client.py 中的 PROVIDERS 保存预设，LLMClient.from_env() 解析环境变量，complete() 统一处理 HTTP、工具调用与 JSON 响应。沿用 httpx，无需另装模型 SDK。
- 通过 `./server/start.command --online` 自动读取现有环境变量，无配置时提示输入 DeepSeek 密钥。直接使用 Python 启动时需设置 CABIN_ONLINE=1。CABIN_PROVIDERS 可限定可选服务，例如 deepseek,openai。
- 单次请求的 provider 优先。省略时先看 LLM_PROVIDER，然后按 LLM_BASE_URL 识别已知端点，最后按允许列表或上表顺序寻找第一个配置完整的服务。显式指定的提供商配置错误会返回错误。请求失败不自动重发给别家。
- 通用变量 LLM_API_KEY 和 LLM_MODEL_ID 只用于 LLM_PROVIDER 或 LLM_BASE_URL 选中的服务。使用通用密钥必须明确目标。自定义网关请指定 LLM_PROVIDER=custom，不要将供应商原生密钥用于其他域名。地址只填基址，无需附加 /chat/completions。默认从进程环境读取，不会自动加载 .env。
- 客户端只提交提供商 ID，不接受客户端传入密钥、模型名或服务地址。GET /health 仅返回提供商 ID、展示名称和模型名等公开信息。在线规划发送指令与状态快照，在线手册查询发送问题与命中段落，可能产生费用。仅限本人本机开发使用，不要开放到公网。
- [DeepSeek API](https://api-docs.deepseek.com/zh-cn/) · [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) · [智谱兼容接口](https://docs.bigmodel.cn/cn/guide/develop/openai/introduction) · [Ollama 兼容接口](https://docs.ollama.com/api/openai-compatibility)

## 接口示例

以下两条 POST 命令会实际调用所选服务，执行前请确认已配置密钥并了解可能的费用。规划接口只生成提案。

```bash
curl http://127.0.0.1:8766/health
curl http://127.0.0.1:8766/plan -H 'Content-Type: application/json' -d '{"message":"风速三档","online":true,"provider":"deepseek","state":{"fan":2}}'
curl http://127.0.0.1:8766/manual -H 'Content-Type: application/json' -d '{"message":"风速有几档？","online":true,"provider":"openai"}'
```

离线请求省略 provider。手册无命中时直接返回资料不足，不调用模型。选用在线模式后如收到 401、403 或 429，请检查密钥、权限或配额。出现工具格式错误时先核对模型是否支持工具调用和 JSON。

## 手册

将有权使用的文字型 PDF、UTF-8 Markdown 或 TXT 放到 server/manuals 后重启。内置文本是模拟项目说明，若换用具体车型建议将演示手册移出目录，避免资料混用。PDF 的页号为文件页序，从 1 开始。扫描件需先 OCR。分段上限 420 字符，重叠 60 字符。检索依赖字面重合，不保证同义表达能召回，也可能召回不相关段落。引用编号校验只检查来源范围，仍需核对原文。

## API

访问 [FastAPI 接口页](http://127.0.0.1:8766/docs) 可查看字段。仅供本机单用户使用，无账号系统。请使用单进程，不要暴露到公网。

| 方法与路径 | 用途 |
|---|---|
| GET /health | 读取在线能力、索引片段数 |
| POST /plan | 输入 message、online、可选 provider 和 state，返回待确认 actions 或 clarification，不执行 |
| POST /manual | 输入 message、online 和可选 provider，返回 answer、sources 和 mode |
| GET /demo/state | 读取网页独立仿真车的状态 |
| POST /demo/preview | 服务端读取当前仿真状态并生成一次性计划 |
| POST /demo/confirm | 提交 ticket 和布尔 accept，返回回读结果或取消 |

```bash
curl http://127.0.0.1:8766/plan -H 'Content-Type: application/json' -d '{"message":"风速调低一档","state":{"fan":3}}'
curl http://127.0.0.1:8766/manual -H 'Content-Type: application/json' -d '{"message":"风速有几档？"}'
```

## 可选 Docker Compose

先关闭本机 8766 端口上的服务。在本机设置随机数据库口令并妥善保存，后续启动使用相同口令。不要提交口令。

```bash
export MYSQL_PASSWORD="$(openssl rand -hex 24)"
docker compose up --build -d
docker compose ps
docker compose exec cache redis-cli DBSIZE
docker compose exec db mysql -u cabin -p cabin -e 'SELECT * FROM events ORDER BY id DESC LIMIT 10'
docker compose down
```

Compose 默认关闭在线模型，仅将 API 映射到 127.0.0.1。MySQL 数据使用命名卷存储，Redis 缓存有效期 600 秒。先执行一次查询再看缓存和审计记录。仅本地化部署，Docker 镜像构建需要联网。
