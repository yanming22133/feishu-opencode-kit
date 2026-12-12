# 三个平台坑（按踩到的顺序）

这三条在飞书官方文档里都查不到，全部是实测复现的。装完不生效时，先按顺序对一遍。

## 1. 豆包账号：能收不能发，`21001`

**现象**

- 机器人能收到你的消息（长连接日志正常）
- 一条回复都发不出去
- 日志：`failed to get tenant_access_token, code: 21001, msg: Access denied due to platform policy`

**根因**

用「豆包一键登录」注册的飞书个人账号，其名下自建应用在申请 `tenant_access_token` 时被平台策略拒绝。2026-10 起集中出现，官方仓库有多个 issue（[larksuite/openclaw-lark#639](https://github.com/larksuite/openclaw-lark/issues/639)、[larksuite/cli#2815](https://github.com/larksuite/cli/issues/2815)）。

判据：`https://feishu.cn/admin` 提示「当前登录身份为 …（豆包账号），请创建企业以访问管理后台」。

**修复**

换手机号/邮箱注册的飞书账号，建一个免费企业，在新组织下重建应用。
应用 ID、密钥、`open_id` 全部会变，配置要整体替换。

**排除法**：故意写错 secret 会返回 `10014`，不是 `21001`——说明应用本身被识别，卡的是账号策略层。

## 2. `opencode reload` 之后长连接消失（leader 锁空窗）

**现象**

- `opencode reload` 后机器人彻底沉默，日志只有 `非网关 leader（其他实例持有），跳过启动`
- 但锁文件里的进程**还活着**（就是主服务本身）

**根因**

插件用「谁当 leader」来决定谁持有长连接，锁里记 `pid + 启动时刻`。
`reload` 卸载了旧插件实例（日志会出现「飞书长连接已停止」），但锁没释放；新实例看到 pid 还活着，就认为「别人在连」，于是**没有任何实例在连**。

**修复**

```powershell
Remove-Item "$env:USERPROFILE\.local\state\opencode\opencode-feishu-plugin.gateway.lock" -Recurse -Force
opencode reload
```

日志出现「已当选网关 leader」+「飞书长连接已启动（WSClient）」才算恢复。
更稳妥的做法：改完配置直接 `opencode service restart`。

## 3. 换应用/换组织后，owner 绑定失效（消息被静默丢弃）

**现象**

- 事件明明到了：日志里 `收到飞书消息`
- 紧接着 `忽略非白名单用户 sender=ou_...`
- 机器人完全不回

**根因**

插件把「第一个私聊的人」记为 owner，存在 OpenCode 的 storage 里（key `feishu:v2:owner`）。
换应用/换租户后，同一个人的 `open_id` 会变，于是新身份不在白名单里，被静默忽略。
（旧应用时代绑定的那个 `open_id` 会一直留着。）

**修复**

把新 `open_id` 显式写进配置，而不是依赖自动绑定：

```json
{ "allowUsers": ["ou_你的新openid"] }
```

拿 `open_id` 最快的方法（有 `im:message:readonly` 权限即可）：

```powershell
# GET /open-apis/im/v1/messages?container_id_type=chat&container_id=<chat_id>
# 返回 items[].sender.id
```

`chat_id` 就在日志的 `收到飞书消息` 那一行里。

## 4. 文字能发，文件报 `99991672`

**现象**

- 普通文本消息正常
- 一发文件就 400：`Access denied. One of the following scopes is required: [im:resource:upload, im:resource]`

**根因**

发消息的 scope（`im:message:send_as_bot`）不覆盖**上传资源**。上传走 `im/v1/files`，需要 `im:resource`。

**修复**

在权限里加 `im:resource`。注意 **不要写 `im:resource:upload`**——API 报错里虽然列了它，但后台的批量导入器只认 `im:resource`，写错会提示「格式错误，请检查」。

另外：应用**发布之后**，权限管理页的「开通权限」按钮会变灰，导入也会报格式错误。必须先 `版本管理与发布 → 创建版本 → 保存`（进入待申请状态），再回去改权限，然后重新发版。

## 附：改配置后为什么建议 restart 而不是 reload

插件在**同一进程内**是单例（日志：`检测到同进程重复 setup，跳过启动（仅首个实例生效）`）。
`reload` 只会新建实例并让它跳过启动，旧实例仍持有长连接和**旧配置**——`allowUsers` 这类字段改了也不生效。

`feishu-send.py`、`AGENTS.md` 这类不涉及插件状态的改动，不需要重启。
