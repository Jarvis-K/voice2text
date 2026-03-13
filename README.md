# voice2paste

`voice2paste` 是一个面向 macOS 的全局按键语音转写工具：按住热键开始录音，松开热键后把转写结果写入系统剪贴板，或者直接粘贴回当前应用。

仓库当前提供两条实现路径：

| 模式 | 启动命令 | 适合场景 |
| --- | --- | --- |
| OpenAI API 模式 | `./run.sh` | 你有 OpenAI API Key，希望可配置语言和模型 |
| ChatGPT Mac 模式 | `./run-chatgpt-mac.sh` | 你没有 API Key，想直接复用 ChatGPT macOS 客户端的听写能力 |

## 核心能力

- 全局热键按住说话，松开后转写
- 默认输出到系统剪贴板
- 可选自动粘贴到当前应用
- OpenAI 模式额外支持“粘贴后回车”
- 默认转写语言为 `ja`，也可以在 OpenAI 模式中改成其他语言
- 两种模式分别保存自己的配置文件

## 系统要求

- macOS
- Python 3
- Homebrew
- `portaudio`（`./setup.sh` 会自动检查并安装）
- 如果使用 ChatGPT Mac 模式：已安装并登录 ChatGPT for macOS

## 快速开始

1. 安装依赖：

```bash
./setup.sh
```

2. 按你的使用方式启动：

```bash
./run.sh
```

或：

```bash
./run-chatgpt-mac.sh
```

3. 首次运行时完成交互式配置。
4. 给相关应用授予必要权限。

## Vibe Coding 工作流

如果你经常在 IDE、终端和 AI 编码助手之间切换，`voice2paste` 最适合承担“把脑中的指令快速送进输入框”这一层：少打字，减少中断，让你把更多注意力留在代码和反馈循环上。

```mermaid
flowchart TD
    A[出现想法 / Bug / 待修改点] --> B[按住全局热键开始说话]
    B --> C[直接口述需求、报错、修改意图]
    C --> D{转写模式}
    D -->|OpenAI API 模式| E[gpt-4o-transcribe 转写]
    D -->|ChatGPT Mac 模式| F[复用 ChatGPT for macOS 听写]
    E --> G[文本写入剪贴板或自动粘贴]
    F --> G
    G --> H[发送到 IDE / 终端 / AI 助手]
    H --> I[生成代码、命令、测试或文档]
    I --> J[继续验证和下一轮迭代]
```

适合直接口述的内容：

- “帮我把这个函数拆成两个私有方法，再补一个异常分支测试”
- “总结这个报错，给出最小修复方案”
- “生成一个 `rg` 命令，查所有 `fetch(` 的调用位置”

推荐搭配方式：

- `clipboard`：适合先整理想法，再粘贴到 Cursor、Claude Code、ChatGPT 或终端
- `paste`：适合焦点已经在目标输入框里，松键后立即落字
- `paste_enter`：适合把一句话直接发到聊天输入框或命令框里（仅 OpenAI API 模式）

## 权限要求

OpenAI API 模式：

- `Microphone`
- 如果输出模式是 `paste` 或 `paste_enter`，还需要 `Accessibility`

ChatGPT Mac 模式：

- `ChatGPT` 的 `Microphone`
- 运行脚本的终端或 Python 解释器的 `Accessibility`

系统路径：

```text
System Settings -> Privacy & Security -> Microphone
System Settings -> Privacy & Security -> Accessibility
```

## 常用命令

OpenAI API 模式：

```bash
./run.sh
./run.sh --setup
./run.sh --key f19
./run.sh --mode paste
./run.sh --mode paste_enter
./run.sh --language ja
./run.sh --model gpt-4o-transcribe
```

ChatGPT Mac 模式：

```bash
./run-chatgpt-mac.sh
./run-chatgpt-mac.sh --setup
./run-chatgpt-mac.sh --key ctrl_r
./run-chatgpt-mac.sh --mode paste
./run-chatgpt-mac.sh --dump-ui
```

## 配置文件

- OpenAI API 模式：`~/.voice2paste/config.json`
- ChatGPT Mac 模式：`~/.voice2paste/chatgpt_mac_config.json`

如果设置了环境变量 `OPENAI_API_KEY`，OpenAI API 模式会优先使用环境变量中的值，而不是配置文件中的 `openai_api_key`。

## 文档导航

- [OpenAI API 模式说明](docs/openai-api-mode.md)
- [ChatGPT Mac 模式说明](docs/chatgpt-mac-mode.md)
- [配置说明](docs/configuration.md)
- [常见问题与排障](docs/troubleshooting.md)

## 模式选择建议

- 优先选 OpenAI API 模式：行为更直接，参数更清晰，可自定义语言和模型。
- 没有 API Key 时选 ChatGPT Mac 模式：不依赖 OpenAI API，但依赖 ChatGPT macOS 客户端的可访问性界面，稳定性会受客户端 UI 变化影响。
