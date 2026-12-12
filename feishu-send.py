#!/usr/bin/env python3
"""把本地文件推送到飞书（机器人私聊/群聊）。

用法:
  python feishu-send.py <文件...> [--to ou_xxx|oc_xxx|email] [--text 说明]
  python feishu-send.py --check                 # 只校验 appId/appSecret
  python feishu-send.py --check --ping          # 校验并发一条文本到目标会话
  python feishu-send.py --discover              # 从插件日志里找 open_id/chat_id

配置:
  凭证   ~/.config/opencode/plugins/feishu.json   {"appId": "...", "appSecret": "..."}
  目标   ~/.config/opencode/feishu/send.json      {"receiveId": "ou_...", "receiveIdType": "open_id"}
  环境变量 FEISHU_APP_ID / FEISHU_APP_SECRET 可覆盖凭证。

无第三方依赖（urllib + 手写 multipart），Python 3.8+。
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = "https://open.feishu.cn/open-apis"
CONFIG_DIR = Path(os.environ.get("OPENCODE_CONFIG_DIR") or (Path.home() / ".config" / "opencode"))
PLUGIN_CFG = CONFIG_DIR / "plugins" / "feishu.json"
SEND_CFG = CONFIG_DIR / "feishu" / "send.json"
LOG_CANDIDATES = [
    CONFIG_DIR / "plugins" / "feishu.log",
    Path.home() / ".local" / "state" / "opencode" / "feishu-plugin.log",
]
FILE_LIMIT = 30 * 1024 * 1024
IMAGE_LIMIT = 10 * 1024 * 1024
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def die(msg: str, code: int = 1):
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        die(f"配置文件不是合法 JSON: {path} ({e})")
    return {}


def creds() -> tuple[str, str]:
    cfg = load_json(PLUGIN_CFG)
    app_id = os.environ.get("FEISHU_APP_ID") or str(cfg.get("appId") or "").strip()
    app_secret = os.environ.get("FEISHU_APP_SECRET") or str(cfg.get("appSecret") or "").strip()
    if not app_id or not app_secret:
        die(
            f"缺少凭证。请在 {PLUGIN_CFG} 写入 "
            '{"appId": "cli_xxx", "appSecret": "xxx", "logFile": true}'
        )
    return app_id, app_secret


def http(method: str, url: str, token: str | None = None, body: bytes | None = None,
         ctype: str | None = None, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, data=body, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if ctype:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        die(f"HTTP {e.code} {url} -> {raw[:400]}")
    except urllib.error.URLError as e:
        die(f"网络错误 {url} -> {e.reason}")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        die(f"返回不是 JSON: {raw[:300]}")
    return {}


def token() -> str:
    app_id, app_secret = creds()
    data = http(
        "POST",
        f"{BASE}/auth/v3/tenant_access_token/internal",
        body=json.dumps({"app_id": app_id, "app_secret": app_secret}).encode(),
        ctype="application/json; charset=utf-8",
    )
    if data.get("code") != 0:
        die(f"取 tenant_access_token 失败: {data}")
    return data["tenant_access_token"]


def multipart(fields: dict[str, str], filename: str, content: bytes) -> tuple[str, bytes]:
    boundary = "----feishuboundary" + uuid.uuid4().hex
    ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    safe_name = filename.replace('"', "_").replace("\r", "").replace("\n", "")
    out = bytearray()
    for k, v in fields.items():
        out += (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n"
        ).encode("utf-8")
    out += (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{safe_name}\"\r\n"
        f"Content-Type: {ctype}\r\n\r\n"
    ).encode("utf-8")
    out += content + b"\r\n"
    out += f"--{boundary}--\r\n".encode("utf-8")
    return f"multipart/form-data; boundary={boundary}", bytes(out)


def upload_file(tok: str, path: Path) -> str:
    size = path.stat().st_size
    if size > FILE_LIMIT:
        die(f"{path.name} 有 {size/1048576:.1f}MB，超过飞书文件消息 30MB 上限。先压缩或用 /send 的替代方案。")
    ctype, body = multipart(
        {"file_type": "stream", "file_name": path.name}, path.name, path.read_bytes()
    )
    data = http("POST", f"{BASE}/im/v1/files", tok, body, ctype, timeout=180)
    if data.get("code") != 0:
        die(f"上传文件失败: {data.get('msg')} ({data.get('code')})")
    return data["data"]["file_key"]


def upload_image(tok: str, path: Path) -> str:
    ctype, body = multipart({"image_type": "message"}, path.name, path.read_bytes())
    data = http("POST", f"{BASE}/im/v1/images", tok, body, ctype, timeout=180)
    if data.get("code") != 0:
        die(f"上传图片失败: {data.get('msg')} ({data.get('code')})")
    return data["data"]["image_key"]


def send_msg(tok: str, receive_id: str, kind: str, content: dict, id_type: str) -> dict:
    body = json.dumps(
        {"receive_id": receive_id, "msg_type": kind, "content": json.dumps(content, ensure_ascii=False)},
        ensure_ascii=False,
    ).encode()
    data = http("POST", f"{BASE}/im/v1/messages?receive_id_type={id_type}", tok, body,
                "application/json; charset=utf-8")
    if data.get("code") != 0:
        die(f"发送消息失败: {data.get('msg')} ({data.get('code')})")
    return data["data"]


def discover_id() -> tuple[str, str] | None:
    """从插件日志里找最近出现最多的 open_id / chat_id。"""
    seen: dict[str, int] = {}
    for p in LOG_CANDIDATES:
        if not p.exists():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")[-2_000_000:]
        except Exception:  # noqa: BLE001
            continue
        for m in re.findall(r"\bou_[A-Za-z0-9]{8,}\b", text):
            seen[m] = seen.get(m, 0) + 1
        for m in re.findall(r"\boc_[A-Za-z0-9]{8,}\b", text):
            seen[m] = seen.get(m, 0) + 1
    if not seen:
        return None
    best = max(seen, key=seen.get)
    return best, ("open_id" if best.startswith("ou_") else "chat_id")


def target() -> tuple[str, str]:
    cfg = load_json(SEND_CFG)
    rid = str(cfg.get("receiveId") or "").strip()
    if rid:
        return rid, str(cfg.get("receiveIdType") or ("open_id" if rid.startswith("ou_") else "chat_id"))
    found = discover_id()
    if not found:
        die(
            "不知道发给谁。先在飞书里给机器人发一条消息，然后运行 "
            "`python feishu-send.py --discover`，或直接指定 --to ou_xxx"
        )
    rid, id_type = found
    SEND_CFG.parent.mkdir(parents=True, exist_ok=True)
    SEND_CFG.write_text(
        json.dumps({"receiveId": rid, "receiveIdType": id_type}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return rid, id_type


def cmd_check(tok: str, ping: bool):
    rid, id_type = target()
    print(f"OK token_len={len(tok)} target={rid} type={id_type}")
    if ping:
        send_msg(tok, rid, "text", {"text": "自检通过：feishu-send 已就绪。"}, id_type)
        print("OK ping sent")


def main() -> int:
    ap = argparse.ArgumentParser(description="把本地文件发到飞书")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--to", help="ou_xxx / oc_xxx / email")
    ap.add_argument("--text", help="随文件先发一条说明")
    ap.add_argument("--check", action="store_true", help="只校验凭证和目标")
    ap.add_argument("--ping", action="store_true", help="配合 --check 发一条测试消息")
    ap.add_argument("--discover", action="store_true", help="从日志发现目标并写入配置")
    ap.add_argument("--as-file", action="store_true", help="图片也按文件发送，不压缩预览")
    args = ap.parse_args()

    if args.to:
        rid = args.to
        id_type = "open_id" if rid.startswith("ou_") else "chat_id" if rid.startswith("oc_") else "email"
    else:
        rid = id_type = None  # type: ignore[assignment]

    tok = token()

    if args.discover:
        found = discover_id()
        if not found:
            die("日志里没有 ou_/oc_ 开头的 ID。先在飞书给机器人发一条消息再试。")
        SEND_CFG.parent.mkdir(parents=True, exist_ok=True)
        SEND_CFG.write_text(
            json.dumps({"receiveId": found[0], "receiveIdType": found[1]}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"OK discovered {found[0]} ({found[1]}) -> {SEND_CFG}")
        return 0

    if args.check:
        cmd_check(tok, args.ping)
        return 0

    if not args.files:
        ap.print_help()
        return 2

    if not rid:
        rid, id_type = target()

    if args.text:
        send_msg(tok, rid, "text", {"text": args.text}, id_type)

    for raw in args.files:
        path = Path(raw).expanduser().resolve()
        if not path.exists():
            print(f"SKIP (not found): {path}", file=sys.stderr)
            continue
        if path.is_dir():
            print(f"SKIP (directory): {path}", file=sys.stderr)
            continue
        size = path.stat().st_size
        is_img = path.suffix.lower() in IMAGE_EXT and not args.as_file
        if is_img and size <= IMAGE_LIMIT:
            key = upload_image(tok, path)
            send_msg(tok, rid, "image", {"image_key": key}, id_type)
        else:
            key = upload_file(tok, path)
            send_msg(tok, rid, "file", {"file_key": key}, id_type)
        print(f"OK {path.name} ({size/1024:.0f} KB) -> {rid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
