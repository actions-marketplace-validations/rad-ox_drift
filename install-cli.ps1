<#
.SYNOPSIS
Downloads, OpenSSH-signature- and SHA-256-verifies, and installs the matching
DRIFT Free release package on 64-bit Windows when the skill was installed
standalone (e.g. via `npx skills add rad-ox/drift`).
#>
[CmdletBinding()]
param(
    [string]$Prefix,
    [string]$MavenRepo,
    [switch]$Hooks,
    [switch]$NoHooks,
    [switch]$UpdateCheck,
    [switch]$NoUpdateCheck,
    [switch]$NoMaven,
    [switch]$NoPath,
    [switch]$DryRun,
    [ValidateSet('', 'en', 'it')]
    [string]$Lang = '',
    [switch]$Force,
    [switch]$Help
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

if ($Help) {
    Write-Host @'
Usage: powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install-cli.ps1 [-Force] [install.ps1 options...]

Downloads, verifies (SHA256SUMS + OpenSSH signature), and installs the matching DRIFT release binary
and bridges for 64-bit Windows from GitHub Releases. Additional options
(-Prefix DIR, -NoMaven, -Hooks, -DryRun, ...) are forwarded to install.ps1 with -NoSkill.
'@
    exit 0
}

$defaultVersion = '0.16.2'
$repo = if ($env:DRIFT_GITHUB_REPO) { $env:DRIFT_GITHUB_REPO } else { 'rad-ox/drift' }
$localData = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { [IO.Path]::Combine([string]$HOME, 'AppData', 'Local') }
$targetPrefix = if ($Prefix) { [IO.Path]::GetFullPath($Prefix) } else { [IO.Path]::Combine($localData, 'Programs', 'drift') }
$targetExe = [IO.Path]::Combine($targetPrefix, 'bin', 'drift.exe')

if (-not $Force) {
    if ($Prefix) {
        if (Test-Path -LiteralPath $targetExe -PathType Leaf) {
            if ($env:DRIFT_INSTALL_TEST -eq '1') { Write-Host "drift $defaultVersion" } else { & $targetExe version }
            exit 0
        }
    } else {
        $existing = Get-Command drift.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($existing) {
            if ($env:DRIFT_INSTALL_TEST -eq '1') { Write-Host "drift $defaultVersion" } else { & $existing.Source version }
            exit 0
        }
        if (Test-Path -LiteralPath $targetExe -PathType Leaf) {
            if ($env:DRIFT_INSTALL_TEST -eq '1') { Write-Host "drift $defaultVersion" } else { & $targetExe version }
            exit 0
        }
    }
}

$ver = if ($env:DRIFT_VERSION) { $env:DRIFT_VERSION.Trim() } else { '' }
if (-not $ver) {
    foreach ($rel in @('VERSION', '..\..\..\VERSION', '..\..\VERSION')) {
        $cand = [IO.Path]::Combine($PSScriptRoot, $rel)
        if (Test-Path -LiteralPath $cand -PathType Leaf) {
            $ver = (Get-Content -LiteralPath $cand -TotalCount 1).Trim()
            break
        }
    }
    if (-not $ver) { $ver = $defaultVersion }
}

$pkg = "drift-$ver-windows-x64"
$base = if ($env:DRIFT_RELEASE_BASE_URL) { $env:DRIFT_RELEASE_BASE_URL.TrimEnd('/') } else { "https://github.com/$repo/releases/download/v$ver" }
$signersFile = ''
$hereBase = Split-Path -Leaf -Path $PSScriptRoot
$parentDir = Split-Path -Parent -Path $PSScriptRoot
$parentBase = if ($parentDir) { Split-Path -Leaf -Path $parentDir } else { '' }
$grandDir = if ($parentDir) { Split-Path -Parent -Path $parentDir } else { '' }
$grandBase = if ($grandDir) { Split-Path -Leaf -Path $grandDir } else { '' }
$localSigners = [IO.Path]::Combine($PSScriptRoot, 'RELEASE_SIGNERS')
$srcVmod = [IO.Path]::Combine($PSScriptRoot, '..', 'v.mod')
$srcMain = [IO.Path]::Combine($PSScriptRoot, '..', 'cmd', 'drift', 'main.v')
$skillMd = [IO.Path]::Combine($PSScriptRoot, '..', 'SKILL.md')
$distRoot = [IO.Path]::Combine($PSScriptRoot, '..', '..', '..')
$pkgVersion = [IO.Path]::Combine($distRoot, 'VERSION')
$pkgPolicy = [IO.Path]::Combine($distRoot, 'release', 'release-policy.json')
$twoUpVmod = [IO.Path]::Combine($PSScriptRoot, '..', '..', 'v.mod')
$twoUpMain = [IO.Path]::Combine($PSScriptRoot, '..', '..', 'cmd', 'drift', 'main.v')
$rootVersion = [IO.Path]::Combine($PSScriptRoot, 'VERSION')
$rootPolicy = [IO.Path]::Combine($PSScriptRoot, 'release', 'release-policy.json')
$rootSigners = [IO.Path]::Combine($PSScriptRoot, 'release', 'RELEASE_SIGNERS')
if (Test-Path -LiteralPath $localSigners -PathType Leaf) {
    $signersFile = $localSigners
} elseif ((Test-Path -LiteralPath $rootVersion -PathType Leaf) -and (Test-Path -LiteralPath $rootSigners -PathType Leaf) -and (Test-Path -LiteralPath $rootPolicy -PathType Leaf) -and (Select-String -LiteralPath $rootPolicy -Pattern '"repository"\s*:\s*"rad-ox/drift"' -Quiet)) {
    $signersFile = $rootSigners
} elseif (($hereBase -eq 'install') -and (Test-Path -LiteralPath $srcVmod -PathType Leaf) -and (Test-Path -LiteralPath $srcMain -PathType Leaf) -and (Select-String -LiteralPath $srcVmod -Pattern "^\s*name:\s*'drift'\s*$" -Quiet)) {
    $signersFile = [IO.Path]::Combine($PSScriptRoot, 'release', 'RELEASE_SIGNERS')
} elseif (($hereBase -eq 'scripts') -and ($parentBase -eq 'drift') -and (($grandBase -eq 'skill') -or ($grandBase -eq 'skills')) -and (Test-Path -LiteralPath $skillMd -PathType Leaf) -and (Select-String -LiteralPath $skillMd -Pattern '^name:\s*drift$' -Quiet) -and (Test-Path -LiteralPath $pkgVersion -PathType Leaf) -and ((Test-Path -LiteralPath ([IO.Path]::Combine($distRoot, 'install.sh')) -PathType Leaf) -or (Test-Path -LiteralPath ([IO.Path]::Combine($distRoot, 'install.ps1')) -PathType Leaf)) -and (Test-Path -LiteralPath $pkgPolicy -PathType Leaf) -and (Select-String -LiteralPath $pkgPolicy -Pattern '"repository"\s*:\s*"rad-ox/drift"' -Quiet)) {
    $signersFile = [IO.Path]::Combine($distRoot, 'release', 'RELEASE_SIGNERS')
} elseif ((Test-Path -LiteralPath $twoUpVmod -PathType Leaf) -and (Test-Path -LiteralPath $twoUpMain -PathType Leaf) -and (Select-String -LiteralPath $twoUpVmod -Pattern "^\s*name:\s*'drift'\s*$" -Quiet)) {
    $signersFile = [IO.Path]::Combine($PSScriptRoot, '..', '..', 'install', 'release', 'RELEASE_SIGNERS')
}
if ($signersFile) {
    if (-not ((Test-Path -LiteralPath $signersFile -PathType Leaf) -and (Select-String -LiteralPath $signersFile -Pattern '^[^#\s]+\s+ssh-' -Quiet))) {
        $signersFile = ''
    }
}

$tmpDir = [IO.Path]::Combine([IO.Path]::GetTempPath(), "drift-cli-dl-$([Guid]::NewGuid().ToString('N'))")
New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null

try {
    $zipPath = [IO.Path]::Combine($tmpDir, "$pkg.zip")
    $sumsPath = [IO.Path]::Combine($tmpDir, 'SHA256SUMS')
    if ($base.StartsWith('file://', [StringComparison]::OrdinalIgnoreCase)) {
        $srcDir = $base.Substring(7)
        Copy-Item -LiteralPath ([IO.Path]::Combine($srcDir, "$pkg.zip")) -Destination $zipPath -Force
        Copy-Item -LiteralPath ([IO.Path]::Combine($srcDir, 'SHA256SUMS')) -Destination $sumsPath -Force
    } elseif (Test-Path -LiteralPath $base -PathType Container) {
        Copy-Item -LiteralPath ([IO.Path]::Combine($base, "$pkg.zip")) -Destination $zipPath -Force
        Copy-Item -LiteralPath ([IO.Path]::Combine($base, 'SHA256SUMS')) -Destination $sumsPath -Force
    } else {
        Invoke-WebRequest -Uri "$base/$pkg.zip" -OutFile $zipPath -UseBasicParsing
        Invoke-WebRequest -Uri "$base/SHA256SUMS" -OutFile $sumsPath -UseBasicParsing
    }

    if ($env:DRIFT_ALLOW_UNVERIFIED_DOWNLOAD -eq '1') {
        [Console]::Error.WriteLine('drift: WARNING: bypassing OpenSSH signature verification (DRIFT_ALLOW_UNVERIFIED_DOWNLOAD=1)')
    } elseif ($signersFile) {
        $sshKeygen = Get-Command ssh-keygen -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $sshKeygen) {
            throw 'drift: ssh-keygen not found; cannot verify OpenSSH signature for SHA256SUMS'
        }
        $sigPath = [IO.Path]::Combine($tmpDir, 'SHA256SUMS.sig')
        try {
            if ($base.StartsWith('file://', [StringComparison]::OrdinalIgnoreCase)) {
                $srcDir = $base.Substring(7)
                Copy-Item -LiteralPath ([IO.Path]::Combine($srcDir, 'SHA256SUMS.sig')) -Destination $sigPath -Force
            } elseif (Test-Path -LiteralPath $base -PathType Container) {
                Copy-Item -LiteralPath ([IO.Path]::Combine($base, 'SHA256SUMS.sig')) -Destination $sigPath -Force
            } else {
                Invoke-WebRequest -Uri "$base/SHA256SUMS.sig" -OutFile $sigPath -UseBasicParsing
            }
        } catch {
            throw "drift: missing or unreadable OpenSSH signature SHA256SUMS.sig: $_"
        }
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $sshKeygen.Source
        $verifyArgs = @('-Y', 'verify', '-f', $signersFile, '-I', 'release@rad-ox.github.io', '-n', 'drift-release', '-s', $sigPath)
        if ($psi.PSObject.Properties['ArgumentList']) {
            foreach ($a in $verifyArgs) { [void]$psi.ArgumentList.Add($a) }
        } else {
            $psi.Arguments = ($verifyArgs | ForEach-Object { '"' + ($_ -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"' }) -join ' '
        }
        $psi.RedirectStandardInput = $true
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.UseShellExecute = $false
        $proc = [System.Diagnostics.Process]::Start($psi)
        $sumBytes = [IO.File]::ReadAllBytes($sumsPath)
        $proc.StandardInput.BaseStream.Write($sumBytes, 0, $sumBytes.Length)
        $proc.StandardInput.Close()
        $verifyOut = $proc.StandardOutput.ReadToEnd() + $proc.StandardError.ReadToEnd()
        $proc.WaitForExit()
        if ($proc.ExitCode -ne 0) {
            throw "drift: OpenSSH signature verification failed for SHA256SUMS: $verifyOut"
        }
    } else {
        throw 'drift: missing pinned OpenSSH signer trust root (RELEASE_SIGNERS); refusing unverified download (set DRIFT_ALLOW_UNVERIFIED_DOWNLOAD=1 to bypass)'
    }

    $pkgPattern = [regex]::Escape("$pkg.zip")
    $strictPattern = "^[0-9a-fA-F]{64}  $pkgPattern$"
    $loosePattern = "(^[^ `t]+(  | \*|[ `t])$pkgPattern$|^\\?SHA256[ `t]*\($pkgPattern\)[ `t]*=[ `t]*[^ `t)=]+$)"
    $rawSums = [IO.File]::ReadAllText($sumsPath)
    $sumLines = @($rawSums -split "`n" | ForEach-Object { if ($_.EndsWith("`r")) { $_.Substring(0, $_.Length - 1) } else { $_ } })
    $strictMatches = @($sumLines | Where-Object { $_ -cmatch $strictPattern })
    $looseMatches = @($sumLines | Where-Object { $_ -cmatch $loosePattern })
    if ($strictMatches.Count -ne 1 -or $looseMatches.Count -ne 1) {
        throw "drift: expected exactly 1 valid 64-hex SHA256SUMS entry for $pkg.zip, found $($strictMatches.Count) valid ($($looseMatches.Count) total)"
    }
    $expected = $strictMatches[0].Substring(0, 64).ToLowerInvariant()
    $actual = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($expected -ne $actual) {
        throw "drift: downloaded archive $pkg.zip failed SHA256SUMS verification"
    }

    Expand-Archive -LiteralPath $zipPath -DestinationPath $tmpDir -Force
    $fwd = @{ NoSkill = $true }
    foreach ($k in @('Prefix', 'MavenRepo', 'Hooks', 'NoHooks', 'UpdateCheck', 'NoUpdateCheck', 'NoMaven', 'NoPath', 'DryRun', 'Lang')) {
        if ($PSBoundParameters.ContainsKey($k)) {
            $fwd[$k] = $PSBoundParameters[$k]
        }
    }
    & ([IO.Path]::Combine($tmpDir, $pkg, 'install.ps1')) @fwd
} finally {
    if (Test-Path -LiteralPath $tmpDir) {
        Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
