# ChatGPT for Mac 模式

当前实现由 [`chatgpt_mac_dictation.py`](../chatgpt_mac_dictation.py) 驱动，自动化操作 ChatGPT for macOS 自带的听写入口。

## 工作流程

1. 按住全局热键。
2. 脚本确认 ChatGPT 已运行，必要时在后台拉起它。
3. 脚本读取 ChatGPT 的 launcher 快捷键；如果读不到，会回退到默认值。
4. 打开 ChatGPT launcher 浮层。
5. 通过 macOS Accessibility 点按浮层里的“听写”按钮开始录音。
6. 松开热键后，再点按“发送”按钮结束本次听写。
7. 脚本读取浮层文本区域中的稳定结果，写入系统剪贴板。
8. 如果输出模式是 `paste`，脚本会切回之前的应用并自动粘贴。

## 前置条件

- 已安装 ChatGPT for macOS
- 已登录 ChatGPT 账户
- ChatGPT 可以正常打开 launcher
- ChatGPT 已获得麦克风权限
- 运行脚本的终端或 Python 解释器已获得辅助功能权限

## 首次使用

先安装依赖：

```bash
./setup.sh
```

然后启动：

```bash
./run.sh
```

建议在授予权限后补跑一次体检：

```bash
./run.sh --doctor
```

兼容别名：

```bash
./run-chatgpt-mac.sh
```

首次运行会保存以下配置：

- `Push-to-talk key`
- `Output mode`
- `Status feedback`
- `Vibe coding preset`
- `app_aware_routing`
- `restore_previous_app`
- `stabilize_seconds`
- `transcript_timeout_seconds`
- `open_new_chat_before_dictation`

配置保存到：

```text
~/.voice2paste/chatgpt_mac_config.json
```

## 默认值

- 热键：`ctrl_r`
- 输出模式：`clipboard`
- 切回原应用：开启
- 文本稳定等待：`1.2` 秒
- 转写超时：`20.0` 秒
- `open_new_chat_before_dictation`：关闭

## 可用参数

```bash
./run.sh --setup
./run.sh --doctor
./run.sh --app-aware
./run.sh --no-app-aware
./run.sh --status-ui both
./run.sh --preset code-edit
./run.sh --key f19
./run.sh --mode paste
./run.sh --dump-ui
./run.sh --open-new-chat
```

参数说明：

- `--setup`：重新运行配置
- `--doctor`：检查配置、ChatGPT 安装、辅助功能权限以及 launcher 可用性
- `--app-aware`：本次运行启用按应用切换策略
- `--no-app-aware`：本次运行关闭按应用切换策略
- `--status-ui`：临时覆盖本次运行的状态反馈方式
- `--preset`：临时覆盖本次运行的口述预设
- `--key`：临时覆盖本次运行热键
- `--mode`：临时覆盖输出模式
- `--dump-ui`：打印 ChatGPT 当前可访问性树摘要，便于排障
- `--open-new-chat`：兼容保留参数，脚本仍支持传入

## 输出模式

- `clipboard`：只写入剪贴板
- `paste`：写入剪贴板后切回前一个应用并粘贴

这个模式没有 `paste_enter`。

## 口述预设

可选预设：

- `plain`：保留原样转写
- `prompt`：整理成 send-ready 任务
- `code-edit`：整理成代码修改请求
- `bug-report`：整理成排障请求
- `terminal-command`：整理成命令生成请求

适合的口述例子：

- `prompt`：“帮我总结这个需求，拆成 3 个最小可交付步骤”
- `code-edit`：“把这个函数拆成两个私有方法，再补一个异常分支测试”
- `bug-report`：“这个接口偶发 500，帮我给出最可能的根因和最小修复方案”
- `terminal-command`：“生成一个 rg 命令，查所有 fetch 调用并排除 node_modules”

默认值是 `plain`，避免影响已有“原样转写”工作流。

## 状态反馈方式

可选值：

- `terminal`：只在终端打印状态
- `hud`：只显示 HUD
- `both`：同时显示终端和 HUD

HUD 会在屏幕右上角附近显示当前状态，适合你主要盯着 IDE 或聊天窗口时使用。

## 应用感知策略

`app_aware_routing` 开启后，脚本会根据热键按下时的前台应用，自动选择更合适的输出方式。

当前内置规则：

- `VS Code`：`paste + code-edit`
- `Claude`：`paste + prompt`
- `Terminal`：`clipboard + terminal-command`
- `iTerm`：`clipboard + terminal-command`

为了避免影响已有工作流，配置缺省时这个能力默认关闭；新一轮 setup 会显式询问是否开启。

每次开始听写前，终端都会打印一条 `ROUTING` 状态，告诉你本次实际生效的是哪一组策略。

如果启用了 HUD，这条路由状态也会在 HUD 里短暂出现。

## 运行状态反馈

监听时终端会输出清晰状态：

- `LISTENING`：已经开始听写，可以继续说话
- `TRANSCRIBING`：已经松开热键，正在等 ChatGPT 产出稳定文本
- `COPIED`：文本已经写入系统剪贴板
- `PASTED`：文本已经尝试粘贴回目标应用
- `EMPTY`：这次没有捕获到有效文本
- `ERROR`：启动、结束或 UI 自动化过程中失败

每次成功转写还会额外保存到：

```text
~/.voice2paste/last_transcript.txt
```

这个文件主要用于恢复，不依赖当前剪贴板内容是否还在。

## 关于 launcher 快捷键

脚本会尝试读取 ChatGPT 偏好设置中的 `KeyboardShortcuts_toggleLauncher`。如果读取失败，会回退到内置默认值。

文档层面可以把它理解为：

- 优先使用你在 ChatGPT 客户端里实际配置的 launcher 快捷键
- 读取不到时，使用脚本内置回退值

如果 launcher 打不开，优先检查 ChatGPT 当前的快捷键设置是否仍然可用。

## 权限要求

必须具备：

- `ChatGPT` 的麦克风权限
- 终端或 Python 的辅助功能权限

系统路径：

```text
System Settings -> Privacy & Security -> Microphone
System Settings -> Privacy & Security -> Accessibility
```

## 限制与风险

- 这个模式依赖 ChatGPT macOS 客户端当前暴露出的 Accessibility 树。
- 如果 ChatGPT 更新后按钮名称、窗口结构或元素标识发生变化，脚本可能无法找到“听写”或“发送”按钮。
- 这类问题通常可以先用 `--dump-ui` 收集当前 UI 摘要，再按新结构调整脚本。

## 适合什么场景

- 想直接利用 ChatGPT macOS 客户端已有的听写能力
- 可以接受 GUI 自动化方案相对更脆弱一些
