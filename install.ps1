<#
.SYNOPSIS
  Install personal-finance-analysis skill to Antigravity, Claude Code, Codex, and/or ~/.agents/skills.
.EXAMPLE
  .\install.ps1
  .\install.ps1 -Target claude
#>
param(
    [ValidateSet("all", "antigravity", "claude", "codex", "agents")]
    [string]$Target = "all"
)

$ErrorActionPreference = "Stop"
$SkillName = "personal-finance-analysis"
$SourceDir = Join-Path $PSScriptRoot "skills\$SkillName"

if (-not (Test-Path (Join-Path $SourceDir "SKILL.md"))) {
    throw "Skill source not found at: $SourceDir"
}

$Map = @{
    antigravity = Join-Path $HOME ".gemini\config\skills\$SkillName"
    claude      = Join-Path $HOME ".claude\skills\$SkillName"
    codex       = Join-Path $HOME ".codex\skills\$SkillName"
    agents      = Join-Path $HOME ".agents\skills\$SkillName"
}

$Targets = if ($Target -eq "all") { @("antigravity", "claude", "codex", "agents") } else { @($Target) }

foreach ($t in $Targets) {
    $dst = $Map[$t]
    if (Test-Path $dst) {
        Remove-Item -Recurse -Force $dst
    }
    New-Item -ItemType Directory -Force -Path (Split-Path $dst -Parent) | Out-Null
    Copy-Item -Recurse -Force -Path $SourceDir -Destination $dst
    Write-Host "[OK] Installed to $t -> $dst" -ForegroundColor Green
}

Write-Host "`nDone! Remember to install Python dependencies: pip install -r requirements.txt"
