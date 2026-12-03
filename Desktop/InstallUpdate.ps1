$ErrorActionPreference = 'Stop'
$config = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($payload)) | ConvertFrom-Json
$installed = [Collections.Generic.List[string]]::new()
$backedUp = [Collections.Generic.List[string]]::new()
$restart = $false
try {
    $old = Get-Process -Id $config.ProcessId -ErrorAction SilentlyContinue
    if ($old -and !$old.WaitForExit(30000)) { throw 'Jarvis did not close in time.' }
    $restart = $true
    foreach ($file in Get-ChildItem -LiteralPath $config.Stage -Recurse -File) {
        $relative = $file.FullName.Substring($config.Stage.Length + 1)
        $target = Join-Path $config.Install $relative
        $backup = Join-Path $config.Backup $relative
        foreach ($folder in @((Split-Path -Parent $target), (Split-Path -Parent $backup))) {
            [IO.Directory]::CreateDirectory($folder) | Out-Null
        }
        if ([IO.File]::Exists($target)) {
            [IO.File]::Move($target, $backup)
            $backedUp.Add($relative)
        }
        [IO.File]::Move($file.FullName, $target)
        $installed.Add($relative)
    }
} catch {
    $failure = $_.Exception.Message
    try {
        foreach ($relative in $installed) { [IO.File]::Delete((Join-Path $config.Install $relative)) }
        foreach ($relative in $backedUp) {
            [IO.File]::Move((Join-Path $config.Backup $relative), (Join-Path $config.Install $relative))
        }
    } catch {
        $restart = $false
        $failure += [Environment]::NewLine + 'Rollback could not finish. Backup: ' + $config.Backup
    }
    Add-Type -AssemblyName System.Windows.Forms
    [Windows.Forms.MessageBox]::Show($failure, 'Jarvis update') | Out-Null
}
if ($restart) {
    Start-Process -FilePath (Join-Path $config.Install 'Jarvis.exe') -WorkingDirectory $config.Install
    Remove-Item -LiteralPath $config.Work -Force -Recurse -ErrorAction SilentlyContinue
}
