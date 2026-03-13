# OpenAI API 模式

这个模式由 [`voice2paste.py`](../voice2paste.py) 驱动，直接录制麦克风音频并调用 OpenAI 语音转写接口。

## 工作流程

1. 按住全局热键开始录音。
2. 松开热键停止录音。
3. 脚本把音频保存为临时 WAV 文件并提交到 OpenAI。
4. 返回的文本会写入系统剪贴板。
5. 如果输出模式是 `paste` 或 `paste_enter`，脚本会模拟 `Cmd+V`，必要时再补一个回车。

## 首次使用

先安装依赖：

```bash
./setup.sh
```

然后启动：

```bash
./run.sh
```

首次运行会要求输入或确认这些配置项：

- `OpenAI API key`
- `Push-to-talk key`
- `Output mode`
- `Transcription language`
- `Model`

配置保存到：

```text
~/.voice2paste/config.json
```

## 默认值

- 热键：`alt_r`
- 输出模式：`clipboard`
- 语言：`ja`
- 模型：`gpt-4o-transcribe`

## 可用参数

```bash
./run.sh --setup
./run.sh --key f19
./run.sh --mode paste
./run.sh --mode paste_enter
./run.sh --language ja
./run.sh --model gpt-4o-transcribe
```

参数说明：

- `--setup`：重新运行配置向导
- `--key`：临时覆盖本次运行使用的热键
- `--mode`：临时覆盖输出模式
- `--language`：临时覆盖转写语言
- `--model`：临时覆盖转写模型

## 热键选项

可选热键来自脚本内置映射：

- `alt_r`
- `alt_l`
- `cmd_r`
- `ctrl_r`
- `f18`
- `f19`
- `f20`

## 输出模式

- `clipboard`：只写入剪贴板
- `paste`：写入剪贴板后自动粘贴
- `paste_enter`：写入剪贴板后自动粘贴并按回车

## 权限与依赖

必须具备：

- 麦克风权限

以下情况还需要辅助功能权限：

- 输出模式是 `paste`
- 输出模式是 `paste_enter`

依赖安装由 [`setup.sh`](../setup.sh) 完成，主要包括：

- Python 虚拟环境 `.venv`
- `portaudio`
- `numpy`
- `sounddevice`
- `pynput`
- `openai`

## 行为细节

- 如果环境变量 `OPENAI_API_KEY` 已设置，脚本会优先使用环境变量，而不是配置文件中的 API Key。
- 录音时间小于约 `0.3s` 时，本次输入会被忽略。
- 脚本会优先选择第一个“非虚拟输入设备”作为录音设备，并跳过名称中带有 `blackhole`、`soundflower`、`loopback`、`virtual`、`aggregate` 的设备。

## 适合什么场景

- 需要稳定的“按住说话，松开出字”
- 需要控制转写语言或模型
- 希望尽量减少对 GUI 自动化的依赖
