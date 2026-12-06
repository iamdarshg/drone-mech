#Requires -Version 7.0
<#
.SYNOPSIS
    Requirements lock for the Gripen EDF programme.

.DESCRIPTION
    `master_requirements.md` is the owner's requirements of record. This is the
    device that makes "locked" true rather than a word in a heading.

    MECHANISM. The last accepted content is committed to git on a dedicated
    branch-agnostic ref by `accept.ps1`. This script, run on a timer, compares
    the working-tree file against that accepted blob:

        identical               -> nothing to do
        differs, no accept mark -> REVERT the file from the accepted blob

    Two deliberate imperfections, because both are safer than the alternative:

      1. Revert, not refuse. A refusal can be ignored by whoever is mid-edit.
         Reverting means the file is always the accepted one, and the edit is
         simply gone. The editor's own tool call will have "succeeded", which is
         correct: what it wrote was not durable.

      2. Revert to the accepted BLOB, never to the git HEAD copy. If a routine
         commit sweeps the modified file into HEAD, HEAD is now the tampered
         version. Reading from the ref means the tamper never becomes the
         baseline.

    If the ref is missing, this script does NOT invent a baseline -- it reports
    the lock as UNARMED and exits 2. A watchdog with no reference is decoration.

.PARAMETER Once
    Check once and exit. Without this the script loops.

.PARAMETER IntervalSeconds
    Poll period when looping. Default 60.

.PARAMETER Quiet
    Only report state changes, not every check.
#>
[CmdletBinding()]
param(
    [switch]$Once,
    [int]$IntervalSeconds = 60,
    [switch]$Quiet
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

$repo   = 'D:\ep-audit-evidence\push\drone-mech'
$rel    = 'highspeed_edf/gripen_v20/gripen/master_requirements.md'
$target = Join-Path $repo ($rel -replace '/', '\')
$git    = 'D:\Git\cmd\git.exe'
$ref    = 'refs/requirements/accepted'

function Write-State([string]$text, [string]$colour = 'Gray') {
    Write-Host ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $text) -ForegroundColor $colour
}

if (-not (Test-Path -LiteralPath $git)) {
    Write-State "git not found at $git -- the lock cannot run" 'Red'
    exit 3
}
if (-not (Test-Path -LiteralPath $target)) {
    Write-State "requirements file missing: $target" 'Red'
    exit 3
}

function Get-AcceptedBlob {
    # Returns the accepted content, or $null if the ref is unset.
    #
    # WHY NOT `& git cat-file -p $sha` AND JOIN: PowerShell splits native output
    # on newlines and re-joining DROPS the trailing newline (measured: a 10,465
    # byte blob came back as 10,396 characters). A watchdog built on that
    # comparison reverts a perfectly good file and, worse, writes the shortened
    # version back -- it corrupts the very thing it protects. The blob must be
    # read as BYTES, which means redirecting the child's stdout to a file
    # instead of letting PowerShell decode it.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $tmp = [IO.Path]::GetTempFileName()
    try {
        $sha = & $git -C $repo rev-parse --verify --quiet $ref 2>$null
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($sha)) { return $null }
        $sha = $sha.Trim()

        $psi = [Diagnostics.ProcessStartInfo]::new()
        $psi.FileName = $git
        foreach ($a in @('-C', $repo, 'cat-file', 'blob', $sha)) { $psi.ArgumentList.Add($a) }
        $psi.RedirectStandardOutput = $true
        $psi.UseShellExecute = $false
        $p = [Diagnostics.Process]::Start($psi)
        $fs = [IO.File]::Create($tmp)
        try { $p.StandardOutput.BaseStream.CopyTo($fs) } finally { $fs.Dispose() }
        $p.WaitForExit()
        if ($p.ExitCode -ne 0) { return $null }

        return [IO.File]::ReadAllText($tmp, [Text.Encoding]::UTF8)
    } finally {
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
        $ErrorActionPreference = $prev
    }
}

function Get-AcceptedSha {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $sha = & $git -C $repo rev-parse --verify --quiet $ref 2>$null
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($sha)) { return $null }
        return $sha.Trim()
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Get-WorkingContent {
    return [IO.File]::ReadAllText($target)
}

$lastState = $null

function Invoke-Check {
    $accepted = Get-AcceptedBlob
    if ($null -eq $accepted) {
        Write-State 'LOCK UNARMED -- no accepted revision exists; run accept.ps1 first' 'Red'
        return 'unarmed'
    }

    $working = Get-WorkingContent
    # Normalise line endings on both sides: the file is content, not bytes.
    $a = ($accepted -replace "`r`n", "`n")
    $w = ($working  -replace "`r`n", "`n")

    if ($a -eq $w) {
        return 'locked'
    }

    # Differs. Revert immediately. Write in binary-safe UTF-8 without BOM.
    $utf8 = [Text.UTF8Encoding]::new($false)
    [IO.File]::WriteAllText($target, $a, $utf8)
    $sha = Get-AcceptedSha
    $note = if ($sha) { $sha.Substring(0, 12) } else { 'unknown' }
    Write-State "REVERTED unaccepted change to master_requirements.md (restored accepted $note)" 'Yellow'
    return 'reverted'
}

if ($Once) {
    $r = Invoke-Check
    switch ($r) {
        'locked'   { Write-State 'requirements are unchanged' 'Green'; exit 0 }
        'reverted' { exit 1 }
        'unarmed'  { exit 2 }
    }
}

Write-State "requirements watchdog started (every ${IntervalSeconds}s); file = $rel" 'Cyan'
while ($true) {
    try {
        $r = Invoke-Check
        if (-not $Quiet -or $r -ne $lastState) {
            switch ($r) {
                'locked'   { if (-not $Quiet) { Write-State 'requirements unchanged (locked)' 'DarkGray' } }
                'reverted' { }
                'unarmed'  { }
            }
        }
        $lastState = $r
    } catch {
        Write-State ("check failed: " + $_.Exception.Message) 'Red'
    }
    Start-Sleep -Seconds $IntervalSeconds
}
