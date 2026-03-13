# 常见问题与排障

## `Missing dependencies. Run ./setup.sh first.`

说明 Python 依赖还没有装好，或者你没有通过项目里的虚拟环境启动脚本。

处理方式：

```bash
./setup.sh
```

然后重新运行：

```bash
./run.sh
```

或：

```bash
./run-chatgpt-mac.sh
```

## `Microphone error: ...`

这是 OpenAI API 模式在打开录音设备时失败。

优先检查：

- macOS 是否已授予麦克风权限
- `portaudio` 是否已安装
- 当前输入设备是否可用

权限路径：

```text
System Settings -> Privacy & Security -> Microphone
```

## 录音后提示 `too short, ignored`

OpenAI API 模式会忽略时长过短的录音。按住热键时间至少要明显超过轻点一下。

## 自动粘贴没有发生

先区分模式：

- OpenAI API 模式：`paste` / `paste_enter` 依赖辅助功能权限
- ChatGPT Mac 模式：`paste` 同样依赖辅助功能权限，并且脚本会先尝试切回前一个应用

优先检查：

- 输出模式是否真的设成了 `paste` 或 `paste_enter`
- 终端或 Python 是否已在辅助功能白名单中

权限路径：

```text
System Settings -> Privacy & Security -> Accessibility
```

## `Accessibility permission is required.`

这是 ChatGPT Mac 模式最常见的启动错误之一。

处理方式：

- 在系统设置里把运行脚本的终端应用加入 `Accessibility`
- 重新启动终端后再试一次

## `ChatGPT is not running.` 或 launcher 打不开

ChatGPT Mac 模式要求 ChatGPT for macOS 可被启动并且 launcher 快捷键可用。

优先检查：

- ChatGPT 是否已经安装
- 是否已经登录
- 手动按一次 ChatGPT 的 launcher 快捷键是否能打开浮层

如果 launcher 快捷键被你改过，脚本会尝试读取新值；但如果客户端状态异常，仍可能打不开。

## `Unable to find the ChatGPT launcher dictation button.` 或 `send button`

这通常表示 ChatGPT 更新后，当前 Accessibility 结构和脚本假设不一致。

先运行：

```bash
./run-chatgpt-mac.sh --dump-ui
```

它会打印当前可访问性树摘要，用来确认按钮标题、描述、标识符或几何位置是否变了。

## `No transcript was captured.`

这是 ChatGPT Mac 模式在发送后没有读到稳定文本。

优先检查：

- ChatGPT 当前网络是否正常
- 听写是否真的已经开始
- 说话时间是否过短

如果只是结果回填较慢，可以手动编辑：

```text
~/.voice2paste/chatgpt_mac_config.json
```

把 `transcript_timeout_seconds` 调大一些，例如 `30.0`。

## 需要重新配置

直接重新跑配置向导：

```bash
./run.sh --setup
./run-chatgpt-mac.sh --setup
```

## 不确定当前该用哪种模式

建议标准是：

- 想要稳定、明确、可配置：用 OpenAI API 模式
- 没有 API Key：用 ChatGPT Mac 模式
