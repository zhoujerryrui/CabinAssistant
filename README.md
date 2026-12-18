# CabinAssistant · 智能座舱助手与 CAN 仿真系统

用自然语言调节模拟座舱的双区温度、风速和车窗。FastAPI 与 LangGraph 生成操作计划，用户确认后由模拟控制器执行，并逐项回读状态。也可以通过 FAISS 查询手册，查看段落出处。网页和 Android 各自维护模拟车况，共用本机 Python 后端，默认离线。

![网页模拟控制与报文回读](docs/多提供商网页.png)

## 2.1 多提供商

双击 [启动多提供商](server/start-multi.command)，在本机输入 DeepSeek 和 OpenAI 的独立密钥，缺少的可以跳过。网页与 Android 均可从下拉菜单选择当前请求的模型，默认离线。其他提供商、自动检测和自定义网关见 [配置教程](AI_SETUP.md)。仅用本地模拟响应做了端到端测试，未使用真实密钥。

[Android 切换截图](docs/多提供商选择.png) · [网页切换截图](docs/多提供商网页.png)

## 先在电脑体验

在 Mac 双击 [server/start.command](server/start.command)，保持终端打开，访问 [本机仿真台](http://127.0.0.1:8766)。首次运行需要 Python 3.11 和网络，用于安装依赖。按 Ctrl+C 停止服务。

1. 输入“主驾调到23度，副驾调到24度，右前窗开到50%”，点“预览操作”。核对初始值，先点取消检查车况是否不变。
2. 再次预览并确认。网页展示目标温度、车窗开度、三条请求帧和对应反馈帧。温度设置不会启动空调。
3. 输入“主驾升高1度，风速调小一档”，预览相对调节。用“副驾调到35度”测试越界，用“开窗”测试澄清。
4. 切换到“查手册”，输入“风速有几档？”查看原文与出处。内置资料只描述本项目的模拟功能。

其他平台在工程根目录执行以下命令。Windows 上将 .venv/bin/python 换成 .venv\Scripts\python.exe。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r server/requirements.txt
.venv/bin/python server/server.py
```

## 在 Android 上使用

普通 Android 8.0 及以上设备建议使用“连接模式 → 本地演示”。新版包名为 com.carcontrol.demo.agent，与原版共存。安装后需要通过 adb 反向转发访问电脑上的服务。以下命令假设仅连接一个模拟器，多个设备时为 adb 加上 -s SERIAL。

```bash
# 使用 Android SDK 34 与 JDK 17 或 21
./gradlew assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb reverse tcp:8766 tcp:8766
```

- 点“一句话控制 → 填入示例 → 预览计划 → 确认执行”，等待逐项确认。手册查询不会发出车控指令。
- 在“车辆服务 → 调试工具”选择模拟下一条指令超时，然后修改一个温度目标，查看未确认提示。
- 使用独立 CAN 仿真时，还需启动 python3 can_sim/server.py 并运行 adb reverse tcp:8767 tcp:8767。详见 [CAN 说明](CAN_SETUP.md)。此模式与网页控制器相互独立。
- 原 AAOS 适配保留。新版包名不会继承旧包的特权授权。开发镜像未配置权限时请用本地演示。仅用于开发模拟器，禁止用于实车。断开调试后如需清理映射，执行 adb reverse --remove tcp:8766。

## 系统设计

| 层 | 核心实现 |
|---|---|
| 规划 | FastAPI 接收文本和状态，LangGraph 根据客户端选定的操作分支调度。离线用有限句式解析，在线由所选模型返回原生工具调用，LangChain Core 定义并调用提案与追问工具。 |
| 校验 | 白名单仅接受温度、风速和车窗开度。按快照换算相对值，校验范围、步长、区域和重复项。未能解析全句时不执行其中任何一项。 |
| 确认与反馈 | Android 重新核对快照，经原有网关发出指令，结合通道状态和目标值报告结果。网页用 60 秒一次性票据绑定计划和车况版本，确认后发往教学 CAN 控制器并检查回传令牌与数值。 |
| 检索 | PDF 按页、Markdown 按标题、TXT 按原文分段。使用字符二元组和三元组 TF-IDF、4096 维特征哈希、FAISS 余弦检索，最多返回 3 段。离线展示原文，在线由模型结合检索内容回答，并检查引用编号。 |
| 存储 | 可选 Redis 缓存检索命中的段落编号，MySQL 记录请求类型、模式、时间与数量。默认无数据库依赖。 |

车控与查询各自独立。服务端模型没有直接执行车辆动作的权限。多项指令分别执行，可能部分成功，不自动重试或回滚。网页采用加速的仿真时钟，不能用它评估实际车辆时延。

## 验证

```bash
# 需 JDK 17 或更高版本，使用上面的 Python 环境
./check.sh
# Android SDK 34，JDK 17 或 21
./gradlew assembleDebug
```

测试包括 38 项后端测试、8 项 CAN 仿真测试及 52 个 Java 断言。多提供商测试使用模拟响应，无需付费密钥。

[配置与接口](AI_SETUP.md) · [CAN 协议与故障注入](CAN_SETUP.md)

## Android 演示

| 预览计划 | 逐项回读 | 手册查询 |
|---|---|---|
| ![确认计划](docs/确认计划.png) | ![状态回读](docs/状态回读.png) | ![手册查询](docs/手册查询.png) |
