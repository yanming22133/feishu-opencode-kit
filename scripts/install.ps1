#Requires -Version 5.1
<#
  安装：把 feishu-send.py 放到 ~/.config/opencode/feishu/，
  写一份配置模板，并安装「登录时启动 opencode 服务」的启动项。

  用法: powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#>
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$configDir = Join-Path $env:USERPROFILE ".config\opencode"
$pluginsDir = Join-Path $configDir "plugins"
$feishuDir = Join-Path $configDir "feishu"

New-Item -ItemType Directory -Force -Path $pluginsDir, $feishuDir | Out-Null

# 1) 插件配置
$target = Join-Path $pluginsDir "feishu.json"
if (Test-Path $target) {
  Write-Host "跳过：已存在 $target"
} else {
  Copy-Item (Join-Path $root "examples\feishu.json") $target
  Write-Host "已写入模板：$target"
  Write-Host "  -> 把 appId / appSecret 换成你自己的（App Secret 点眼睛显示）"
}

# 2) 文件投递脚本
$sender = Join-Path $feishuDir "feishu-send.py"
Copy-Item (Join-Path $root "feishu-send.py") $sender -Force
Write-Host "已安装：$sender"

# 3) 登录自启（Windows 启动文件夹，无需管理员）
$opencodeCmd = (Get-Command opencode.cmd -ErrorAction SilentlyContinue).Source
if (-not $opencodeCmd) { $opencodeCmd = Join-Path $env:APPDATA "npm\opencode.cmd" }
if (-not (Test-Path $opencodeCmd)) {
  Write-Warning "没找到 opencode.cmd（$opencodeCmd）。跳过自启；装好 opencode 后重跑本脚本。"
} else {
  $startup = [Environment]::GetFolderPath("Startup")
  $vbs = Join-Path $startup "opencode-feishu.vbs"
  $body = @"
' 登录时静默启动 opencode 后台服务，让飞书长连接自动上线。
' 卸载：删除本文件即可。
Set sh = CreateObject("WScript.Shell")
sh.Run """$opencodeCmd"" service start", 0, False
"@
  Set-Content -Path $vbs -Value $body -Encoding ASCII
  Write-Host "已安装登录自启：$vbs"
}

Write-Host ""
Write-Host "下一步："
Write-Host "  1. 填好 $target 里的 appId/appSecret"
Write-Host "  2. opencode service restart"
Write-Host "  3. 飞书里私聊机器人发「你好」，然后运行："
Write-Host "     python `"$feishuDir\feishu-send.py`" --discover"
