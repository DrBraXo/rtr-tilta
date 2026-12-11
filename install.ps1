# Tilta installer for Windows.
# All messages are in English on purpose: PowerShell 5.1 reads scripts as ANSI
# without a BOM and the console codepage is usually cp866, so non-ASCII output
# turns into garbage. Documentation is in README.md and INSTALL.md instead.
#
# The release carries no Core.jar of the game. mod\Core-delta.zip holds only the
# entries Tilta adds or changes; they are injected into the player's own vanilla
# Core.jar (Update 2d), and every one is checked against mod\Core-delta.sha256
# before the result replaces the game's Core.jar.
#
# Usage:
#   double-click install.bat
#   or: powershell -ExecutionPolicy Bypass -File install.ps1 "D:\SteamLibrary\steamapps\common\Rise to Ruins"
#   add -Force to install onto a Core.jar whose checksum is unknown

param(
    [string]$GameDir = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"

# Vanilla Core.jar of Update 2d: the base the delta is built against.
$VANILLA_SHA = "0BB76BE34562134A7BFDB3BEB3D8CCB24CF6FEB5D322802E4B9027E430B7BA16"

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$ModDir = Join-Path $Here "mod"
$deltaZip = Join-Path $ModDir "Core-delta.zip"
$deltaManifest = Join-Path $ModDir "Core-delta.sha256"

# Windows PowerShell 5.1 does not load these by itself; pwsh 7 does.
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Say($msg) { Write-Host "  $msg" }

# Zip entry names are case-sensitive but PowerShell's @{} is not: name sets must be built only this way.
function New-NameSet {
    return ,(New-Object 'System.Collections.Generic.HashSet[string]' -ArgumentList ([System.StringComparer]::Ordinal))
}
function Die($msg) { Write-Host ""; Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

function Stop-NoWriteAccess($err) {
    Die @"
Cannot write to the game folder: $GameDir
$err

If the game is running, close it. If the game sits under Program Files,
right-click install.bat and choose "Run as administrator".
"@
}

function Get-Sha256($path) {
    return (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToUpper()
}

# Reads Steam library roots out of libraryfolders.vdf, so a game installed
# on a second drive is found too.
function Get-SteamLibraries {
    $roots = @()
    $steamDirs = @(
        "${env:ProgramFiles(x86)}\Steam",
        "$env:ProgramFiles\Steam",
        "C:\Steam"
    )
    foreach ($s in $steamDirs) {
        $vdf = Join-Path $s "steamapps\libraryfolders.vdf"
        if (Test-Path -LiteralPath $vdf) {
            $roots += $s
            foreach ($m in [regex]::Matches((Get-Content -Raw -LiteralPath $vdf), '"path"\s+"([^"]+)"')) {
                $roots += $m.Groups[1].Value -replace '\\\\', '\'
            }
        }
    }
    return $roots | Select-Object -Unique
}

function Find-GameDir {
    foreach ($root in Get-SteamLibraries) {
        $candidate = Join-Path $root "steamapps\common\Rise to Ruins"
        if (Test-Path -LiteralPath (Join-Path $candidate "Core.jar")) {
            return $candidate
        }
    }
    return ""
}

# True if the jar already contains our class.
function Test-AlreadyPatched($jar) {
    try {
        $zip = [System.IO.Compression.ZipFile]::OpenRead($jar)
        try {
            return ($zip.Entries | Where-Object { $_.FullName -eq "rtr/tilta/Tilta.class" }).Count -gt 0
        } finally {
            $zip.Dispose()
        }
    } catch {
        return $false
    }
}

# Merges an existing config into the bundled template.
# Template wins on structure and comments, the player's file wins on values.
# Returns: Lines (merged file), Keys (order), Values, Added, Extra, Changed.
function Merge-Config($templatePath, $targetPath) {
    $rx = '^\s*([A-Za-z][A-Za-z0-9._]*)\s*=\s*(.*?)\s*$'

    # ISO-8859-1 on read and write, exactly like the localization patch below.
    # Get-Content without -Encoding uses the console ANSI codepage on Windows
    # PowerShell 5.1 (cp1251 / cp866), so a config containing any non-ASCII byte
    # would be mangled on the way in and written back wrong. ISO-8859-1 maps
    # bytes 1:1 both ways, so whatever the player put in the file survives.
    $cfgEnc = [System.Text.Encoding]::GetEncoding(28591)
    $splitOn = [string[]]@("`r`n", "`n")
    $targetLines = [System.IO.File]::ReadAllText($targetPath, $cfgEnc).Split($splitOn, [System.StringSplitOptions]::None)
    $templateLines = [System.IO.File]::ReadAllText($templatePath, $cfgEnc).Split($splitOn, [System.StringSplitOptions]::None)

    $existing = @{}
    $existingOrder = @()
    foreach ($line in $targetLines) {
        if ($line -match $rx) {
            if (-not $existing.ContainsKey($Matches[1])) { $existingOrder += $Matches[1] }
            $existing[$Matches[1]] = $Matches[2]
        }
    }

    $lines = @()
    $keys = @()
    $values = @{}
    $added = @()
    $changed = $false

    foreach ($line in $templateLines) {
        if ($line -match $rx) {
            $key = $Matches[1]
            $keys += $key
            if ($existing.ContainsKey($key)) {
                $values[$key] = $existing[$key]
                $lines += "$key=$($existing[$key])"
            } else {
                $values[$key] = $Matches[2]
                $lines += $line
                $added += $key
                $changed = $true
            }
        } else {
            $lines += $line
        }
    }

    # Keys the template does not know about (hand-added, or from a newer build):
    # never silently dropped.
    $extra = @()
    foreach ($k in $existingOrder) {
        if (-not $values.ContainsKey($k)) {
            $extra += $k
            $values[$k] = $existing[$k]
        }
    }
    if ($extra.Count -gt 0) {
        $lines += ""
        $lines += "# Kept from your previous config, not part of this build."
        foreach ($k in $extra) { $lines += "$k=$($existing[$k])" }
        $changed = $true
    }

    return [PSCustomObject]@{
        Lines = $lines; Keys = $keys; Values = $values
        Added = $added; Extra = $extra; Changed = $changed
    }
}

# Delta manifest: "version <v>", "base <sha256 of the vanilla Core.jar>" and lines
# "<sha256>  <entry>". Any other line means a broken file: $null.
function Read-DeltaManifest($path) {
    $version = $null
    $base = $null
    $entries = @()
    $broken = 0
    foreach ($line in [System.IO.File]::ReadAllLines($path)) {
        if ($line -eq "" -or $line.StartsWith("#")) { continue }
        if ($line -cmatch '^version (\S+)$') { $version = $Matches[1]; continue }
        if ($line -cmatch '^base ([0-9a-f]{64})$') { $base = $Matches[1]; continue }
        if ($line -cmatch '^([0-9a-f]{64})  (\S+)$') {
            $entries += [PSCustomObject]@{ Name = $Matches[2]; Sha = $Matches[1] }
            continue
        }
        $broken++
    }
    if ($null -eq $version -or $null -eq $base -or $entries.Count -eq 0 -or $broken -gt 0) { return $null }
    return [PSCustomObject]@{ Version = $version; Base = $base; Entries = $entries }
}

# Checks zip entries against the manifest: a missing entry, a wrong sha256, and with -Exact also
# extra entries the manifest does not list. Returns a list of problems.
function Test-ZipEntries($zipPath, $entries, [switch]$Exact) {
    $problems = @()
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $zip = [System.IO.Compression.ZipFile]::OpenRead($zipPath)
    try {
        $listed = New-NameSet
        foreach ($e in $entries) {
            [void]$listed.Add($e.Name)
            $entry = $zip.GetEntry($e.Name)
            if ($null -eq $entry) { $problems += "missing $($e.Name)"; continue }
            $stream = $entry.Open()
            try {
                $hash = [System.BitConverter]::ToString($sha.ComputeHash($stream)).Replace("-", "")
            } finally {
                $stream.Dispose()
            }
            if ($hash -ne $e.Sha) { $problems += "checksum $($e.Name)" }
        }
        if ($Exact) {
            foreach ($entry in $zip.Entries) {
                if (-not $listed.Contains($entry.FullName)) { $problems += "unexpected $($entry.FullName)" }
            }
        }
    } finally {
        $zip.Dispose()
        $sha.Dispose()
    }
    return $problems
}

function Copy-ZipEntry($source, $archive) {
    $created = $archive.CreateEntry($source.FullName, [System.IO.Compression.CompressionLevel]::Optimal)
    if ($source.FullName.EndsWith("/")) { return }
    $in = $source.Open()
    try {
        $out = $created.Open()
        try { $in.CopyTo($out) } finally { $out.Dispose() }
    } finally {
        $in.Dispose()
    }
}

# Builds the player's Core.jar as a new file $target: the vanilla base entries except
# the replaced ones, then the delta entries. Built from scratch (Create), not by editing a copy
# (Update): in Update mode .NET rewrites the archive with broken offsets for entries
# that have a data descriptor (PK 07 08), and the vanilla Core.jar has one on every file.
# Neither Java ("invalid LOC header") nor .NET itself can read such a jar - verified.
function New-JarWithDelta($baseJar, $deltaPath, $entries, $target) {
    $replaced = New-NameSet
    foreach ($e in $entries) { [void]$replaced.Add($e.Name) }
    $base = [System.IO.Compression.ZipFile]::OpenRead($baseJar)
    try {
        $delta = [System.IO.Compression.ZipFile]::OpenRead($deltaPath)
        try {
            $jar = [System.IO.Compression.ZipFile]::Open($target, [System.IO.Compression.ZipArchiveMode]::Create)
            try {
                foreach ($source in $base.Entries) {
                    if (-not $replaced.Contains($source.FullName)) { Copy-ZipEntry $source $jar }
                }
                foreach ($e in $entries) { Copy-ZipEntry $delta.GetEntry($e.Name) $jar }
            } finally {
                $jar.Dispose()
            }
        } finally {
            $delta.Dispose()
        }
    } finally {
        $base.Dispose()
    }
}

# The whole built jar is read back, and it must hold exactly the base entries plus the delta: this
# also catches damage to entries the delta did not touch. Returns a list of problems.
function Test-JarIntact($jarPath, $baseJar, $entries) {
    $problems = @()
    $expected = New-NameSet
    $base = [System.IO.Compression.ZipFile]::OpenRead($baseJar)
    try {
        foreach ($b in $base.Entries) { [void]$expected.Add($b.FullName) }
    } finally {
        $base.Dispose()
    }
    foreach ($e in $entries) { [void]$expected.Add($e.Name) }
    $seen = New-NameSet
    $zip = [System.IO.Compression.ZipFile]::OpenRead($jarPath)
    try {
        foreach ($entry in $zip.Entries) {
            if (-not $expected.Contains($entry.FullName)) { $problems += "unexpected $($entry.FullName)"; continue }
            if (-not $seen.Add($entry.FullName)) { $problems += "duplicate $($entry.FullName)"; continue }
            try {
                $stream = $entry.Open()
                try { $stream.CopyTo([System.IO.Stream]::Null) } finally { $stream.Dispose() }
            } catch {
                $problems += "unreadable $($entry.FullName)"
            }
        }
    } finally {
        $zip.Dispose()
    }
    foreach ($name in $expected) {
        if (-not $seen.Contains($name)) { $problems += "lost $name" }
    }
    return $problems
}

function Get-TiltaSpriteNames {
    # Single source of the sprite sheet list: both the preflight check of archive
    # completeness and the copying use it. Two lists would drift apart.
    #
    # three towers: the base stage, two upgrades and three tier-4 branches
    $names = @()
    $branches = @{
        "supportBeacon"   = @("Upgrade3Fire", "Upgrade3Ice", "Upgrade3Lightning")
        "corpseReclaimer" = @("Upgrade3Fire", "Upgrade3Ice", "Upgrade3Poison")
        "soulAnchor"      = @("Upgrade3Fire", "Upgrade3Ice", "Upgrade3Lightning")
    }
    foreach ($t in @("supportBeacon", "corpseReclaimer", "soulAnchor")) {
        foreach ($sfx in @("", "Upgrade1", "Upgrade2")) { $names += "$t$sfx" }
        foreach ($sfx in $branches[$t]) { $names += "$t$sfx" }
    }
    # Soul Lantern: three stages, no tier-4 branches. Its sheets are 112x896,
    # not 32x256 - the building is 7x7 tiles, like vanilla housing. They cannot be
    # skipped: without the file the game crashes while loading the tileset.
    foreach ($sfx in @("", "Upgrade1", "Upgrade2")) { $names += "soulLantern$sfx" }
    $names += "roadCamp"  # TILTA-PATCH-21: no stages, the building is consumable
    $names += "foremanPost"  # TILTA-PATCH-29: foreman post, 7x7, no stages
    # TILTA-PATCH-43: water catapult, 3x3, three stages and the ice branch
    foreach ($sfx in @("", "Upgrade1", "Upgrade2", "Upgrade3Ice")) { $names += "waterCatapult$sfx" }
    return $names
}

# The configurator and its launchers go into the game folder next to RtR.bat / RtR.command /
# RtR.sh. One list for both the preflight check and the copying, as with the sprites.
function Get-TiltaConfiguratorFiles {
    return @("TiltaConfig.jar", "tilta-settings.json", "TiltaConfig.bat", "TiltaConfig.command", "TiltaConfig.sh")
}

Write-Host "Tilta installer (Windows)"

# Wrong archive? Say so plainly. This used to surface as "Core.jar not found",
# which gives no hint that the src archive was unpacked instead of the release.
if (Test-Path -LiteralPath (Join-Path $Here "SOURCE-ARCHIVE-DO-NOT-INSTALL.txt")) {
    Die @"
This is the SOURCE archive - there is nothing to install here.
Unpack tilta-<version>.zip instead: it has the installers, the mod files
and the sprites. Nothing has been changed.
"@
}
foreach ($f in @($deltaZip, $deltaManifest)) {
    if (-not (Test-Path -LiteralPath $f)) {
        Die @"
mod\$(Split-Path -Leaf $f) is missing next to this installer.
Unpack the whole tilta-<version>.zip and run the installer from there.
Nothing has been changed.
"@
    }
}

$manifest = Read-DeltaManifest $deltaManifest
if ($null -eq $manifest) {
    Die "mod\Core-delta.sha256 is damaged. Download the release again. Nothing has been changed."
}
Say "Tilta $($manifest.Version), $($manifest.Entries.Count) Core.jar entries in the delta"

# The delta is built against vanilla Update 2d; the installer knows the same vanilla.
if ($manifest.Base -ne $VANILLA_SHA) {
    Die "mod\Core-delta.sha256 is for a different game build than this installer expects. Download the release again."
}

# The setting descriptions for the configurator must come from the same mod version as the jar:
# otherwise the configurator shows foreign keys and warns by itself that the versions differ.
$settingsFile = Join-Path $ModDir "tilta-settings.json"
if (Test-Path -LiteralPath $settingsFile) {
    $settingsMatch = [regex]::Match([System.IO.File]::ReadAllText($settingsFile), '"modVersion"\s*:\s*"([^"]*)"')
    $settingsVersion = if ($settingsMatch.Success) { $settingsMatch.Groups[1].Value } else { "?" }
    if ($settingsVersion -ne $manifest.Version) {
        Die @"
mod\tilta-settings.json is from Tilta $settingsVersion, the delta from Tilta $($manifest.Version).
Files from two releases are mixed: unpack tilta-$($manifest.Version).zip into an empty
folder and run the installer from there. Nothing has been changed.
"@
    }
}

# --- TILTA-PATCH-22: archive completeness is checked BEFORE anything is touched.
#
# In 2.10.0 six sprite layers of the road camp were missing from the archive. The installer
# copied them under "if (Test-Path $src)", i.e. silently did nothing, the jar
# was installed anyway, and it crashed for the player when picking the building in the menu:
# "Resource not found: res/maps/base/roadCamp.png". The check has to be here,
# before the jar is replaced, otherwise reporting the error is too late - the game is broken.
$missing = @()
foreach ($f in (Get-TiltaConfiguratorFiles)) {
    if (-not (Test-Path -LiteralPath (Join-Path $ModDir $f))) { $missing += "mod/$f" }
}
$assetsRoot = Join-Path $Here "assets"
if (Test-Path -LiteralPath (Join-Path $assetsRoot "res\maps")) {
    foreach ($layer in @("base", "collision", "data", "particle", "shadow")) {
        foreach ($obj in (Get-TiltaSpriteNames)) {
            $f = Join-Path $assetsRoot "res\maps\$layer\$obj.png"
            if (-not (Test-Path -LiteralPath $f)) { $missing += "res/maps/$layer/$obj.png" }
        }
    }
    foreach ($obj in @("supportBeacon", "corpseReclaimer", "soulAnchor", "soulLantern", "roadCamp", "foremanPost", "waterCatapult")) {
        $f = Join-Path $assetsRoot "res\GUI\gameState\images\$obj.png"
        if (-not (Test-Path -LiteralPath $f)) { $missing += "res/GUI/gameState/images/$obj.png" }
    }
    # TILTA-PATCH-43: water catapult head sheets, next to the vanilla towers.png
    foreach ($obj in @("waterCatapult", "waterCatapultIce")) {
        $f = Join-Path $assetsRoot "res\towers\$obj.png"
        if (-not (Test-Path -LiteralPath $f)) { $missing += "res/towers/$obj.png" }
    }
}
if ($missing.Count -gt 0) {
    Die @"
This archive is incomplete - $($missing.Count) file(s) are missing:
$($missing -join "`n")

The game would crash with "Resource not found" when you select the building
in the build menu. Nothing has been changed - your game is untouched.
Download the release again.
"@
}

# The delta is also checked against the manifest before the game is touched: a broken archive
# must not even reach the jar build. What gets merged later is exactly what was checked here.
try {
    $deltaProblems = @(Test-ZipEntries $deltaZip $manifest.Entries -Exact)
} catch {
    $deltaProblems = @("unreadable: $($_.Exception.Message)")
}
if ($deltaProblems.Count -gt 0) {
    Die @"
mod\Core-delta.zip does not match mod\Core-delta.sha256 - the download is damaged:
$(($deltaProblems | Select-Object -First 10) -join "`n")
Download the release again. Nothing has been changed.
"@
}

if ($GameDir -eq "") { $GameDir = Find-GameDir }
if ($GameDir -eq "") {
    Die @"
Could not locate the game. Pass the path explicitly:
  powershell -ExecutionPolicy Bypass -File install.ps1 "D:\SteamLibrary\steamapps\common\Rise to Ruins"
"@
}

$gameJar = Join-Path $GameDir "Core.jar"
if (-not (Test-Path -LiteralPath $gameJar)) { Die "No Core.jar in $GameDir" }

Say "game folder: $GameDir"

# --- Base: vanilla Core.jar Update 2d. Core.jar itself if it is vanilla; otherwise the backup,
# if that is vanilla and Core.jar holds Tilta (reinstall over the mod); otherwise stop
# (or -Force). A foreign Core.jar next to a live backup is a Steam update or another mod: building
# 2d from the backup would silently overwrite it with no copy.
$backup = Join-Path $GameDir "Core.jar.vanilla"
$coreSha = Get-Sha256 $gameJar
$backupSha = ""
if (Test-Path -LiteralPath $backup) { $backupSha = Get-Sha256 $backup }
$coreHasTilta = Test-AlreadyPatched $gameJar

if ($coreSha -eq $VANILLA_SHA) {
    $baseJar = $gameJar
    Say "vanilla checksum matches Update 2d"
} elseif ($backupSha -eq $VANILLA_SHA -and $coreHasTilta) {
    $baseJar = $backup
    Say "Core.jar is not vanilla, building from the vanilla backup Core.jar.vanilla"
} elseif ($coreHasTilta -and $backupSha -eq "") {
    Die @"
The installed Core.jar already contains Tilta but there is no vanilla backup.
Verify the game files in Steam (Properties -> Installed Files -> Verify integrity)
and run this installer again. Nothing has been changed.
"@
} elseif (-not $Force) {
    Say "installed Core.jar sha256: $coreSha"
    if ($backupSha -ne "") { Say "Core.jar.vanilla sha256:   $backupSha" }
    Say "expected (Update 2d):      $VANILLA_SHA"
    Die @"
Game build differs from the one this mod was built against (Update 2d).
Nothing has been changed.

Verify the game files in Steam (Properties -> Installed Files -> Verify integrity)
and run the installer again, or re-run with -Force to install onto this build
anyway, at your own risk:
  powershell -ExecutionPolicy Bypass -File install.ps1 -Force
"@
} elseif (-not $coreHasTilta) {
    $baseJar = $gameJar
    Say "-Force given, building on this Core.jar of an unknown build"
    if ($backupSha -eq $VANILLA_SHA) {
        Say "note: Core.jar.vanilla already holds Update 2d, so this Core.jar is not backed up;"
        Say "uninstall will restore Update 2d, not this build"
    }
} else {
    $baseJar = $backup
    Say "-Force given, building on Core.jar.vanilla of an unknown build"
}

# --- Build into a temp file next to Core.jar, check every delta entry against the
# manifest and the integrity of the whole jar, and only then back up and swap atomically
# (File.Replace). On any mismatch the temp file is deleted and the game folder is untouched.
$tmpJar = Join-Path $GameDir "Core.jar.tilta-new"
try {
    Remove-Item -LiteralPath $tmpJar -Force -ErrorAction SilentlyContinue
    New-JarWithDelta $baseJar $deltaZip $manifest.Entries $tmpJar
} catch {
    Remove-Item -LiteralPath $tmpJar -Force -ErrorAction SilentlyContinue
    Stop-NoWriteAccess $_
}
try {
    $jarProblems = @(Test-ZipEntries $tmpJar $manifest.Entries) + @(Test-JarIntact $tmpJar $baseJar $manifest.Entries)
} catch {
    $jarProblems = @("unreadable: $($_.Exception.Message)")
}
if ($jarProblems.Count -gt 0) {
    Remove-Item -LiteralPath $tmpJar -Force -ErrorAction SilentlyContinue
    Die @"
The assembled Core.jar failed the integrity check:
$(($jarProblems | Select-Object -First 10) -join "`n")
Core.jar has not been changed. Please report this with the output above.
"@
}
# Back up only what existed before the mod. An existing backup is never overwritten,
# otherwise a reinstall would lose the original forever. It is written
# after the check: a failed build must leave nothing behind in the game folder.
if (Test-Path -LiteralPath $backup) {
    Say "backup already exists, not overwriting: Core.jar.vanilla"
    if ($backupSha -ne $VANILLA_SHA) {
        Say "note: that backup is not vanilla Update 2d; uninstall will restore it as it is"
    }
} else {
    try {
        Copy-Item -LiteralPath $gameJar -Destination $backup -Force
    } catch {
        Remove-Item -LiteralPath $tmpJar -Force -ErrorAction SilentlyContinue
        Stop-NoWriteAccess $_
    }
    Say "original saved as Core.jar.vanilla"
}
try {
    [System.IO.File]::Replace($tmpJar, $gameJar, [NullString]::Value)
} catch {
    Remove-Item -LiteralPath $tmpJar -Force -ErrorAction SilentlyContinue
    Stop-NoWriteAccess $_
}
Say "Core.jar = vanilla + Tilta $($manifest.Version), every delta entry verified"

foreach ($f in (Get-TiltaConfiguratorFiles)) {
    Copy-Item -LiteralPath (Join-Path $ModDir $f) -Destination (Join-Path $GameDir $f) -Force
}
Say "configurator installed: TiltaConfig.bat, TiltaConfig.jar, tilta-settings.json"

$cfgTarget = Join-Path $GameDir "tilta.properties"
$cfgSrc = Join-Path $Here "tilta.properties"
if ((Test-Path -LiteralPath $cfgTarget) -and (Test-Path -LiteralPath $cfgSrc)) {
    # MERGE, not overwrite. Older versions of Tilta shipped only four keys, so a
    # config left over from them silently lacks the new-tower settings and the
    # player cannot even see those knobs exist. Overwriting would wipe their
    # tuning, so instead: take the bundled template (full key set plus comments),
    # substitute every value the player already had, and append any key of theirs
    # the template does not know about.
    $merged = Merge-Config $cfgSrc $cfgTarget
    Say "tilta.properties merged:"
    Say "  $cfgTarget"
    if ($merged.Added.Count -gt 0) {
        Say "  added missing keys: $($merged.Added -join ', ')"
    } else {
        Say "  nothing missing, all keys already there"
    }
    foreach ($k in $merged.Keys) {
        Say "    $k = $($merged.Values[$k])"
    }
    if ($merged.Extra.Count -gt 0) {
        Say "  unknown keys kept as-is: $($merged.Extra -join ', ')"
    }
    if ($merged.Changed) {
        $cfgBackup = "$cfgTarget.tilta-backup"
        if (-not (Test-Path -LiteralPath $cfgBackup)) {
            Copy-Item -LiteralPath $cfgTarget -Destination $cfgBackup -Force
            Say "  previous config saved as tilta.properties.tilta-backup"
        }
        # ISO-8859-1, same as on reading: Java 8 reads .properties exactly so,
        # and a UTF-8 BOM would stick to the name of the first key.
        [System.IO.File]::WriteAllText($cfgTarget, ($merged.Lines -join "`r`n") + "`r`n", [System.Text.Encoding]::GetEncoding(28591))
    } else {
        Say "  file already complete, left untouched"
    }
    Say "  your values are kept, comments come from the bundled template"
    Say "  edit THAT file, not the one next to this installer"
} elseif (Test-Path -LiteralPath $cfgSrc) {
    Copy-Item -LiteralPath $cfgSrc -Destination $cfgTarget -Force
    Say "tilta.properties copied"
} else {
    Say "tilta.properties missing here, the mod will create it on first launch"
}


# --- Support Beacon needs external assets: sprite layers and localization strings.
# Without the sprites the game throws while loading the tileset, so this is not optional.
$assetsSrc = Join-Path $Here "assets\res\maps"
if (Test-Path -LiteralPath $assetsSrc) {
    $objNames = Get-TiltaSpriteNames
    # shadow was added in 2.5.1: without it buildings have no vertical volume;
    # the loader reads res/maps/shadow/<file>.png only if the file exists
    # TILTA-PATCH-22: a missing sprite is an install ERROR, not silence.
    # In 2.10.0 six road camp layers were missing from the archive, the installer silently
    # copied nothing, and the game crashed for the player with "Resource not found:
    # res/maps/base/roadCamp.png" when picking the building in the menu. A missing file
    # must be visible HERE.
    # Completeness is already checked by the preflight above, so all that is left here
    # is copying.
    foreach ($layer in @("base", "collision", "data", "particle", "shadow")) {
      foreach ($obj in $objNames) {
        $spriteSrc = Join-Path $assetsSrc "$layer\$obj.png"
        $dstDir = Join-Path $GameDir "res\maps\$layer"
        if (Test-Path -LiteralPath $dstDir) {
            Copy-Item -LiteralPath $spriteSrc -Destination (Join-Path $dstDir "$obj.png") -Force
        }
      }
    }
    $iconDst = Join-Path $GameDir "res\GUI\gameState\images"
    foreach ($obj in @("supportBeacon", "corpseReclaimer", "soulAnchor", "soulLantern", "roadCamp", "foremanPost", "waterCatapult")) {
        $iconSrc = Join-Path $Here "assets\res\GUI\gameState\images\$obj.png"
        if (Test-Path -LiteralPath $iconDst) {
            Copy-Item -LiteralPath $iconSrc -Destination (Join-Path $iconDst "$obj.png") -Force
        }
    }
    # TILTA-PATCH-43: the catapult head has its own sheets next to towers.png; towers.png itself is not touched
    $headDst = Join-Path $GameDir "res\towers"
    foreach ($obj in @("waterCatapult", "waterCatapultIce")) {
        $headSrc = Join-Path $Here "assets\res\towers\$obj.png"
        if (Test-Path -LiteralPath $headDst) {
            Copy-Item -LiteralPath $headSrc -Destination (Join-Path $headDst "$obj.png") -Force
        }
    }
    Say "tower sprites ($($objNames.Count) sheets x 5 layers), catapult heads and build-menu icons installed"
} else {
    Say "WARNING: assets folder missing, the new tower will fail to load"
}

# Localization: add the new towers' strings to every text.yml. Text edit rather than
# a YAML rewrite on purpose - the file is ~13800 hand-formatted lines and reserializing
# it would mangle the user's other translations.
#
# Each key is checked and inserted SEPARATELY. There used to be one coarse
# "already patched" flag - the presence of supportBeacon. When the second tower
# arrived, anyone who had installed the previous version had their file counted as
# fully patched, so corpseReclaimer was never added and the game showed the raw
# string object.building.corpseReclaimer.name instead of a name.
#
# The path that matters is object -> building -> <key> -> name/description:
# Text.getText("object.building." + systemName + ".name") looks up the flattened
# key object.building.<systemName>.name.text.
# TILTA-GEN-LOC-BEGIN
$locTowers = @(
    @{ Key = "corpseReclaimer"; Menu = "Corpse Reclaimer"; Stages = @(
        @{ Id = "makeshift"; Name = "Makeshift Corpse Reclaimer"; Desc = "Pops corpses within its radius, exactly as poking them by hand does, releasing their essence. Ignores the living." },
        @{ Id = "base"; Name = "Corpse Reclaimer"; Desc = "Widens the radius and shortens the pause between corpses." },
        @{ Id = "established"; Name = "Established Corpse Reclaimer"; Desc = "Widens the radius further and shortens the pause between corpses again." },
        @{ Id = "fire"; Name = "Pyre Reclaimer"; Desc = "Burns each corpse instead of merely popping it, searing every monster standing beside the pyre. A corpse becomes a trap." },
        @{ Id = "ice"; Name = "Ossuary Reclaimer"; Desc = "Reaches one step further and works one step faster than any other reclaimer, and adds nothing beyond that. Pure throughput." },
        @{ Id = "poison"; Name = "Barrow Reclaimer"; Desc = "Holds a rite over the dead it lays to rest, lifting the faith of every villager nearby and earning your god a little experience. The rite needs a corpse and keeps its own pause between readings, so it pays off where the dead actually fall. Produces no goods." }
    )},
    @{ Key = "supportBeacon"; Menu = "Support Beacon"; Stages = @(
        @{ Id = "makeshift"; Name = "Makeshift Support Beacon"; Desc = "Projects a resonance field that boosts the damage, firing speed AND firing range of nearby player towers, and keeps them from being distracted by mobs you are carrying with the grab spell. Consumes essence for every tower it covers, so a wide field needs a strong essence supply." },
        @{ Id = "base"; Name = "Support Beacon"; Desc = "Widens the field and adds a little more damage, firing speed and range to the towers it covers." },
        @{ Id = "established"; Name = "Established Support Beacon"; Desc = "Widens the field further and pushes the damage, firing speed and range bonus higher still." },
        @{ Id = "fire"; Name = "Forge Beacon"; Desc = "Adds raw damage on top of everything an established beacon already gives. The firing speed bonus is unchanged." },
        @{ Id = "ice"; Name = "Metronome Beacon"; Desc = "Adds rate of fire on top of everything an established beacon already gives. The damage bonus is unchanged." },
        @{ Id = "lightning"; Name = "Conduit Beacon"; Desc = "Adds no further numbers, and instead pumps its own essence into any covered tower whose reserve has dropped below half. A bow tower firing without pause drains around seventeen thousand essence a day, so a dry tower is a real problem." }
    )},
    @{ Key = "roadCamp"; Menu = "Road Camp"; Stages = @(
        @{ Id = "makeshift"; Name = "Road Camp"; Desc = "A throwaway work camp. Way makers inside its radius lay and repair road in half the time, and take the road jobs inside it before the ones outside. Has no staff and no upgrades on purpose: it is a tool, not a workplace - put it where you are building, then tear it down. Camps do not stack, so a second one next to the first adds nothing. For reference, a Way Maker Shack gives ten percent; this gives fifty." }
    )},
    @{ Key = "foremanPost"; Menu = "Foreman's Post"; Stages = @(
        @{ Id = "makeshift"; Name = "Foreman's Post"; Desc = "A site office with a blueprint table, a bell and a flag. While one stands, builders stop crowding a site: only as many go as there is work left, late ones turn back, and among equal-priority sites the nearest goes first. The chevron button in its panel sets a build focus: one build-menu tab (walls, defense, food, housing, civics, magic or industry) is built first, your build list stays as it is, and a blue chevron marks the post. No radius, no staff; a second one adds nothing. Paused or destroyed, builders go back to their old habits." }
    )},
    @{ Key = "soulLantern"; Menu = "Soul Lantern"; Stages = @(
        @{ Id = "makeshift"; Name = "Makeshift Soul Lantern"; Desc = "Calls wandering souls toward itself so you can find them without combing the map. Souls drift in on their own, keep wandering as they always did, and are neither held nor consumed - the lantern only gives them somewhere to gather. Soul wardens keep it running by praying here, which fills its tank: from half a tank up it calls at full strength, and as the tank runs dry the call fades, down to a quarter when empty. The building panel shows how strongly it calls right now. It is also the only place in the world that will store ghost dust." },
        @{ Id = "base"; Name = "Soul Lantern"; Desc = "Reaches considerably further and employs another warden." },
        @{ Id = "established"; Name = "Established Soul Lantern"; Desc = "Reaches furthest of all and holds a full complement of wardens. Souls from most of a settlement will find their way here." }
    )},
    @{ Key = "soulAnchor"; Menu = "Soul Anchor"; Stages = @(
        @{ Id = "makeshift"; Name = "Makeshift Soul Anchor"; Desc = "Every ten seconds it rips a random enemy out of its radius and drops it into the nearest Cullis Gate, which sacrifices it for essence. Both the enemy and the gate must be within the anchor's radius. It spends essence from its own tank for every soul it takes, so keep it supplied - and it pays off only on prey worth more than the toll. Beware: gates overload when fed too fast, so the anchor stops feeding one that is already strained, and more gates mean a higher sustained rate." },
        @{ Id = "base"; Name = "Soul Anchor"; Desc = "Cuts the pause between sacrifices from ten seconds to about 8.7." },
        @{ Id = "established"; Name = "Established Soul Anchor"; Desc = "Cuts the pause between sacrifices to about 7.3 seconds." },
        @{ Id = "fire"; Name = "Maw Anchor"; Desc = "Feeds faster and sometimes drags a second enemy into the gate within the same cycle. The gate pays for the greed in instability." },
        @{ Id = "ice"; Name = "Sanctuary Anchor"; Desc = "Still feeds the gate, and once per cycle it also snatches a badly wounded villager or golem out of danger, setting them down on the calmest tile inside its radius." },
        @{ Id = "lightning"; Name = "Toll Anchor"; Desc = "Every sacrifice yields half as much essence again as the gate normally gives for it, and the gate takes only half the usual instability, so a single gate survives much longer under the anchor." }
    )},
    @{ Key = "waterCatapult"; Menu = "Water Catapult"; Stages = @(
        @{ Id = "makeshift"; Name = "Makeshift Water Catapult"; Desc = "Lobs dirty water over walls and soaks every monster on the 3x3 patch where the shot lands; a soaked fire elemental cannot regenerate. It cannot aim closer than three tiles. Water masters carry the water to it, ten shots a bucket, and it adds one water master job of its own. Farms and the water purifier always come first: water reaches the catapult only once they are full, and buckets delivered to it stay there. From Upgrade 1 it also refills itself in the rain. The ice upgrade throws ice and burns essence." },
        @{ Id = "base"; Name = "Water Catapult"; Desc = "Hits harder, reloads faster and holds more water. From now on it also refills itself while it rains, about one shot every 13 seconds of rain, without taking water from anyone." },
        @{ Id = "established"; Name = "Established Water Catapult"; Desc = "Hits harder and reloads faster again, and holds the most water." },
        @{ Id = "ice"; Name = "Ice Catapult"; Desc = "Throws ice instead of water: heavier hits on the 3x3 core, a quarter of a hit on the ring around it, and the core slows fire elementals, specters and drones, which shrug off ordinary cold. Every ice shot burns 12 essence; with the tank empty it keeps throwing plain water." }
    )}
)
# TILTA-GEN-LOC-END

# Builds the object -> building -> <key> block with all stages.
function Get-ObjectBlock($t) {
    $out = "    $($t.Key):`n"
    foreach ($st in $t.Stages) {
        $out += "      $($st.Id):`n        name:`n          text: `"$($st.Name)`"`n        description:`n          text: `"$($st.Desc)`"`n"
    }
    return $out + "`n"
}

$menuAnchor = "      crystalMotivator:`n        text: `"Crystal Motivator`"`n"
$objAnchor = "    crystalMotivator:`n      name:`n        text: `"Crystal Motivator`"`n"

# ISO-8859-1 on both read and write. Not because that is the file's "real" encoding
# (the game reads it as UTF-8), but to pass bytes straight through: vanilla text.yml
# contains one 0xFC byte ("Wurzburg's Stoutfastness" in ISO-8859-1) which is not valid
# UTF-8. .NET's default UTF-8 reader silently turns it into U+FFFD and writing back
# would corrupt it. ISO-8859-1 maps bytes 1:1 both ways.
$latin1 = [System.Text.Encoding]::GetEncoding(28591)

$locRoot = Join-Path $GameDir "localization"
if (Test-Path -LiteralPath $locRoot) {
    foreach ($dir in Get-ChildItem -LiteralPath $locRoot -Directory) {
        $yml = Join-Path $dir.FullName "text.yml"
        if (-not (Test-Path -LiteralPath $yml)) { continue }

        $raw = [System.IO.File]::ReadAllText($yml, $latin1)
        $wasCrlf = $raw.Contains("`r`n")
        $text = $raw -replace "`r`n", "`n"

        $added = @()
        $failed = $false

        # Mod versions before 2.0 inserted the block WITHOUT stages: the key is in the file, but
        # makeshift/base/established are not in it. A "key is present" check is not enough -
        # the game would show the raw string again, so such blocks are replaced.
        foreach ($site in @(
            @{ Anchor = $menuAnchor; Indent = "      "; Label = "menu" },
            @{ Anchor = $objAnchor; Indent = "    "; Label = "object" }
        )) {
            foreach ($t in $locTowers) {
                # Our own block is ALWAYS rewritten whole, never skipped because
                # the key is present. The old rule "key exists - skip" silently
                # broke on every extension: a file patched by a version with
                # three stages did not get the tier-4 branches, and the game
                # showed the raw key object.building.corpseReclaimer.fire.name.
                #
                # The block boundary is set by indentation: the header line plus all
                # following lines with a LARGER indent, plus blank ones.
                # The next building starts at the same indent and is not
                # captured.
                $deeper = $site.Indent.Length + 1
                $blockRx = "(?m)^" + [regex]::Escape($site.Indent + $t.Key) + ":\n(?:(?:[ ]{$deeper,}.*\n)|(?:\n))*"
                if ($site.Label -eq "menu") {
                    $block = "      $($t.Key):`n        text: `"$($t.Menu)`"`n"
                } else {
                    $block = Get-ObjectBlock $t
                }
                if ([regex]::IsMatch($text, $blockRx)) {
                    $existing = [regex]::Match($text, $blockRx).Value
                    if ($existing -ne $block) {
                        $text = [regex]::Replace($text, $blockRx, { $block }, 1)
                        $added += "$($t.Key) ($($site.Label), block rewritten)"
                    }
                    continue
                }

                $occurrences = ([regex]::Escape($site.Anchor) | ForEach-Object { [regex]::Matches($text, $_).Count })
                if ($occurrences -ne 1) {
                    Say "$($dir.Name): anchor for $($site.Label) block found $occurrences times, skipped - tower will show a raw key"
                    $failed = $true
                    break
                }

                $text = $text.Replace($site.Anchor, $block + $site.Anchor)
                $added += "$($t.Key) ($($site.Label))"
            }
            if ($failed) { break }
        }

        if ($failed) { continue }
        if ($added.Count -eq 0) { Say "$($dir.Name): localization already complete"; continue }

        $backup = "$yml.tilta-backup"
        if (-not (Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $yml -Destination $backup -Force }
        if ($wasCrlf) { $text = $text -replace "`n", "`r`n" }
        [System.IO.File]::WriteAllText($yml, $text, $latin1)
        Say "$($dir.Name): localization added $($added -join ', ')"
    }
}

Write-Host ""
Write-Host "Done. Launch the game as usual."
Write-Host "Settings: double-click TiltaConfig.bat in the game folder, or edit $cfgTarget"
Write-Host "  - changes apply while the game runs, no restart needed."
Write-Host "Mod log: lines starting with [tilta] in $(Join-Path $GameDir 'logs')"
Write-Host "Rollback: uninstall.bat"
