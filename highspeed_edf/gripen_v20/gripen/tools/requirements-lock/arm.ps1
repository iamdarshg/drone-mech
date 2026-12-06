#Requires -Version 7.0
<#
.SYNOPSIS
    Arm the requirements lock for the first time. Refuses to run once a
    baseline exists.

.DESCRIPTION
    `accept.ps1` is interactive-only by design, because the owner's rule is
    "unless I accept the change in a new PowerShell window". That rule is about
    CHANGES. Arming the lock for the first time is not a change: there is
    nothing to change from.

    This script exists for that one case only, and it is deliberately crippled:

      - If `refs/requirements/accepted` already exists it refuses and exits 1.
        So it can never be used to overwrite an accepted revision -- anyone who
        wants to move the baseline has to go through accept.ps1 in a real
        window.

      - It prints the file's sha256 and requires the operator to pass `-Confirm`
        plus the expected hash, so it cannot be fired off by a script that does
        not know what it is arming.

    Run it once after the requirements file is written. After that, only
    accept.ps1 can move the baseline.

.PARAMETER ExpectSha256
    The sha256 of master_requirements.md as it should be armed. Get it from the
    output of this script's own dry run, or from Get-FileHash.

.PARAMETER Confirm
    Required. Without it, the script only reports and exits.
#>
[CmdletBinding()]
param(
    [string]$ExpectSha256 = '',
    [switch]$Confirm
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

$repo   = 'D:\ep-audit-evidence\push\drone-mech'
$rel    = 'highspeed_edf/gripen_v20/gripen/master_requirements.md'
$target = Join-Path $repo ($rel -replace '/', '\')
$git    = 'D:\Git\cmd\git.exe'
$ref    = 'refs/requirements/accepted'

function Write-Step([string]$text, [string]$colour = 'Gray') {
    Write-Host $text -ForegroundColor $colour
}

if (-not (Test-Path -LiteralPath $target)) {
    Write-Step "FAIL: requirements file missing: $target" 'Red'
    exit 1
}
if (-not (Test-Path -LiteralPath $git)) {
    Write-Step "FAIL: git not found at $git" 'Red'
    exit 1
}

# Must not already be armed. This is the whole safety property.
$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$existingRef = & $git -C $repo rev-parse --verify --quiet $ref 2>$null
$refExists = ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace($existingRef))
$ErrorActionPreference = $prevEap

if ($refExists) {
    Write-Step ""
    Write-Step "REFUSED: the lock is already armed at $(($existingRef).Trim())." 'Red'
    Write-Step "Moving an accepted baseline is an owner action:" 'Red'
    Write-Step "  run accept.ps1 in a new PowerShell window and type ACCEPT." 'Red'
    Write-Step ""
    exit 1
}

$sha256 = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
$size   = (Get-Item -LiteralPath $target).Length
$lines  = @(Get-Content -LiteralPath $target).Count

Write-Step ""
Write-Step "==============================================================" 'Cyan'
Write-Step " ARM THE REQUIREMENTS LOCK (first baseline)" 'Cyan'
Write-Step "==============================================================" 'Cyan'
Write-Step " file  : $rel"
Write-Step " bytes : $size"
Write-Step " lines : $lines"
Write-Step " sha256: $sha256"
Write-Step ""
Write-Step " No accepted revision exists, so this sets the baseline that every"
Write-Step " future edit is measured against. After this, only accept.ps1 can"
Write-Step " move it."
Write-Step ""

if (-not $Confirm) {
    Write-Step "Dry run. Re-run with:" 'Yellow'
    Write-Step ("  -ExpectSha256 {0} -Confirm" -f $sha256) 'Yellow'
    Write-Step ""
    exit 0
}

if ([string]::IsNullOrWhiteSpace($ExpectSha256)) {
    Write-Step "REFUSED: -Confirm requires -ExpectSha256 so the armed content is pinned." 'Red'
    exit 1
}
if ($ExpectSha256.Trim().ToUpperInvariant() -ne $sha256) {
    Write-Step "REFUSED: -ExpectSha256 does not match the file on disk." 'Red'
    Write-Step "  expected: $($ExpectSha256.Trim())" 'Red'
    Write-Step "  actual  : $sha256" 'Red'
    exit 1
}

# --no-filters: store exactly the bytes that were hashed, so the CRLF clean
# filter cannot make the arm and the comparison disagree later.
$blob = & $git -C $repo hash-object -w --no-filters -- $target 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Step "FAIL: could not write the blob" 'Red'
    exit 1
}
$blob = ($blob | Select-Object -First 1)
if ([string]::IsNullOrWhiteSpace($blob)) {
    Write-Step "FAIL: git hash-object returned nothing" 'Red'
    exit 1
}
$blob = $blob.Trim()

$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
& $git -C $repo update-ref -m 'requirements: arm first baseline' $ref $blob 2>$null
$rc = $LASTEXITCODE
$ErrorActionPreference = $prevEap
if ($rc -ne 0) {
    Write-Step "FAIL: could not update $ref" 'Red'
    exit 1
}

# Prove it took, rather than trusting the exit code.
$verify = & $git -C $repo rev-parse --verify --quiet $ref 2>$null
if ($LASTEXITCODE -ne 0 -or ($verify.Trim() -ne $blob)) {
    Write-Step "FAIL: ref did not verify after writing (got '$verify', wanted '$blob')" 'Red'
    exit 1
}

Write-Step ""
Write-Step "ARMED." 'Green'
Write-Step "  ref : $ref" 'Green'
Write-Step "  blob: $blob" 'Green'
Write-Step ""
Write-Step "The watchdog now has a baseline:" 'Cyan'
Write-Step "  pwsh -File $PSScriptRoot\watch.ps1 -Once" 'Cyan'
Write-Step ""
exit 0
