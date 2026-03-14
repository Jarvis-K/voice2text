# 常见问题与排障

## 先跑一次体检

大多数首启问题，先执行：

```bash
./run.sh --doctor
```

它会集中检查：

- 配置是否存在
- ChatGPT for macOS 是否安装
- 终端 / Python 是否已经拿到 `Accessibility`
- ChatGPT launcher 是否能正常打开

## `Missing .venv. Run ./setup.sh first.`

说明你还没有创建项目虚拟环境，或者不是从仓库根目录启动。

处理方式：

```bash
./setup.sh
```

然后重新运行：

```bash
./run.sh
```

兼容别名也可以：

```bash
./run-chatgpt-mac.sh
```

## `Missing dependencies. Run ./setup.sh first.`

说明虚拟环境已经存在，但 Python 包还没装好，或者依赖安装失败过。

处理方式：

```bash
./setup.sh
```

## 自动粘贴没有发生

`paste` 依赖辅助功能权限，并且脚本会先尝试切回前一个应用。

优先检查：

- 输出模式是否真的设成了 `paste`
- 终端或 Python 是否已在辅助功能白名单中
- 先跑 `./run.sh --doctor` 看 launcher smoke test 是否通过

权限路径：

```text
System Settings -> Privacy & Security -> Accessibility
```

## 输出看起来被“包装”了

如果你发现转写结果不再是纯原文，而是多了 `Task`、`Code edit request` 之类的结构，优先检查当前预设是不是已经切到：

- `prompt`
- `code-edit`
- `bug-report`
- `terminal-command`

如果你只想保留原样转写，改回：

```bash
./run.sh --preset plain
```

或者重新运行：

```bash
./run.sh --setup
```

## 模式为什么会自动变化

如果你在 `VS Code`、`Claude`、`Terminal` 或 `iTerm` 里触发热键，而且已经开启 `app_aware_routing`，脚本可能会自动切换：

- 输出模式
- 口述预设
- 是否切回原应用

先看终端里的这条状态：

```text
[ROUTING] ...
```

如果你想临时关闭：

```bash
./run.sh --no-app-aware
```

如果你想长期关闭：

- 重新运行 `./run.sh --setup`
- 或把配置文件里的 `app_aware_routing` 改成 `false`

如果你想保留 app-aware，但规则不对，检查 `app_defaults` 里的 bundle id 是否写对。

## HUD 没有出现

如果你已经切到 `hud` 或 `both`，但屏幕上没有看到状态浮层，优先检查：

- 当前运行参数里是否真的启用了 `--status-ui hud` 或 `--status-ui both`
- 是否仍然只在旧配置里保留了 `terminal`
- 是否是通过远程桌面、受限桌面会话或特殊窗口管理环境运行

可以先用：

```bash
./run.sh --doctor --status-ui hud
```

确认主链路正常，再回到日常监听模式。

如果你临时不想依赖 HUD，可以改回：

```bash
./run.sh --status-ui terminal
```

## `Accessibility permission is required.`

这是当前模式最常见的启动错误之一。

处理方式：

- 在系统设置里把运行脚本的终端应用加入 `Accessibility`
- 重新启动终端后再试一次

## `ChatGPT is not running.` 或 launcher 打不开

当前实现要求 ChatGPT for macOS 可被启动并且 launcher 快捷键可用。

优先检查：

- ChatGPT 是否已经安装
- 是否已经登录
- 手动按一次 ChatGPT 的 launcher 快捷键是否能打开浮层

如果 launcher 快捷键被你改过，脚本会尝试读取新值；但如果客户端状态异常，仍可能打不开。

## `Unable to find the ChatGPT launcher dictation button.` 或 `send button`

这通常表示 ChatGPT 更新后，当前 Accessibility 结构和脚本假设不一致。

先运行：

```bash
./run.sh --dump-ui
```

它会打印当前可访问性树摘要，用来确认按钮标题、描述、标识符或几何位置是否变了。

如果你只是想先确认基础链路有没有断，也可以先运行：

```bash
./run.sh --doctor
```

## `No transcript was captured.`

这是脚本在发送后没有读到稳定文本。

优先检查：

- ChatGPT 当前网络是否正常
- 听写是否真的已经开始
- 说话时间是否过短

如果只是结果回填较慢，可以手动编辑：

```text
~/.voice2paste/chatgpt_mac_config.json
```

把 `transcript_timeout_seconds` 调大一些，例如 `30.0`。

如果你怀疑剪贴板已经被后续操作覆盖，可以检查最近一次成功结果：

```text
~/.voice2paste/last_transcript.txt
```

## 需要重新配置

直接重新跑配置向导：

```bash
./run.sh --setup
./run-chatgpt-mac.sh --setup
```
