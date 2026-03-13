# ChatGPT Mac 模式

这个模式由 [`chatgpt_mac_dictation.py`](../chatgpt_mac_dictation.py) 驱动，不直接调用 OpenAI API，而是自动化操作 ChatGPT for macOS 自带的听写入口。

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
./run-chatgpt-mac.sh
```

首次运行会保存以下配置：

- `Push-to-talk key`
- `Output mode`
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
./run-chatgpt-mac.sh --setup
./run-chatgpt-mac.sh --key f19
./run-chatgpt-mac.sh --mode paste
./run-chatgpt-mac.sh --dump-ui
./run-chatgpt-mac.sh --open-new-chat
```

参数说明：

- `--setup`：重新运行配置
- `--key`：临时覆盖本次运行热键
- `--mode`：临时覆盖输出模式
- `--dump-ui`：打印 ChatGPT 当前可访问性树摘要，便于排障
- `--open-new-chat`：兼容保留参数，脚本仍支持传入

## 输出模式

- `clipboard`：只写入剪贴板
- `paste`：写入剪贴板后切回前一个应用并粘贴

这个模式没有 `paste_enter`。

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

- 没有 OpenAI API Key
- 想直接利用 ChatGPT macOS 客户端已有的听写能力
- 可以接受 GUI 自动化方案相对更脆弱一些
