#Requires -Version 5.1
<#
  发布前扫描：仓库里不该出现真实凭证、open_id、个人路径、组织名。
  用法: powershell -ExecutionPolicy Bypass -File scripts\scan-secrets.ps1
  退出码: 0 = 干净, 1 = 有命中
#>
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$patterns = @(
  @{ Name = "Feishu App ID";   Regex = 'cli_(?!x{8})[a-z0-9]{16}' },
  @{ Name = "open_id";         Regex = 'ou_(?!x{8})[a-f0-9]{16,}' },
  @{ Name = "chat_id";         Regex = 'oc_(?!x{8})[a-f0-9]{16,}' },
  @{ Name = "App Secret 明文"; Regex = '"(appSecret|app_secret)"\s*:\s*"(?!REPLACE|<|\$)[^"]{16,}"' },
  @{ Name = "Windows 用户目录"; Regex = '[A-Za-z]:\\Users\\[A-Za-z0-9._-]+' },
  @{ Name = "个人/组织名";      Regex = ('雁' + '鸣泽|用户\d+的组织') },
  @{ Name = "常见密钥串";       Regex = '(?i)\b(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16})\b' }
)

$skipExt = @(".png", ".jpg", ".jpeg", ".gif", ".ico", ".zip", ".gz", ".exe", ".dll", ".pyc")
$hits = New-Object System.Collections.Generic.List[string]

Get-ChildItem $root -Recurse -File | Where-Object {
  $_.FullName -notmatch '\\\.git\\' -and $_.Length -lt 2MB -and $skipExt -notcontains $_.Extension.ToLower()
} | ForEach-Object {
  $file = $_
  $lines = Get-Content $file.FullName -ErrorAction SilentlyContinue
  if (-not $lines) { return }
  for ($i = 0; $i -lt $lines.Count; $i++) {
    foreach ($p in $patterns) {
      if ($lines[$i] -match $p.Regex) {
        $rel = $file.FullName.Substring($root.Length).TrimStart('\')
        $hits.Add("${rel}:$($i + 1)  [$($p.Name)]")
      }
    }
  }
}

if ($hits.Count -eq 0) {
  Write-Host "OK: 未发现凭证 / 个人路径 / 组织名" -ForegroundColor Green
  exit 0
}

Write-Host "发现 $($hits.Count) 处可疑内容：" -ForegroundColor Red
$hits | Sort-Object -Unique | ForEach-Object { Write-Host "  $_" }
Write-Host ""
Write-Host "改完再跑一次；确认是误报可在本脚本里放宽对应正则。"
exit 1
