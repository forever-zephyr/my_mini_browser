# Create a small, private image. Never select an existing disk by number or letter.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'Requires a disposable Windows Actions runner'
}
$directory = New-Item -ItemType Directory -Path (Join-Path $env:RUNNER_TEMP ([guid]::NewGuid().ToString()))
$image = Join-Path $directory.FullName 'profile.vhdx'
$script = Join-Path $directory.FullName 'create.txt'
try {
    Set-Content -LiteralPath $script -Encoding ascii -Value "create vdisk file=`"$image`" maximum=128 type=expandable"
    diskpart.exe /s $script
    if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $image -PathType Leaf)) {
        throw 'Failed to create the empty image'
    }
    $mounted = Mount-DiskImage -ImagePath $image -PassThru
    $disk = $mounted | Get-Disk
    if ($mounted.ImagePath -ne $image -or !$mounted.Attached -or @($disk).Count -ne 1 -or
        $disk.Size -ne 128MB -or $disk.IsBoot -or $disk.IsSystem -or $disk.PartitionStyle -ne 'RAW') {
        throw 'Expected only the new 128 MiB raw image'
    }
    $partition = $disk | Initialize-Disk -PartitionStyle MBR -PassThru |
        New-Partition -UseMaximumSize -AssignDriveLetter
    $volume = $partition | Format-Volume -FileSystem NTFS -NewFileSystemLabel 'MMB-Test' -Confirm:$false
    if (!$volume.DriveLetter -or $volume.FileSystemLabel -ne 'MMB-Test' -or $volume.Size -gt 128MB) {
        throw 'Unexpected test volume'
    }
    $mount = New-Item -ItemType Directory -Path (Join-Path $directory.FullName 'volume')
    $partition | Add-PartitionAccessPath -AccessPath $mount.FullName
    $env:MMB_TEST_VOLUME = $mount.FullName
    python tests/windows_ui.py MyMiniBrowser.exe diskfull
    if ($LASTEXITCODE -ne 0) { throw 'NTFS storage check failed' }
} finally {
    if ($mount) {
        $partition | Remove-PartitionAccessPath -AccessPath $mount.FullName -ErrorAction Continue
        Remove-Item -LiteralPath $mount.FullName
    }
    if ($mounted) { Dismount-DiskImage -ImagePath $image | Out-Null }
    if (Test-Path -LiteralPath $image) { Remove-Item -LiteralPath $image }
    Remove-Item -LiteralPath $script
    Remove-Item -LiteralPath $directory.FullName
}
