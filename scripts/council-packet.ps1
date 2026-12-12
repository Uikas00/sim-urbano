<#
.SYNOPSIS
    Gera council-packet.md em UTF-8 sem BOM contendo STATE.md, docs/ARCHITECTURE.md e git diff desde a tag council-sync.
#>
[CmdletBinding()]
param(
    [string]$OutputFile = "council-packet.md",
    [string]$SyncTag = "council-sync"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (git rev-parse --show-toplevel).Trim()
if (-not $RepoRoot) {
    throw "Diretorio atual nao pertence a um repositorio Git."
}

Push-Location $RepoRoot
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8

    $sb = [System.Text.StringBuilder]::new()
    $timestamp = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ssK")
    $branch = (git rev-parse --abbrev-ref HEAD).Trim()
    $headSha = (git rev-parse --short HEAD).Trim()

    [void]$sb.AppendLine("# Council Context Packet")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("- **Gerado em:** $timestamp")
    [void]$sb.AppendLine("- **Branch:** $branch")
    [void]$sb.AppendLine("- **HEAD:** $headSha")
    [void]$sb.AppendLine("- **Sync Tag:** $SyncTag")
    [void]$sb.AppendLine("")

    if (Test-Path "STATE.md") {
        [void]$sb.AppendLine("---")
        [void]$sb.AppendLine("## STATE.md")
        [void]$sb.AppendLine("")
        [void]$sb.AppendLine((Get-Content -Path "STATE.md" -Raw -Encoding UTF8).TrimEnd())
        [void]$sb.AppendLine("")
    }

    if (Test-Path "docs/ARCHITECTURE.md") {
        [void]$sb.AppendLine("---")
        [void]$sb.AppendLine("## docs/ARCHITECTURE.md")
        [void]$sb.AppendLine("")
        [void]$sb.AppendLine((Get-Content -Path "docs/ARCHITECTURE.md" -Raw -Encoding UTF8).TrimEnd())
        [void]$sb.AppendLine("")
    }

    if (Test-Path "docs/DECISIONS.md") {
        [void]$sb.AppendLine("---")
        [void]$sb.AppendLine("## docs/DECISIONS.md")
        [void]$sb.AppendLine("")
        [void]$sb.AppendLine((Get-Content -Path "docs/DECISIONS.md" -Raw -Encoding UTF8).TrimEnd())
        [void]$sb.AppendLine("")
    }

    [void]$sb.AppendLine("---")
    [void]$sb.AppendLine("## Git Status")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine('```text')
    $statusOut = git status --short
    if ($statusOut) {
        [void]$sb.AppendLine(($statusOut -join "`n"))
    } else {
        [void]$sb.AppendLine("(working tree clean)")
    }
    [void]$sb.AppendLine('```')
    [void]$sb.AppendLine("")

    [void]$sb.AppendLine("---")
    [void]$sb.AppendLine("## Git Diff (from $SyncTag)")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine('```diff')
    $tagExists = git tag -l $SyncTag
    if ($tagExists) {
        $diffOut = git diff $SyncTag
        if ($diffOut) {
            [void]$sb.AppendLine(($diffOut -join "`n"))
        } else {
            [void]$sb.AppendLine("# Sem diferencas desde $SyncTag")
        }
    } else {
        [void]$sb.AppendLine("# Tag '$SyncTag' ainda nao existe no repositorio.")
    }
    [void]$sb.AppendLine('```')

    $outPath = Join-Path $RepoRoot $OutputFile
    $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllText($outPath, $sb.ToString(), $utf8NoBom)

    Write-Host "Pacote gerado com sucesso (UTF-8 sem BOM): $outPath"
}
finally {
    Pop-Location
}
