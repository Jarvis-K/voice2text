# 配置说明

## 配置文件位置

- `~/.voice2paste/chatgpt_mac_config.json`

`voice2paste` 现在只使用这一份配置。

运行期还会写入一份最近转写结果：

- `~/.voice2paste/last_transcript.txt`

## 配置项

典型字段如下：

```json
{
  "ptt_key": "ctrl_r",
  "output_mode": "clipboard",
  "status_feedback_mode": "both",
  "vibe_preset": "plain",
  "app_aware_routing": false,
  "restore_previous_app": true,
  "stabilize_seconds": 1.2,
  "transcript_timeout_seconds": 20.0,
  "open_new_chat_before_dictation": false
}
```

字段说明：

- `ptt_key`：全局热键
- `output_mode`：输出行为
- `status_feedback_mode`：运行时状态反馈方式
- `vibe_preset`：口述结果的轻量整形方式
- `app_aware_routing`：是否允许按前台应用自动覆盖 `output_mode` 和 `vibe_preset`
- `restore_previous_app`：完成后是否切回前一个应用
- `stabilize_seconds`：等待转写结果稳定的最短时间
- `transcript_timeout_seconds`：等待结果的最长时间
- `open_new_chat_before_dictation`：兼容保留开关

## 内置应用策略

当前内置映射：

- `com.microsoft.VSCode` -> `paste` + `code-edit`
- `com.anthropic.claudefordesktop` -> `paste` + `prompt`
- `com.apple.Terminal` -> `clipboard` + `terminal-command`
- `com.googlecode.iterm2` -> `clipboard` + `terminal-command`

## 自定义应用策略

你可以手动在配置里增加 `app_defaults`，覆盖或扩展内置映射。

示例：

```json
{
  "app_aware_routing": true,
  "app_defaults": {
    "com.example.my-editor": {
      "profile_name": "My Editor",
      "output_mode": "paste",
      "vibe_preset": "code-edit",
      "restore_previous_app": true
    }
  }
}
```

如果你不知道某个应用的 bundle id，可以在 macOS 上执行：

```bash
mdls -name kMDItemCFBundleIdentifier /Applications/YourApp.app
```

## 热键枚举

可选热键值：

- `alt_r`
- `alt_l`
- `cmd_r`
- `ctrl_r`
- `f18`
- `f19`
- `f20`

## 输出模式

- `clipboard`
- `paste`

## 状态反馈方式

- `terminal`
- `hud`
- `both`

## 口述预设

- `plain`
- `prompt`
- `code-edit`
- `bug-report`
- `terminal-command`

## 临时覆盖配置

命令行参数只影响当前这次运行，不会自动改写配置文件。

示例：

```bash
./run.sh --doctor
./run.sh --app-aware
./run.sh --no-app-aware
./run.sh --status-ui hud
./run.sh --preset bug-report
./run.sh --key f19 --mode paste
./run.sh --dump-ui
./run-chatgpt-mac.sh --key ctrl_r --mode paste
```
