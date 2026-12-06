#Requires -Version 7.0
<#
.SYNOPSIS
    Accept a change to master_requirements.md. Owner action only.

.DESCRIPTION
    This is the ONLY way to change the requirements file. `watch.ps1` reverts any
    edit that was not accepted here, whoever made it.

    Three things make it a real gate rather than a ceremony:

      1. It must run interactively. If stdin is not a terminal (redirected, piped,
         launched by an agent) it refuses and exits. The owner's rule is "unless I
         accept the change in a new PowerShell window", and a piped `Y` is not a
         window.

      2. It shows the DIFF, not a hash. Approving a change you have not read is
         not approval.

      3. It requires the word `ACCEPT` typed in full, and it checks the file did
         not change again between the diff being shown and the acceptance being
         recorded -- so a background editor cannot slip a second edit in between
         the two steps.

    On success it writes the current content to `refs/requirements/accepted`, so
    the watchdog immediately agrees with the file instead of reverting it.

.PARAMETER Message
    Optional one-line reason, recorded on the ref commit.
#>
[CmdletBinding()]
param(
    [string]$Message = ''
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

$repo   = 'D:\ep-audit-evidence\push\drone-mech'
$rel    = 'highspeed_edf/gripen_v20/gripen/master_requirements.md'
$target = Join-Path $repo ($rel -replace '/', '\')
$git    = 'D:\Git\cmd\git.exe'
$ref    = 'refs/requirements/accepted'

function Fail([string]$text) {
    Write-Host ""
    Write-Host "REFUSED: $text" -ForegroundColor Red
    exit 1
}

# 1. Must be an interactive terminal.
if ([Console]::IsInputRedirected) {
    Fail "this is not an interactive window (stdin is redirected). Open a new PowerShell window and run it there."
}

if (-not (Test-Path -LiteralPath $target)) {
    Fail "requirements file missing: $target"
}
if (-not (Test-Path -LiteralPath $git)) {
    Fail "git not found at $git"
}

$utf8 = [Text.UTF8Encoding]::new($false)
$newContent = [IO.File]::ReadAllText($target)
$newNorm = $newContent -replace "`r`n", "`n"
$newHash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash

# 2. Show the diff against the currently accepted revision.
$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$sha = & $git -C $repo rev-parse --verify --quiet $ref 2>$null
$hasRef = ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace($sha))
$ErrorActionPreference = $prevEap

$existing = $null
if ($hasRef) {
    $sha = $sha.Trim()
    # Read the blob as BYTES. `& git cat-file -p` + join silently drops the
    # trailing newline, which would show a phantom diff on every run.
    $tmpBlob = [IO.Path]::GetTempFileName()
    try {
        $psi = [Diagnostics.ProcessStartInfo]::new()
        $psi.FileName = $git
        foreach ($a in @('-C', $repo, 'cat-file', 'blob', $sha)) { $psi.ArgumentList.Add($a) }
        $psi.RedirectStandardOutput = $true
        $psi.UseShellExecute = $false
        $pr = [Diagnostics.Process]::Start($psi)
        $fs = [IO.File]::Create($tmpBlob)
        try { $pr.StandardOutput.BaseStream.CopyTo($fs) } finally { $fs.Dispose() }
        $pr.WaitForExit()
        if ($pr.ExitCode -eq 0) {
            $existing = [IO.File]::ReadAllText($tmpBlob, [Text.Encoding]::UTF8)
            $existing = $existing -replace "`r`n", "`n"
        }
    } finally {
        if (Test-Path -LiteralPath $tmpBlob) { Remove-Item -LiteralPath $tmpBlob -Force -ErrorAction SilentlyContinue }
    }
}

Write-Host ""
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host " REQUIREMENTS ACCEPTANCE" -ForegroundColor Cyan
Write-Host " file: $rel" -ForegroundColor Cyan
Write-Host " sha256: $newHash" -ForegroundColor Cyan
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host ""

if (-not $hasRef) {
    Write-Host "No accepted revision exists yet. This run sets the FIRST baseline." -ForegroundColor Yellow
    Write-Host ""
} elseif ($existing -eq $newNorm) {
    Write-Host "The file is identical to the accepted revision. Nothing to accept." -ForegroundColor Green
    Write-Host ""
    exit 0
} else {
    # Word-level diff by line, printed with +/- markers.
    $oldLines = $existing -split "`n"
    $newLines = $newNorm -split "`n"
    $diff = Compare-Object -ReferenceObject $oldLines -DifferenceObject $newLines `
                           -IncludeEqual:$false
    Write-Host "--- CHANGES ---" -ForegroundColor Yellow
    $added = @($diff | Where-Object { $_.SideIndicator -eq '=>' })
    $removed = @($diff | Where-Object { $_.SideIndicator -eq '<=' })
    foreach ($r in $removed) {
        $line = $r.InputObject
        if ([string]::IsNullOrWhiteSpace($line)) { continue }
        Write-Host ("- " + $line) -ForegroundColor Red
    }
    foreach ($a in $added) {
        $line = $a.InputObject
        if ([string]::IsNullOrWhiteSpace($line)) { continue }
        Write-Host ("+ " + $line) -ForegroundColor Green
    }
    Write-Host ""
    Write-Host ("{0} line(s) removed, {1} line(s) added" -f $removed.Count, $added.Count) -ForegroundColor Yellow
    Write-Host ""
}

Write-Host "Type ACCEPT (in capitals) to record this as the requirements of record." -ForegroundColor Cyan
Write-Host "Anything else cancels." -ForegroundColor Cyan
$answer = Read-Host 'Confirm'

if ($answer -cne 'ACCEPT') {
    Write-Host ""
    Write-Host "Cancelled. Nothing was accepted; the watchdog will revert any edits." -ForegroundColor Yellow
    exit 1
}

# 3. The file must not have changed while the diff was on screen.
$recheck = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
if ($recheck -ne $newHash) {
    Fail "the file changed while you were reading the diff. Nothing accepted; run it again."
}

# 4. Record the accepted revision.
#
# `git hash-object -w --stdin < file` is bash syntax and PowerShell refuses it
# ("The '<' operator is reserved for future use"), which meant this line could
# never run. Passing the path lets git read the file itself; --no-filters keeps
# the blob byte-identical to what was just diffed and hashed, instead of letting
# the CRLF clean filter rewrite what gets stored vs what was approved.
$blob = & $git -C $repo hash-object -w --no-filters -- $target 2>$null
if ($LASTEXITCODE -ne 0) { Fail "could not write the blob" }
$blob = ($blob | Select-Object -First 1)
if ([string]::IsNullOrWhiteSpace($blob)) { Fail "git hash-object returned nothing" }
$blob = $blob.Trim()

$msg = if ([string]::IsNullOrWhiteSpace($Message)) {
    'requirements: accept'
} else {
    "requirements: accept -- $Message"
}

$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
& $git -C $repo update-ref $ref $blob 2>$null
$rc = $LASTEXITCODE
$ErrorActionPreference = $prevEap
if ($rc -ne 0) { Fail "could not update $ref" }

Write-Host ""
Write-Host "ACCEPTED." -ForegroundColor Green
Write-Host "  ref:    $ref" -ForegroundColor Green
Write-Host "  blob:   $blob" -ForegroundColor Green
Write-Host "  sha256: $newHash" -ForegroundColor Green
Write-Host ""
Write-Host "Copy the statement below into your commit message so the history says why:" -ForegroundColor Cyan
Write-Host "  $msg" -ForegroundColor Cyan
Write-Host ""
exit 0
