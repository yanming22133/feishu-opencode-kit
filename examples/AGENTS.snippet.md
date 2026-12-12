# 让 agent 知道「发给我」= 调用 feishu-send.py

把下面这段追加到你的 `~/.config/opencode/AGENTS.md`（或项目级 `AGENTS.md`）。路径按实际安装位置改。

```markdown
## 远程投递（飞书）

用户说「发给我 / 发我手机 / 传过来 / send me」时，不要只给路径，直接推送：

```powershell
python "$env:USERPROFILE\.config\opencode\feishu\feishu-send.py" "<绝对路径>" --text "<一句话说明>"
```

- 成功只回「已发到飞书：文件名（大小）」；失败把 stderr 原样贴出，不要重试超过一次。
- 单文件上限 30MB；目录先压 zip；超过上限就先说明。
- 首次使用若报「不知道发给谁」，先跑一次 `--discover`。
```

要点：

- 写「不要只给路径」很重要，否则模型会热心地把路径贴给你，而你在外面打不开
- 30MB 是飞书文件消息的硬上限，提前说清楚可以少一轮往返
- `--discover` 只在你第一次私聊机器人之后才有用（它从插件日志里找 `open_id`）
