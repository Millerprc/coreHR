# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

<#
.SYNOPSIS
  查看本仓库 GitHub Actions 的 CI 结果，并可在需要时等待跑完。

.DESCRIPTION
  这个脚本刻意不使用 `gh run view --jq`。原因：PowerShell 5.1 会对原生命令的参数
  再解析一次，`--jq` 表达式里如果出现双引号，整个参数会被拆成多段，gh 于是报
  “accepts at most 1 arg(s), received 3”。同一个坑还有：给 `--json a,b` 传参时
  逗号会被 PowerShell 当成数组分隔符。

  这里的做法：只用 `gh api` 取 JSON，再用 ConvertFrom-Json 解析，全程不出现
  需要转义的双引号；同时把控制台输出编码设为 UTF8，保证中文 job 名不乱码。

.PARAMETER Repo
  仓库标识，默认 Millerprc/coreHR。

.PARAMETER Run
  指定要查看的运行 ID。省略时按 -Sha 或 -Branch 找最新一次。

.PARAMETER Sha
  指定提交 SHA，只看该提交触发的运行。

.PARAMETER Branch
  分支名，默认 main。

.PARAMETER Wait
  等待运行跑完再输出。

.PARAMETER TimeoutMinutes
  配合 -Wait 使用的最长等待分钟数，默认 20。

.PARAMETER LogLines
  有 job 失败时，从失败日志里最多打印多少行关键行，默认 25。

.EXAMPLE
  ./scripts/check-ci.ps1
  查看 main 分支最近一次 CI。

.EXAMPLE
  ./scripts/check-ci.ps1 -Sha 11be7a5
  查看某个提交触发的 CI。

.EXAMPLE
  ./scripts/check-ci.ps1 -Wait -TimeoutMinutes 20
  等最近一次 CI 跑完再输出结果。
#>
param(
    [string]$Repo = "Millerprc/coreHR",
    [string]$Run,
    [string]$Sha,
    [string]$Branch = "main",
    [switch]$Wait,
    [int]$TimeoutMinutes = 20,
    [int]$LogLines = 25
)

$ErrorActionPreference = "Stop"

# gh 输出的是 UTF-8；不显式指定时，Windows 中文版会用 GBK 解码，中文 job 名会乱码。
[Console]::OutputEncoding = [Text.Encoding]::UTF8

function Get-GhJson {
    param([Parameter(Mandatory = $true)][string]$Endpoint)
    $raw = & gh api $Endpoint
    if ($LASTEXITCODE -ne 0) {
        throw "gh api $Endpoint 失败（退出码 $LASTEXITCODE）"
    }
    return ($raw -join "`n") | ConvertFrom-Json
}

function Resolve-RunId {
    if ($Run) { return $Run }
    if ($Sha) {
        # head_sha 过滤要求完整 40 位；先把短号解析成完整 SHA
        $fullSha = (Get-GhJson "repos/$Repo/commits/$Sha").sha
        $runs = Get-GhJson "repos/$Repo/actions/runs?head_sha=$fullSha"
        if ($runs.total_count -lt 1) { throw "提交 $fullSha 没有触发任何 CI 运行" }
        return $runs.workflow_runs[0].id
    }
    $runs = Get-GhJson "repos/$Repo/actions/runs?branch=$Branch"
    if ($runs.total_count -lt 1) { throw "分支 $Branch 上没有 CI 运行记录" }
    return $runs.workflow_runs[0].id
}

function Get-Run {
    param([Parameter(Mandatory = $true)][string]$Id)
    return Get-GhJson "repos/$Repo/actions/runs/$Id"
}

$runId = Resolve-RunId
$deadline = (Get-Date).AddMinutes($TimeoutMinutes)

if ($Wait) {
    Write-Host "等待运行 $runId 跑完（最长 $TimeoutMinutes 分钟）..."
    while ($true) {
        $runInfo = Get-Run -Id $runId
        if ($runInfo.status -eq "completed") { break }
        if ((Get-Date) -gt $deadline) {
            Write-Warning "等待超时：运行仍是 $($runInfo.status)，先输出当前状态。"
            break
        }
        Start-Sleep -Seconds 20
    }
}

# 注意：这里不能写成 `$run`。PowerShell 变量不区分大小写，而本脚本已声明 [string]$Run 参数，
# `$run` 就是那个参数的同一个变量——把对象赋进去会被强制转成字符串，属性就全读不到了。
$runInfo = Get-Run -Id $runId
Write-Host ""
Write-Host "运行   : $runId"
Write-Host "标题   : $($runInfo.head_commit.message -split "`n" | Select-Object -First 1)"
Write-Host "提交   : $($runInfo.head_sha)"
Write-Host "状态   : $($runInfo.status) / $($runInfo.conclusion)"
Write-Host "链接   : $($runInfo.html_url)"
Write-Host ""

$jobs = (Get-GhJson "repos/$Repo/actions/runs/$runId/jobs").jobs
if (-not $jobs) {
    Write-Host "（该运行没有 job 记录）"
    return
}

$failed = @()
foreach ($job in $jobs) {
    # PowerShell 5.1 没有 ?? 运算符，这里用兼容写法
    $state = if ($job.conclusion) { $job.conclusion } else { $job.status }
    $line = "  {0,-34} -> {1}" -f $job.name, $state
    Write-Host $line
    if ($job.conclusion -eq "failure") { $failed += $job }
}

if ($failed.Count -eq 0) {
    Write-Host ""
    Write-Host "全部 job 通过。"
    return
}

Write-Host ""
Write-Host "失败 job：$($failed.Count) 个。以下为失败日志中的关键行："
Write-Host ""

# GitHub 的 steps 数组在列表接口里经常缺失真正失败的那一步，所以直接读失败日志。
$logText = & gh run view $runId --repo $Repo --log-failed 2>&1 | Out-String
$keyLines = $logText -split "`r?`n" | Where-Object {
    $_ -and $_ -match '(FAIL|✗|违规|未通过|Error|error:|Exception|failed|✘|AssertionError)'
} | ForEach-Object {
    # 去掉 "job 步骤 ISO时间戳 " 前缀，只留可读内容（时间戳后是空格，不是制表符）
    $_ -replace '^[^\t]*\t[^\t]*\t\d{4}-\d{2}-\d{2}T\S*\s+', ''
} | Where-Object { $_ -and $_.Trim() }
if ($keyLines.Count -eq 0) {
    Write-Host "（失败日志里没有匹配到关键行，可用 gh run view $runId --repo $Repo --log-failed 查看全文）"
} else {
    $keyLines | Select-Object -First $LogLines | ForEach-Object { Write-Host "  $_" }
    if ($keyLines.Count -gt $LogLines) {
        Write-Host "  …… 另有 $($keyLines.Count - $LogLines) 行"
    }
}
