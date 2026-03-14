# Vibe Coding 体验路线图

这份路线图把 `voice2paste` 从“可用脚本”逐步推进到“低摩擦输入层”。

当前状态：

- Phase 1 已完成
- Phase 2 已完成第一步：预设与轻量整形
- Phase 3 已完成第一步：按应用切换策略
- Phase 3 已完成第二步：HUD 状态反馈

## 目标

- 降低首次成功成本
- 让运行状态足够可见
- 让 IDE、终端、AI 助手之间的口述输入更顺手
- 失败后有清晰恢复路径

## Phase 1：首启更顺滑

当前目标：

- 增加 `./run.sh --doctor`，集中检查配置、权限、ChatGPT 安装和 launcher 可用性
- 在 setup 中明确 `restore_previous_app`
- 运行时输出清晰状态：`LISTENING`、`TRANSCRIBING`、`COPIED`、`PASTED`、`EMPTY`、`ERROR`
- 保存最近一次成功转写到 `~/.voice2paste/last_transcript.txt`

完成标准：

- 用户可以先 `--setup`，再 `--doctor`，最后进入日常监听
- 出错时不需要先翻文档，也知道下一步往哪里查

## Phase 2：面向 Vibe Coding 的输入预设

目标：

- 加入口述预设，例如 `prompt`、`code-edit`、`bug-report`、`terminal-command`
- 针对不同预设自动补充轻量前缀或输出整形
- 为 IDE、聊天输入框、终端准备不同默认行为

完成标准：

- 用户不只是“把语音变文字”，而是“把意图直接变成更可发送的指令”

当前进度：

- 已支持 `plain`、`prompt`、`code-edit`、`bug-report`、`terminal-command`
- 已支持按前台应用自动切换默认策略
- Phase 3 继续承接更轻的状态层和常驻入口

## Phase 3：应用感知与低打扰反馈

目标：

- 基于前台应用决定默认输出策略
- 提供更低打扰的可视状态，例如 menu bar 或轻量 HUD
- 减少对终端窗口可见性的依赖

完成标准：

- Vibe coding 时用户主要盯着编辑器，不需要回看终端确认状态

当前进度：

- 已支持前台应用驱动的 mode/preset 选择
- 已支持 HUD 级别的轻量状态反馈
- 仍未做完整 menu bar 常驻入口

## Phase 4：恢复与回放

目标：

- 增加最近几次转写历史
- 支持快速重贴、重新复制、导出诊断
- 把排障从“工程师命令”进一步变成“可恢复操作”

完成标准：

- 转写偶发失败时，用户还能继续当前工作流，而不是被迫中断
