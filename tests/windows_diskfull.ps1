# Create a small, private image. Never select an existing disk by number or letter.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'Requires a disposable Windows Actions runner'
}
$directory = New-Item -ItemType Directory -Path (Join-Path $env:RUNNER_TEMP ([guid]::NewGuid().ToString()))
$image = Join-Path $directory.FullName 'profile.vhdx'
$script = Join-Path $directory.FullName 'create.txt'
try {
    # The attached image has its own access check, independent of NTFS.
    # Restrict the test device to the system, administrators and this logon.
    # This does not change the backing file or the browser's storage ACLs.
    $logon = (whoami.exe /logonid | Out-String).Trim()
    if ($logon -notmatch '^S-1-5-5-\d+-\d+$') { throw 'Expected the current logon group' }
    # Atomic file replacement also opens the temporary file with DELETE.
    $access = "D:P(A;;GA;;;SY)(A;;GA;;;BA)(A;;GRGWSD;;;$logon)S:(ML;;NW;;;LW)"
    Set-Content -LiteralPath $script -Encoding ascii -Value @(
        "create vdisk file=`"$image`" maximum=128 type=expandable",
        "select vdisk file=`"$image`"",
        "attach vdisk sd=$access"
    )
    diskpart.exe /s $script
    if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $image -PathType Leaf)) {
        throw 'Failed to create the empty image'
    }
    $mounted = Get-DiskImage -ImagePath $image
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
