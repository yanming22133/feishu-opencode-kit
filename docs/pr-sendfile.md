# PR: 新增 `/sendfile` 命令，把本机文件发回聊天

## 背景

插件已经能把「超长最终答案」转成 `.md` 发回（`finalAnswerFileMinBytes` 分支），内部也有 `sender.sendFile(chatId, fileName, content, replyToMessageId)`。
但用户手动指定的文件没有入口：在手机上没法让 agent「把这个 PDF 发给我」，只能看到路径。

## 方案

新增一个命令（不是工具调用，避免污染模型上下文）：

```
/sendfile <绝对路径>
```

行为：

1. `realpath` 解析 → 必须在 `allowedRoots` 内（防符号链接绕过）
2. 必须是普通文件；目录提示先压 zip
3. 大小 ≤ `sendFileMaxBytes`（默认 30MB，飞书文件消息硬上限）
4. 文件名命中敏感模式（`.env`、`id_rsa`、`*.pem`、插件自己的 `feishu.json`/`send.json` 等）直接拒绝
5. 话题内发送时带上 `replyToMessageId`，文件留在同一话题
6. 成功回一条 `已发送 name（size）`，失败回结构化错误（不回显文件内容）

## 改动

| 文件 | 说明 |
|---|---|
| `src/feishu/send-file.ts` | 新增。纯函数：`isInsideRoot` / `isDeniedName` / `formatBytes` / `resolveSendable`，无 IO 副作用，便于单测 |
| `src/session/session-ops.ts` | 新增 `cmdSendFile`，装配进 `createSessionOpsApi` |
| `src/session/context.ts` | `SessionOpsApi` 加方法；deps 加 `sendFileMaxBytes?` |
| `src/session-commands.ts` | `dispatch` 加 `case "sendfile"` |
| `src/feishu/commands.ts` | 命令名、别名、话题白名单、`/help` 文案 |
| `src/config.ts` | `sendFileMaxBytes`（默认 30MB，夹取 1–30MB） |
| `src/index.ts` | 把 `config.sendFileMaxBytes` 传进 deps |
| `test/send-file.test.ts` | 17 个用例：前缀混淆、`..`、符号链接逃逸、敏感文件名、体积格式化 |

## 兼容性

- 纯增量：不配置 `sendFileMaxBytes` 时行为不变；不调用 `/sendfile` 时零影响
- `allowedRoots` 为空时**拒绝发送**（安全默认为关）
- 无新增依赖

## 测试

```text
npx tsc --noEmit                        # 通过
npx vitest run test/send-file.test.ts   # 17 passed
```

全量 `vitest run` 在 Windows 上有 32 个既有失败（`dirs` / `config` / `attachments` 等按 POSIX 路径写的断言）。已在未打补丁的 `main` 上复现同样的 19 个失败（`test/dirs.test.ts` + `test/config.test.ts`），与本 PR 无关。

## 后续可选

- 把 `/sendfile` 做成卡片按钮（会话列表卡上加「发文件」）
- 支持目录自动打包 zip 后发送
- `sendFileDeny` 允许用户自定义额外黑名单
