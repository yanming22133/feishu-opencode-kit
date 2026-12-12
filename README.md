# feishu-opencode-kit

把 **OpenCode** 接到飞书：手机在任意网络下给电脑上的 agent 下指令、看流式回复、点审批、收发文件。

这不是一个新框架，而是一套**可复用的部署件 + 踩坑手册**。核心通道来自 [moyuanhua/opencode-feishu-plugin](https://github.com/moyuanhua/opencode-feishu-plugin)（MIT），本仓库只补两件事：

1. **出站文件**：插件只会把「超长回答」转成 `.md`，没有开放的发文件入口。`feishu-send.py` 用两个 OpenAPI（上传 + 发消息）补上，零第三方依赖。
2. **可复现的部署步骤**：尤其是三个官方文档里查不到的平台坑（见 [docs/pitfalls.md](docs/pitfalls.md)）。

## 审批：从逐次到一键放行

默认 `permissionGate: "gate"` + `allowTools: ["read","glob","grep","webfetch"]`，所以 `bash` / `edit` 会逐个弹审批卡。

想让手机上的助手**完全不问**（turbo）：

```json
{ "permissionGate": "gate", "allowTools": ["*"] }
```

`allowTools` 在 `ask` 判定**之前**生效，`"*"` 命中所有动作，于是不会再出审批卡。
`permissionGate` 不要设成 `off`——那样插件不再接管判定，opencode 原生的 ask 没人应答，任务会挂住。

⚠️ 这等于把 shell 和文件编辑的审批全部关掉。能用 `bash` 的 agent 可以读写整台机器，**只在自己的机器上用**，别把这个配置分享出去。

想按会话细粒度控制，用 `/perm`：`🔒 只读` / `✏️ 可编辑` / `⚠️ 高风险审批` / `🔓 完全信任`。

## 交互模式：直连（推荐）

默认配置里 `threadRouting: false` + `quickNew: false`，效果是**打开机器人直接说话**：

- 普通文本 → 当前活跃会话；没有就**静默建一个**，不弹表单、不用 `/new`
- 不需要记任何斜杠命令
- 回复是一张流式运行卡（思考 / 工具调用 / 正文）

代价：不再有「一个话题 = 一个会话」的隔离，一个私聊里所有消息都进同一个会话。
想开新会话时用 `/new`（会弹表单卡），或去桌面端切。

如果你更喜欢「话题 = 会话、主聊天流当管理台」，把这两个开关删掉即可回到上游默认行为。

## 它长什么样

```
手机飞书 ──▶ 飞书服务器 ──(长连接/WSS，出站)──▶ 电脑上的 opencode serve
                                                   │
                                            插件：事件 → OpenCode 会话
                                                   │
                                            模型（默认 opencode-go/deepseek-v4.1-flash）
                                                   │
                                            流式卡片、审批卡、文件 ◀── 原路返回
```

不需要公网 IP、不需要端口映射、不需要内网穿透。

## 前置条件（三条硬性要求）

1. **飞书账号不能是「豆包一键登录」**。这类账号的自建应用只能收、不能发，`tenant_access_token` 恒定返回 `21001`。用手机号/邮箱注册的账号，并建一个免费企业。
2. 创建一个**企业自建应用**，开启机器人能力，开通四个权限（含 `im:resource`），发布版本，可用范围包含你自己。
3. 事件订阅与回调都用**长连接**。

完整后台配置（6 步）见 [docs/feishu-app-setup.md](docs/feishu-app-setup.md)。

## 安装

```powershell
# 1) 装通道插件
opencode plugin add opencode-feishu-plugin

# 2) 写配置（把 appId/appSecret 换成你自己的）
Copy-Item examples\feishu.json "$env:USERPROFILE\.config\opencode\plugins\feishu.json"
notepad "$env:USERPROFILE\.config\opencode\plugins\feishu.json"

# 3) 装文件投递脚本 + 开机自启
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

重启一次 opencode（`opencode service restart`），然后在飞书里私聊机器人发「你好」。

## 用法

| 你说 | 会发生什么 |
|---|---|
| 任意文本 | 当前会话追加一条 prompt，流式回复 |
| `/new` | 建会话表单（目录/模型/权限一次填完） |
| `/sessions`、`/resume` | 列出/续聊本机所有 OpenCode 会话 |
| `/model`、`/perm` | 按会话切模型 / 改审批档位 |
| `/sendfile <绝对路径>` | 把本机文件发回聊天（需上游 PR 合并；见 `patches/`） |
| 「发给我」 | agent 按 `examples/AGENTS.snippet.md` 调 `feishu-send.py` 推送文件 |

审批：shell/编辑等 `ask` 级操作会变成卡片，手机上点「允许一次 / 始终允许 / 拒绝」。

## 安全边界

- 只服务白名单里的 `open_id`；换应用/换组织后 `open_id` 会变，要重新填
- `allowedRoots` 限定可工作的目录，越界直接拒绝
- `sendFile` 侧：先 `realpath` 再判根（防符号链接绕过），拦截 `.env`/`id_rsa`/`*.pem` 等凭证文件，单文件 ≤30MB
- 机器人默认不开启「被加入外部群」「外部用户单聊」

## 目录结构

```
feishu-send.py              出站文件投递（Python 3.8+，标准库）
examples/feishu.json        配置模板（不含密钥）
examples/AGENTS.snippet.md  让 agent 知道「发给我」该做什么
scripts/install.ps1         Windows：安装脚本 + 登录自启
scripts/scan-secrets.ps1    发布前扫描密钥/个人路径
docs/feishu-app-setup.md    飞书后台 6 步
docs/pitfalls.md            三个平台坑（必读）
patches/                    给上游的 /sendfile 补丁
```

## 已知限制

- 飞书文件消息上限 30MB，超了先压
- Windows 的开机自启用启动文件夹（`scripts/install.ps1` 会装）；Linux/macOS 用 systemd/launchd，自行替换
- 插件是进程内单例，改完配置建议 `opencode service restart`，只 `reload` 可能留下旧实例持有长连接

## 许可

本仓库 MIT。通道能力归 [moyuanhua/opencode-feishu-plugin](https://github.com/moyuanhua/opencode-feishu-plugin)（MIT），飞书 SDK 归 [larksuite/node-sdk](https://github.com/larksuite/node-sdk)（Apache-2.0）。本仓库不包含它们的源码。
