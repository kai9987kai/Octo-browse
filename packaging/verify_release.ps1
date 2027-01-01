param(
    [string]$Version = "",
    [string]$Python = "",
    [switch]$SkipSmokeTests,
    [switch]$VersionedReports,
    [switch]$BuildInstaller
)

# Validate both frozen application formats and the installer, then emit
# deterministic checksums and a machine-readable release manifest.

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "build_common.ps1")

$Python = Resolve-OctoPython -Root $root -Python $Python
$Version = Get-OctoVersion -Root $root -Python $Python -RequestedVersion $Version
$architecture = Assert-OctoX64Python -Python $Python
$releaseDir = Join-Path $root "release"
$onedirRoot = Join-Path $root "dist\OctoBrowse"
$onedirExe = Join-Path $onedirRoot "OctoBrowse.exe"
$portableExe = Join-Path $releaseDir "OctoBrowse-$Version.exe"
$installerExe = Join-Path $releaseDir "OctoBrowse-$Version-Setup.exe"

$onedirItem = Assert-OctoExecutableMetadata -Path $onedirExe -Version $Version
$portableItem = Assert-OctoExecutableMetadata -Path $portableExe -Version $Version
if (-not $BuildInstaller -and -not (Test-Path -LiteralPath $installerExe -PathType Leaf)) {
    throw "Installer not found: $installerExe"
}

$parity = & $Python (Join-Path $PSScriptRoot "verify_frozen.py") $onedirExe $portableExe
if ($LASTEXITCODE -ne 0) {
    throw "Frozen application code or assets differ from the source tree."
}
$parity = $parity | ConvertFrom-Json
Write-Host "Both builds match $($parity.python_sources) application sources and $($parity.assets) assets."
$runtime = $parity.runtime_comparison
Write-Host "Compared $($runtime.internal_files) runtime files and $($runtime.embedded_entries) embedded entries."

foreach ($requiredName in @("QtWebEngineProcess.exe", "qtwebengine_resources.pak", "icudtl.dat", "qt.conf")) {
    if (-not (Get-ChildItem -LiteralPath $onedirRoot -Recurse -File -Filter $requiredName | Select-Object -First 1)) {
        throw "Required QtWebEngine runtime file is missing: $requiredName"
    }
}
foreach ($excludedName in @("cv2", "numpy", "pocketsphinx", "pocketsphinx-data")) {
    if (Get-ChildItem -LiteralPath $onedirRoot -Recurse -Force |
        Where-Object { $_.Name -eq $excludedName } |
        Select-Object -First 1) {
        throw "Excluded release payload '$excludedName' is still present."
    }
}
$sampleManifest = Get-ChildItem -LiteralPath $onedirRoot -Recurse -File -Filter "manifest.json" |
    Where-Object { $_.FullName -like "*examples\mv3_hello\manifest.json" } |
    Select-Object -First 1
if (-not $sampleManifest) {
    throw "Onedir payload is missing the bundled MV3 inspector sample."
}
if (Get-ChildItem -LiteralPath $onedirRoot -Recurse -File |
    Where-Object { $_.Name -match '\.debug\.' } |
    Select-Object -First 1) {
    throw "Duplicate Qt debug resource packs are still present."
}

$archiveListing = & $Python -m PyInstaller.utils.cliutils.archive_viewer -r -b $onedirExe 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Could not inspect the frozen Python archive (exit $LASTEXITCODE)."
}
$portableListing = & $Python -m PyInstaller.utils.cliutils.archive_viewer -r -b $portableExe 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Could not inspect the standalone executable archive (exit $LASTEXITCODE)."
}
if (($portableListing -join "`n") -match '(?i)\.debug\.(pak|bin)') {
    throw "Standalone executable still contains duplicate Qt debug resource packs."
}
if (($portableListing -join "`n") -match '(?i)pocketsphinx-data') {
    throw "Standalone executable still contains unused PocketSphinx model data."
}
foreach ($module in @(
    "examples.field_reports",
    "octobrowse.ai_context",
    "octobrowse.blockstats",
    "octobrowse.board_export",
    "octobrowse.board_review",
    "octobrowse.boards",
    "octobrowse.commands",
    "octobrowse.cortex.inference",
    "octobrowse.cortex.ranking",
    "octobrowse.cortex.storage",
    "octobrowse.evidence",
    "octobrowse.extensions",
    "octobrowse.filtering",
    "octobrowse.frecency",
    "octobrowse.library_index",
    "octobrowse.local_summary",
    "octobrowse.offline_reader",
    "octobrowse.optional_deps",
    "octobrowse.page_archive",
    "octobrowse.page_changes",
    "octobrowse.passages",
    "octobrowse.protected_backup",
    "octobrowse.public_suffix",
    "octobrowse.quote_anchor",
    "octobrowse.readability",
    "octobrowse.reader",
    "octobrowse.research",
    "octobrowse.research_archive",
    "octobrowse.saved_pages",
    "octobrowse.session",
    "octobrowse.snapshots",
    "octobrowse.tab_order",
    "octobrowse.temporary",
    "octobrowse.trail_changes",
    "octobrowse.trail_lesson",
    "octobrowse.trail_pack",
    "octobrowse.trail_transfer",
    "octobrowse.trail_wording",
    "octobrowse.trails",
    "octobrowse.urls",
    "octobrowse.version",
    "octobrowse.workspace_review",
    "octobrowse.workspaces",
    "octobrowse_ui.backups",
    "octobrowse_ui.board_cards",
    "octobrowse_ui.board_dialogs",
    "octobrowse_ui.board_marks",
    "octobrowse_ui.board_review",
    "octobrowse_ui.boards",
    "octobrowse_ui.chrome",
    "octobrowse_ui.commands",
    "octobrowse_ui.cortex.clip",
    "octobrowse_ui.cortex.demo",
    "octobrowse_ui.cortex.lab",
    "octobrowse_ui.dashboard",
    "octobrowse_ui.demo",
    "octobrowse_ui.find",
    "octobrowse_ui.highlights",
    "octobrowse_ui.icons",
    "octobrowse_ui.library",
    "octobrowse_ui.link_split",
    "octobrowse_ui.linked_scroll",
    "octobrowse_ui.pane_compare",
    "octobrowse_ui.quote_history",
    "octobrowse_ui.reader",
    "octobrowse_ui.reader_dialogs",
    "octobrowse_ui.reader_export",
    "octobrowse_ui.reader_script",
    "octobrowse_ui.research_backup",
    "octobrowse_ui.saved",
    "octobrowse_ui.split",
    "octobrowse_ui.tab_moves",
    "octobrowse_ui.tab_organizer",
    "octobrowse_ui.tab_search",
    "octobrowse_ui.tabs",
    "octobrowse_ui.temporary",
    "octobrowse_ui.trail_demo",
    "octobrowse_ui.trail_exchange",
    "octobrowse_ui.trail_restore",
    "octobrowse_ui.trail_review",
    "octobrowse_ui.trail_rows",
    "octobrowse_ui.trail_select",
    "octobrowse_ui.trail_tools",
    "octobrowse_ui.trail_view",
    "octobrowse_ui.verification",
    "octobrowse_ui.widgets",
    "octobrowse_ui.workspaces"
)) {
    if (($archiveListing -join "`n") -notmatch [regex]::Escape($module)) {
        throw "Frozen archive is missing application module: $module"
    }
    if (($portableListing -join "`n") -notmatch [regex]::Escape($module)) {
        throw "Standalone archive is missing application module: $module"
    }
}
if (($portableListing -join "`n") -notmatch 'examples[/\\]mv3_hello[/\\]manifest\.json') {
    throw "Standalone payload is missing the bundled MV3 inspector sample."
}

foreach ($name in @("octobrowse.png", "tab-close.svg", "chevron-down.svg")) {
    $pattern = 'assets[/\\]' + [regex]::Escape($name)
    if (-not (Get-ChildItem -LiteralPath $onedirRoot -Recurse -File -Filter $name |
        Where-Object { $_.Directory.Name -eq "assets" } | Select-Object -First 1)) {
        throw "Onedir payload is missing $name."
    }
    if (-not ($portableListing -match $pattern)) {
        throw "Standalone payload is missing $name."
    }
}

function Invoke-SmokeTest {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [ValidateSet("--smoke-test", "--workflow-smoke", "--demo-smoke", "--cortex-smoke", "--trails-smoke", "--temporary-smoke", "--timeline-smoke", "--numbers-smoke", "--map-smoke", "--table-smoke")]
        [string]$Mode = "--smoke-test",
        [ValidateRange(1, 10)][int]$Attempts = 1,
        [ValidateRange(30, 300)][int]$TimeoutSeconds = 90
    )

    foreach ($attempt in 1..$Attempts) {
        if ($Executable -eq $portableExe) {
            # Extraction happens before Python can handle an out-of-space
            # exception. Check again before each launch as free space changes.
            $tempRoot = [IO.Path]::GetPathRoot([IO.Path]::GetTempPath())
            if ($tempRoot -match '^[a-zA-Z]:') {
                $available = [IO.DriveInfo]::new($tempRoot).AvailableFreeSpace
                $required = [int64]$runtime.internal_bytes
                if ($available -lt $required) {
                    throw ("Portable test needs {0:N0} bytes for extraction. Only {1:N0} bytes are free on {2}. " +
                        "Free space or set TEMP and TMP to another drive.") -f $required, $available, $tempRoot
                }
            }
        }
        $process = Start-Process -FilePath $Executable -ArgumentList $Mode `
            -WindowStyle Hidden -PassThru
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            $process.Kill()
            throw "$Mode attempt $attempt timed out after $TimeoutSeconds seconds: $Executable"
        }
        if ($process.ExitCode -ne 0) {
            throw "$Mode attempt $attempt failed with exit code $($process.ExitCode): $Executable"
        }
        Write-Host "$Mode attempt $attempt/$Attempts passed: $Executable"
    }
}

if (-not $SkipSmokeTests) {
    Invoke-SmokeTest -Executable $onedirExe -Attempts 3
    # Onefile extraction is slower under Windows x64 emulation on ARM64.
    Invoke-SmokeTest -Executable $portableExe -TimeoutSeconds 180
    Invoke-SmokeTest -Executable $onedirExe -Mode "--workflow-smoke"
    Invoke-SmokeTest -Executable $portableExe -Mode "--workflow-smoke" -TimeoutSeconds 180
    Invoke-SmokeTest -Executable $onedirExe -Mode "--demo-smoke"
    Invoke-SmokeTest -Executable $portableExe -Mode "--demo-smoke" -TimeoutSeconds 180
    Invoke-SmokeTest -Executable $onedirExe -Mode "--trails-smoke"
    Invoke-SmokeTest -Executable $portableExe -Mode "--trails-smoke" -TimeoutSeconds 180
    Invoke-SmokeTest -Executable $onedirExe -Mode "--temporary-smoke"
    Invoke-SmokeTest -Executable $portableExe -Mode "--temporary-smoke" -TimeoutSeconds 180
    Invoke-SmokeTest -Executable $onedirExe -Mode "--timeline-smoke"
    Invoke-SmokeTest -Executable $portableExe -Mode "--timeline-smoke" -TimeoutSeconds 180
    Invoke-SmokeTest -Executable $onedirExe -Mode "--numbers-smoke"
    Invoke-SmokeTest -Executable $portableExe -Mode "--numbers-smoke" -TimeoutSeconds 180
    Invoke-SmokeTest -Executable $onedirExe -Mode "--map-smoke"
    Invoke-SmokeTest -Executable $portableExe -Mode "--map-smoke" -TimeoutSeconds 180
    Invoke-SmokeTest -Executable $onedirExe -Mode "--table-smoke"
    Invoke-SmokeTest -Executable $portableExe -Mode "--table-smoke" -TimeoutSeconds 180
    $previousPico = $env:OCTO_REQUIRE_PICO
    try {
        if ($parity.cortex.adapter_sha256) { $env:OCTO_REQUIRE_PICO = "1" }
        Invoke-SmokeTest -Executable $onedirExe -Mode "--cortex-smoke"
        Invoke-SmokeTest -Executable $portableExe -Mode "--cortex-smoke" -TimeoutSeconds 180
    }
    finally {
        $env:OCTO_REQUIRE_PICO = $previousPico
    }
}

# Defer installer compression until both applications pass and the temporary
# onefile extraction has been released. Verification alone never rebuilds it.
if ($BuildInstaller) {
    & (Join-Path $PSScriptRoot "build_inno.ps1") -Python $Python -Version $Version
}
$installerItem = Get-Item -LiteralPath $installerExe
Assert-OctoEmbeddedVersion -Item $installerItem -Version $Version
$artifacts = @($portableItem, $installerItem)
$artifactRecords = @()
$checksumLines = @()
foreach ($artifact in $artifacts) {
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $artifact.FullName).Hash
    $checksumLines += "$hash  $($artifact.Name)"
    $signature = Get-AuthenticodeSignature -LiteralPath $artifact.FullName
    $artifactRecords += [ordered]@{
        file = $artifact.Name
        bytes = $artifact.Length
        sha256 = $hash
        file_version = $artifact.VersionInfo.FileVersion.Trim()
        product_version = $artifact.VersionInfo.ProductVersion.Trim()
        authenticode = [string]$signature.Status
    }
}
$reportPrefix = if ($VersionedReports) { "OctoBrowse-$Version-" } else { "" }
$checksumsPath = Join-Path $releaseDir "${reportPrefix}SHA256SUMS.txt"
Set-Content -LiteralPath $checksumsPath -Value ($checksumLines -join "`n") -Encoding ASCII

$onedirFiles = Get-ChildItem -LiteralPath $onedirRoot -Recurse -File
$manifest = [ordered]@{
    product = "OctoBrowse"
    version = $Version
    target = "Windows x64"
    python = (& $Python --version 2>&1 | Out-String).Trim()
    architecture = $architecture
    generated_utc = [DateTime]::UtcNow.ToString("o")
    application_inputs = $parity
    validation = [ordered]@{
        embedded_versions = "passed"
        qt_resources = "passed"
        python_archives = "passed"
        compiled_code_and_assets = "passed"
        runtime_files_and_embedded_entries = "passed"
        browser_assets = "passed"
        startup_smoke_tests = if ($SkipSmokeTests) { "skipped" } else { "passed" }
        offline_workflow_both_formats = if ($SkipSmokeTests) { "skipped" } else { "passed" }
        isolated_demo_both_formats = if ($SkipSmokeTests) { "skipped" } else { "passed" }
        isolated_cortex_both_formats = if ($SkipSmokeTests) { "skipped" } else { "passed" }
        isolated_trails_both_formats = if ($SkipSmokeTests) { "skipped" } else { "passed" }
        temporary_session_both_formats = if ($SkipSmokeTests) { "skipped" } else { "passed" }
        isolated_timeline_both_formats = if ($SkipSmokeTests) { "skipped" } else { "passed" }
        isolated_numbers_both_formats = if ($SkipSmokeTests) { "skipped" } else { "passed" }
        isolated_map_both_formats = if ($SkipSmokeTests) { "skipped" } else { "passed" }
        isolated_table_both_formats = if ($SkipSmokeTests) { "skipped" } else { "passed" }
    }
    onedir = [ordered]@{
        files = $onedirFiles.Count
        bytes = ($onedirFiles | Measure-Object -Property Length -Sum).Sum
        executable_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $onedirExe).Hash
    }
    artifacts = $artifactRecords
    signed = @($artifactRecords | Where-Object { $_.authenticode -eq "Valid" }).Count -eq $artifactRecords.Count
}
$manifestPath = Join-Path $releaseDir "${reportPrefix}build-manifest.json"
Set-Content -LiteralPath $manifestPath -Value ($manifest | ConvertTo-Json -Depth 6) -Encoding UTF8

[pscustomobject]@{
    Version = $Version
    PortableEXE = $portableExe
    Installer = $installerExe
    Checksums = $checksumsPath
    Manifest = $manifestPath
    SmokeTests = if ($SkipSmokeTests) { "skipped" } else { "passed" }
    Signed = $manifest.signed
}
