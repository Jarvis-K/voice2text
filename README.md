# voice2paste

`voice2paste` 是一个面向 macOS 的全局按键语音转写工具：按住热键开始 ChatGPT for Mac 听写，松开热键后把转写结果写入系统剪贴板，或者直接粘贴回当前应用。

## 核心能力

- 全局热键按住说话，松开后转写
- 默认输出到系统剪贴板
- 可选自动粘贴到当前应用
- 直接复用 ChatGPT for macOS 自带的听写入口
- 不需要 OpenAI API Key
- 提供 `--doctor` 预检和最近一次转写恢复文件
- 提供面向 Vibe coding 的口述预设
- 支持按前台应用自动切换输出策略
- 支持轻量 HUD，减少对终端窗口的依赖

## 系统要求

- macOS
- Python 3
- 已安装并登录 ChatGPT for macOS

## 快速开始

1. 安装依赖：

```bash
./setup.sh
```

2. 启动：

```bash
./run.sh
```

3. 首次运行时完成交互式配置。
4. 给相关应用授予必要权限。
5. 运行一次体检，确认 ChatGPT、权限和 launcher 路径都正常：

```bash
./run.sh --doctor
```

兼容保留命令：

```bash
./run-chatgpt-mac.sh
```

## Vibe Coding 工作流

如果你经常在 IDE、终端和 AI 编码助手之间切换，`voice2paste` 最适合承担“把脑中的指令快速送进输入框”这一层：少打字，减少中断，让你把更多注意力留在代码和反馈循环上。

```mermaid
flowchart TD
    A[出现想法 / Bug / 待修改点] --> B[按住全局热键开始说话]
    B --> C[直接口述需求、报错、修改意图]
    C --> D[ChatGPT for macOS 听写]
    D --> E[文本写入剪贴板或自动粘贴]
    E --> F[发送到 IDE / 终端 / AI 助手]
    F --> G[生成代码、命令、测试或文档]
    G --> H[继续验证和下一轮迭代]
```

适合直接口述的内容：

- “帮我把这个函数拆成两个私有方法，再补一个异常分支测试”
- “总结这个报错，给出最小修复方案”
- “生成一个 `rg` 命令，查所有 `fetch(` 的调用位置”

推荐搭配方式：

- `clipboard`：适合先整理想法，再粘贴到 Cursor、Claude Code、ChatGPT 或终端
- `paste`：适合焦点已经在目标输入框里，松键后立即落字

推荐预设：

- `plain`：保留原样转写，适合通用输入
- `prompt`：把口述整理成更适合发给 AI 的任务
- `code-edit`：适合让 AI 直接做代码修改
- `bug-report`：适合描述报错、定位原因、要求最小修复
- `terminal-command`：适合让 AI 生成终端命令而不是直接执行

应用感知默认策略：

- `VS Code`：默认更适合 `paste + code-edit`
- `Claude`：默认更适合 `paste + prompt`
- `Terminal` / `iTerm`：默认更适合 `clipboard + terminal-command`

状态反馈方式：

- `terminal`：只在终端打印状态
- `hud`：只显示屏幕 HUD
- `both`：同时保留终端和 HUD

## 权限要求

- `ChatGPT` 的 `Microphone`
- 运行脚本的终端或 Python 解释器的 `Accessibility`

系统路径：

```text
System Settings -> Privacy & Security -> Microphone
System Settings -> Privacy & Security -> Accessibility
```

## 常用命令

```bash
./run.sh
./run.sh --setup
./run.sh --doctor
./run.sh --app-aware
./run.sh --status-ui both
./run.sh --preset code-edit
./run.sh --key ctrl_r
./run.sh --mode paste
./run.sh --dump-ui
```

## 配置文件

- `~/.voice2paste/chatgpt_mac_config.json`
- `~/.voice2paste/last_transcript.txt`

## 文档导航

- [ChatGPT for Mac 模式说明](docs/chatgpt-mac-mode.md)
- [配置说明](docs/configuration.md)
- [常见问题与排障](docs/troubleshooting.md)
- [Vibe Coding 体验路线图](docs/vibe-coding-roadmap.md)
