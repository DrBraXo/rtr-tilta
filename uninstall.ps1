# Tilta uninstaller for Windows: restores the vanilla Core.jar from backup.
# English-only output, see the note at the top of install.ps1.
# The mod's sprites, the configurator and tilta.properties stay in place: vanilla
# does not read them, and a reinstall overwrites them anyway (as in docs/DEVLOG.ru.md).

param(
    [string]$GameDir = ""
)

$ErrorActionPreference = "Stop"

function Say($msg) { Write-Host "  $msg" }
function Die($msg) { Write-Host ""; Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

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

Write-Host "Tilta uninstaller (Windows)"

if ($GameDir -eq "") {
    foreach ($root in Get-SteamLibraries) {
        $candidate = Join-Path $root "steamapps\common\Rise to Ruins"
        if (Test-Path -LiteralPath (Join-Path $candidate "Core.jar")) {
            $GameDir = $candidate
            break
        }
    }
}
if ($GameDir -eq "") { Die "Could not locate the game. Pass the path as an argument." }

Say "game folder: $GameDir"

$backup = Join-Path $GameDir "Core.jar.vanilla"
if (-not (Test-Path -LiteralPath $backup)) {
    Die @"
No backup at $backup
Restore through Steam: Properties -> Installed Files -> Verify integrity of game files.
"@
}

try {
    Copy-Item -LiteralPath $backup -Destination (Join-Path $GameDir "Core.jar") -Force
    Remove-Item -LiteralPath $backup -Force
} catch {
    Die @"
Cannot write to the game folder.
$_

Right-click uninstall.bat and choose "Run as administrator".
"@
}

Say "vanilla restored, backup removed"
Say "left in place (the game does not read them; delete by hand if you want):"
Say "  tilta.properties, TiltaConfig.*, tilta-settings.json, the mod's sprites under res"
Write-Host ""
Write-Host "Done."
