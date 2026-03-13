# 配置说明

## 配置文件位置

- OpenAI API 模式：`~/.voice2paste/config.json`
- ChatGPT Mac 模式：`~/.voice2paste/chatgpt_mac_config.json`

两个模式互不共用配置。

## OpenAI API 模式配置项

典型字段如下：

```json
{
  "openai_api_key": "...",
  "ptt_key": "alt_r",
  "output_mode": "clipboard",
  "language": "ja",
  "model": "gpt-4o-transcribe"
}
```

字段说明：

- `openai_api_key`：OpenAI API Key
- `ptt_key`：全局按住说话热键
- `output_mode`：输出行为
- `language`：转写语言
- `model`：转写模型

## ChatGPT Mac 模式配置项

典型字段如下：

```json
{
  "ptt_key": "ctrl_r",
  "output_mode": "clipboard",
  "restore_previous_app": true,
  "stabilize_seconds": 1.2,
  "transcript_timeout_seconds": 20.0,
  "open_new_chat_before_dictation": false
}
```

字段说明：

- `ptt_key`：全局热键
- `output_mode`：输出行为
- `restore_previous_app`：完成后是否切回前一个应用
- `stabilize_seconds`：等待转写结果稳定的最短时间
- `transcript_timeout_seconds`：等待结果的最长时间
- `open_new_chat_before_dictation`：兼容保留开关

## 热键枚举

两套脚本都支持同一组热键值：

- `alt_r`
- `alt_l`
- `cmd_r`
- `ctrl_r`
- `f18`
- `f19`
- `f20`

## 输出模式对比

OpenAI API 模式：

- `clipboard`
- `paste`
- `paste_enter`

ChatGPT Mac 模式：

- `clipboard`
- `paste`

## 临时覆盖配置

命令行参数只影响当前这次运行，不会自动改写配置文件。

示例：

```bash
./run.sh --key f19 --mode paste
./run.sh --language en --model gpt-4o-transcribe
./run-chatgpt-mac.sh --key ctrl_r --mode paste
```

## 环境变量

OpenAI API 模式支持：

```bash
export OPENAI_API_KEY="..."
```

优先级：

1. `OPENAI_API_KEY`
2. `~/.voice2paste/config.json` 里的 `openai_api_key`

如果你不希望把 API Key 写入配置文件，可以只使用环境变量。
