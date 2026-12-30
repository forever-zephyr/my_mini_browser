param([int]$Port, [string]$Sequence)
$ErrorActionPreference = 'Stop'
if ($env:TEST_RUNNER -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or
    $env:GITHUB_EVENT_NAME -ne 'workflow_dispatch' -or $env:GITHUB_REF -ne 'refs/heads/main' -or
    $Port -lt 1 -or $Port -gt 65535 -or $Sequence -notmatch '^abab[ab]+$') {
    throw 'This fixture requires a disposable hosted Windows runner on main'
}
$root = (New-Item -ItemType Directory -Path (Join-Path $env:RUNNER_TEMP ([guid]::NewGuid().ToString('N')))).FullName
$accounts = @{}
$passwords = @{}
$children = @()
$users = [Security.Principal.SecurityIdentifier]::new('S-1-5-32-545')
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
function Set-FixtureAccess([string]$Path, [string[]]$Grants) {
    $full = if (Test-Path -LiteralPath $Path -PathType Container) { '(OI)(CI)F' } else { 'F' }
    icacls.exe $Path /inheritance:r /grant:r "*$($owner):$full" "*S-1-5-32-544:$full" @Grants | Out-Null
    if ($LASTEXITCODE) { throw 'Cannot prepare the test directory permissions' }
}

function Start-FixtureProcess([string]$Label, [string]$Name, [string]$Arguments) {
    $dir = Join-Path $root $Label
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.UseShellExecute = $false
    $info.FileName = Join-Path $root $Name
    $info.WorkingDirectory = $dir
    $info.Arguments = $Arguments
    $info.Domain = $env:COMPUTERNAME
    $info.UserName = $accounts[$Label].Name
    $info.Password = $passwords[$Label]
    $info.LoadUserProfile = $false
    $info.Environment.Clear()
    foreach ($key in 'SystemRoot','WINDIR','SystemDrive','ProgramData','ProgramFiles','CommonProgramFiles','COMPUTERNAME') {
        $info.Environment[$key] = [Environment]::GetEnvironmentVariable($key)
    }
    foreach ($key in 'LOCALAPPDATA','APPDATA','USERPROFILE','TMP','TEMP') { $info.Environment[$key] = $dir }
    $info.Environment['PATH'] = [Environment]::GetEnvironmentVariable('Path','Machine')
    $info.Environment['USERNAME'] = $info.UserName
    $info.Environment['MMB_TEST_USER'] = $info.UserName
    return [Diagnostics.Process]::Start($info)
}

function Wait-FixtureProcess($Process, [string]$Label, [string]$Log) {
    $path = Join-Path $root "$Label\$Log"
    if (!$Process.WaitForExit(55000)) { throw "Timeout in fixture $Label $Log" }
    if (Test-Path -LiteralPath $path) { Get-Content -LiteralPath $path -Tail 12 }
    if ($Process.ExitCode -ne 0) { throw "Fixture $Label $Log failed with exit $($Process.ExitCode)" }
    if ((Get-Acl -LiteralPath $path).GetOwner([Security.Principal.SecurityIdentifier]) -ne $accounts[$Label].SID) {
        throw 'Unexpected owner for an account test log'
    }
}

function Test-PrivateDirectory([string]$Directory) {
    $access = Get-Acl -LiteralPath $Directory
    $shared = @($access.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]) |
        Where-Object { $_.IdentityReference.Value -in 'S-1-1-0','S-1-5-32-545' -and
                       $_.AccessControlType -eq 'Allow' -and ([int]$_.FileSystemRights -band 1) })
    Write-Host "New directory $(Split-Path -Leaf $Directory) protected=$($access.AreAccessRulesProtected) shared read grants=$($shared.Count)"
    return $access.AreAccessRulesProtected -and !$shared.Count
}

try {
    Set-FixtureAccess $root @('*S-1-5-32-545:(OI)(CI)RX')
    Copy-Item -LiteralPath '.\MyMiniBrowser.exe','.\accounts-check.exe' -Destination $root
    foreach ($label in 'a','b') {
        $name = 'mmb' + [guid]::NewGuid().ToString('N').Substring(0,12)
        $passwords[$label] = ConvertTo-SecureString ('aZ9!' + [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(24))) -AsPlainText -Force
        $user = New-LocalUser -Name $name -Password $passwords[$label] -AccountExpires (Get-Date).AddHours(1)
        $accounts[$label] = $user
        if (!(Get-LocalGroupMember -SID $users | Where-Object { $_.SID -eq $user.SID })) {
            Add-LocalGroupMember -SID $users -Member $user
        }
        $dir = New-Item -ItemType Directory -Path (Join-Path $root $label)
        $group = if ($label -eq 'a') { 'S-1-5-32-545' } else { 'S-1-1-0' }
        Set-FixtureAccess $dir.FullName @("*$($user.SID):(OI)(CI)F", "*$($group):(OI)(CI)RX")
        $private = Join-Path $dir.FullName 'private.txt'
        Set-Content -LiteralPath $private -Value $label -Encoding ascii -NoNewline
        Set-FixtureAccess $private @("*$($user.SID):R")
        Set-Content -LiteralPath (Join-Path $dir.FullName 'visible.txt') -Value $label -Encoding ascii -NoNewline
    }
    # A creates both directories. B already has a profile with an inherited
    # Everyone read grant. Preserve it and protect the new website directory.
    $existing = (New-Item -ItemType Directory -Path (Join-Path $root 'b\MyMiniBrowser')).FullName
    $before = (Get-Acl -LiteralPath $existing).Sddl
    # Both hosts can read these records by individual grants, without a Users ACE.
    foreach ($label in 'a','b') {
        $peer = if ($label -eq 'a') { 'b' } else { 'a' }
        $dir = New-Item -ItemType Directory -Path (Join-Path $root "pair-$label")
        Set-FixtureAccess $dir.FullName @("*$($accounts[$label].SID):(OI)(CI)F", "*$($accounts[$peer].SID):(OI)(CI)RX")
    }
    foreach ($group in 'S-1-5-32-545','S-1-1-0') {
        $sample = Join-Path $root "$group.txt"
        Set-Content -LiteralPath $sample -Value 's' -Encoding ascii -NoNewline
        Set-FixtureAccess $sample @("*$($group):M")
    }
    for ($i = 0; $i -lt $Sequence.Length; $i++) {
        if ($i -eq 4) {
            if ((Get-Acl -LiteralPath $existing).Sddl -ne $before) { throw 'Existing profile permissions changed' }
            $checks = foreach ($dir in 'a\MyMiniBrowser','a\MyMiniBrowser\LocalStorage','b\MyMiniBrowser\LocalStorage') {
                Test-PrivateDirectory (Join-Path $root $dir)
            }
            if ($checks -contains $false) { throw 'New browser directories inherited shared access' }
            Write-Host 'Both GUI profiles saved and reopened. Starting parallel account checks'
            foreach ($label in 'a','b') {
                $children += Start-FixtureProcess $label 'accounts-check.exe' '--host'
            }
            Wait-FixtureProcess $children[-2] 'a' 'account.log'
            Wait-FixtureProcess $children[-1] 'b' 'account.log'
        }
        $label = $Sequence.Substring($i,1)
        Write-Host "Starting GUI $i account $label"
        $children += Start-FixtureProcess $label 'MyMiniBrowser.exe' "--check-http http://127.0.0.1:$Port/page"
        Wait-FixtureProcess $children[-1] $label 'gui-check.log'
        $report = Get-Content -Raw -LiteralPath (Join-Path $root "$label\gui-check.log")
        if ($report -notmatch 'owns the web control' -or $report -notmatch 'Exiting GUI') {
            throw 'The GUI did not complete a page lifecycle'
        }
    }
    Write-Host 'Verified nine fresh GUI launches under two distinct non-administrator accounts'
} finally {
    foreach ($child in $children) {
        if (!$child.HasExited) { $child.Kill($true); $child.WaitForExit(10000) | Out-Null }
        $child.Dispose()
    }
    foreach ($account in $accounts.Values) {
        Remove-LocalUser -SID $account.SID -ErrorAction Continue
    }
    foreach ($item in $passwords.Values) { $item.Dispose() }
    Remove-Item -LiteralPath $root -Recurse -Force
    foreach ($account in $accounts.Values) {
        if (Get-LocalUser -SID $account.SID -ErrorAction SilentlyContinue) { throw 'Test account remains' }
    }
    Write-Host 'Removed temporary test accounts and data'
}
