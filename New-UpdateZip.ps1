$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem

$projectPath = $PSScriptRoot
$packagePath = Join-Path $projectPath 'schedule_builder'
$releasePath = Join-Path $projectPath 'dist'
$null = New-Item -ItemType Directory -Path $releasePath -Force
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$zipPath = Join-Path $releasePath "ScheduleBuilder-update-$timestamp.zip"
$temporaryZipPath = "$zipPath.tmp"

$files = @(
    'Launch Schedule Builder.vbs'
    'Schedule Builder Diagnostics.bat'
    'schedule_builder_startup.py'
    'README.md'
    'pyproject.toml'
    'requirements.txt'
)
$files += Get-ChildItem -LiteralPath $packagePath -Recurse -File -Filter '*.py' |
    ForEach-Object { $_.FullName.Substring($projectPath.Length + 1) }

try {
    $archive = [System.IO.Compression.ZipFile]::Open($temporaryZipPath, 'Create')
    try {
        foreach ($file in $files) {
            $entryName = $file.Replace('\', '/')
            $sourcePath = Join-Path $projectPath $file
            $null = [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $sourcePath, $entryName)
        }
    }
    finally {
        $archive.Dispose()
    }

    Move-Item -LiteralPath $temporaryZipPath -Destination $zipPath
}
finally {
    if (Test-Path -LiteralPath $temporaryZipPath) {
        Remove-Item -LiteralPath $temporaryZipPath
    }
}

Write-Output $zipPath
