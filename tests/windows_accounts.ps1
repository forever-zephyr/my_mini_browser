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
$children = [Collections.Generic.List[Diagnostics.Process]]::new()
$users = [Security.Principal.SecurityIdentifier]::new('S-1-5-32-545')
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
function Set-FixtureAccess([string]$Path, [string[]]$Grants) {
    $full = if (Test-Path -LiteralPath $Path -PathType Container) { '(OI)(CI)F' } else { 'F' }
    icacls.exe $Path /inheritance:r /grant:r "*$($owner):$full" "*S-1-5-32-544:$full" @Grants | Out-Null
    if ($LASTEXITCODE) { throw 'Cannot prepare the test directory permissions' }
}

function Start-FixtureProcess([string]$Label, [string]$Name, [string]$Arguments, [switch]$LoadProfile) {
    $dir = Join-Path $root $Label
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.UseShellExecute = $false
    $info.FileName = Join-Path $root $Name
    $info.WorkingDirectory = $dir
    $info.Arguments = $Arguments
    $info.Domain = $env:COMPUTERNAME
    $info.UserName = $accounts[$Label].Name
    $info.Password = $passwords[$Label]
    $info.LoadUserProfile = $LoadProfile.IsPresent
    if ($LoadProfile) {
        # Leave Environment untouched. Windows must supply the new user's
        # environment instead of copying the runner's or overriding AppData.
        return [Diagnostics.Process]::Start($info)
    }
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

function Wait-FixtureProcess($Process, [string]$Label, [string]$Log, [int]$ExpectedCode = 0) {
    $path = Join-Path $root "$Label\$Log"
    if (!$Process.WaitForExit(55000)) { throw "Timeout in fixture $Label $Log" }
    if (Test-Path -LiteralPath $path) { Get-Content -LiteralPath $path -Tail 12 }
    if ($Process.ExitCode -ne $ExpectedCode) { throw "Fixture $Label $Log failed with exit $($Process.ExitCode), expected $ExpectedCode" }
    if ((Get-Acl -LiteralPath $path).GetOwner([Security.Principal.SecurityIdentifier]) -ne $accounts[$Label].SID) {
        throw 'Unexpected owner for an account test log'
    }
}

function Get-ProfileSnapshot {
    # Compare all names, ACLs and bytes in this disposable profile. Keep
    # account identifiers and file contents out of the test output.
    $items = @(Get-Item -LiteralPath $existing) + @(Get-ChildItem -LiteralPath $existing -Force -Recurse)
    foreach ($item in ($items | Sort-Object FullName)) {
        $item.FullName
        (Get-Acl -LiteralPath $item.FullName).Sddl
        if (!$item.PSIsContainer) { (Get-FileHash -LiteralPath $item.FullName).Hash }
    }
}

function Test-SharedProfile([string]$Case) {
    $snapshot = Get-ProfileSnapshot
    $children.Add((Start-FixtureProcess 'b' 'MyMiniBrowser.exe' '--check'))
    Wait-FixtureProcess $children[-1] 'b' 'gui-check.log' 16
    $report = Get-Content -Raw -LiteralPath (Join-Path $root 'b\gui-check.log')
    if ($report -notmatch 'Shared browser data' -or $report -match 'Started renderer') {
        throw "GUI did not stop at the privacy check for $Case"
    }
    if (Compare-Object $snapshot (Get-ProfileSnapshot) -SyncWindow 0 -CaseSensitive) {
        throw "Profile changed during refusal for $Case"
    }
    Write-Host "Private startup guard verified $Case without changing any profile file or ACL"
}

function Test-SharedGrant([string]$Case, [string]$Path, [string]$Sid, [string]$Rights) {
    $old = (Get-Acl -LiteralPath $Path).Sddl
    icacls.exe $Path /grant "*${Sid}:$Rights" | Out-Null
    if ($LASTEXITCODE -or (Get-Acl -LiteralPath $Path).Sddl -eq $old) { throw "Cannot set up $Case" }
    Test-SharedProfile $Case
    icacls.exe $Path /remove:g "*$Sid" | Out-Null
    if ($LASTEXITCODE -or (Get-Acl -LiteralPath $Path).Sddl -ne $old) { throw "Cannot restore $Case" }
}

function Test-PrivateDirectory([string]$Directory) {
    $access = Get-Acl -LiteralPath $Directory
    $shared = @($access.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]) |
        Where-Object { $_.IdentityReference.Value -in 'S-1-1-0','S-1-5-32-545' -and
                       $_.AccessControlType -eq 'Allow' -and ([int]$_.FileSystemRights -band 1) })
    Write-Host "New directory $(Split-Path -Leaf $Directory) protected=$($access.AreAccessRulesProtected) shared read grants=$($shared.Count)"
    return $access.AreAccessRulesProtected -and !$shared.Count
}

function Get-FixtureProfile($Account) {
    $sid = $Account.SID.Value
    $record = Get-CimInstance -ClassName Win32_UserProfile -Filter "SID = '$sid'"
    if ($record -and ($record.Special -or $record.SID -ne $sid -or
                      (Split-Path -Leaf $record.LocalPath) -ne $Account.Name)) {
        throw 'Unexpected profile for the temporary account'
    }
    return $record
}

function Test-FixtureGui([string]$Label, [switch]$LoadProfile) {
    $children.Add((Start-FixtureProcess $Label 'MyMiniBrowser.exe' "--check-http http://127.0.0.1:$Port/page" -LoadProfile:$LoadProfile))
    Wait-FixtureProcess $children[-1] $Label 'gui-check.log'
    $report = Get-Content -Raw -LiteralPath (Join-Path $root "$Label\gui-check.log")
    if ($report -notmatch 'owns the web control' -or $report -notmatch 'Exiting GUI') {
        throw 'The GUI did not complete a page lifecycle'
    }
}

function Test-LoadedProfiles {
    foreach ($label in 'a','b') {
        if (Get-FixtureProfile $accounts[$label]) { throw 'Expected a first profile load' }
        Test-FixtureGui $label -LoadProfile
    }
    $cookies = @{}
    foreach ($label in 'a','b') {
        $record = Get-FixtureProfile $accounts[$label]
        if (!$record -or ($record.Status -band 9)) { throw 'Missing, temporary or corrupt Windows profile' }
        $dir = Join-Path $record.LocalPath 'AppData\Local\MyMiniBrowser'
        $storage = Join-Path $dir 'LocalStorage'
        if (!(Test-PrivateDirectory $dir) -or !(Test-PrivateDirectory $storage)) {
            throw 'Unprotected browser directory under the Windows profile'
        }
        $cookies[$label] = Join-Path $storage 'persistent.cookies'
        $drafts = @(Get-ChildItem -LiteralPath $storage -Filter '*.localsto')
        if ($drafts.Count -ne 1) { throw 'Expected one draft under the Windows profile' }
        foreach ($item in $dir,$storage,$cookies[$label],$drafts[0].FullName) {
            if ((Get-Acl -LiteralPath $item).GetOwner([Security.Principal.SecurityIdentifier]) -ne $accounts[$label].SID) {
                throw 'Unexpected owner in the Windows profile'
            }
        }
    }
    foreach ($label in 'a','b') {
        $peer = if ($label -eq 'a') { 'b' } else { 'a' }
        $arguments = '--loaded-profile "' + $cookies[$peer] + '"'
        $children.Add((Start-FixtureProcess $label 'accounts-check.exe' $arguments -LoadProfile))
        Wait-FixtureProcess $children[-1] $label 'loaded.log'
    }
    Write-Host 'Verified both account hives, Windows profile paths, file owners and cross-account isolation'
    for ($i = 2; $i -lt $Sequence.Length; $i++) {
        Test-FixtureGui $Sequence.Substring($i,1) -LoadProfile
    }
    Write-Host 'Verified nine GUI launches with Windows-managed user profiles'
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
    # A creates both directories. B has an old profile that inherited Everyone
    # read access. Only the test harness corrects its ACL before the next run.
    $children.Add((Start-FixtureProcess 'b' 'accounts-check.exe' '--legacy'))
    Wait-FixtureProcess $children[-1] 'b' 'legacy.log'
    $existing = Join-Path $root 'b\MyMiniBrowser'
    Test-SharedProfile 'inherited Everyone on profile'
    icacls.exe $existing /inheritance:r /grant:r "*$($accounts['b'].SID):(OI)(CI)F" '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' | Out-Null
    if ($LASTEXITCODE) { throw 'Cannot make the disposable profile private' }
    $children.Add((Start-FixtureProcess 'b' 'accounts-check.exe' '--settings'))
    Wait-FixtureProcess $children[-1] 'b' 'settings.log'
    Test-SharedGrant 'shared bookmarks' (Join-Path $existing 'settings.mmb') 'S-1-5-32-545' 'R'
    Test-SharedGrant 'named peer on WebDAV metadata' (Join-Path $existing 'settings.mmb.dav') $accounts['a'].SID.Value 'R'
    # OWNER RIGHTS follows the real owner of each file, unlike a group grant.
    # The restricted page must still have no access to the host's settings.
    icacls.exe $existing /grant '*S-1-3-4:(OI)(CI)F' | Out-Null
    if ($LASTEXITCODE) { throw 'Cannot set the owner-rights fixture' }
    foreach ($file in 'settings.mmb','settings.mmb.dav') {
        $acl = Get-Acl -LiteralPath (Join-Path $existing $file)
        if ($acl.GetOwner([Security.Principal.SecurityIdentifier]) -ne $accounts['b'].SID -or
            !($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]) |
                Where-Object { $_.IdentityReference.Value -eq 'S-1-3-4' -and $_.IsInherited })) {
            throw 'Missing inherited OWNER RIGHTS on host data'
        }
    }
    # The same OWNER RIGHTS entry should no longer be accepted when the
    # file belongs to the other account. Keep the grant list identical.
    $metadata = Join-Path $existing 'settings.mmb.dav'
    # Compare two descriptors produced by the same owner-setting operation.
    # Confirm the ACL itself stays identical across both owner changes.
    icacls.exe $metadata /setowner "*$($accounts['b'].SID)" | Out-Null
    if ($LASTEXITCODE) { throw 'Cannot initialize the test file owner' }
    $originalMetadata = Get-Acl -LiteralPath $metadata
    $access = [Security.AccessControl.AccessControlSections]::Access
    $identity = [Security.Principal.SecurityIdentifier]
    $originalAccess = $originalMetadata.GetSecurityDescriptorSddlForm($access)
    icacls.exe $metadata /setowner "*$($accounts['a'].SID)" | Out-Null
    $foreign = Get-Acl -LiteralPath $metadata
    if ($LASTEXITCODE -or $foreign.GetOwner($identity) -ne $accounts['a'].SID) {
        throw 'Cannot set a different owner on the disposable file'
    }
    if ($foreign.GetSecurityDescriptorSddlForm($access) -cne $originalAccess) {
        throw 'Changing the owner also changed access rules'
    }
    Test-SharedProfile 'OWNER RIGHTS with a different actual owner'
    icacls.exe $metadata /setowner "*$($accounts['b'].SID)" | Out-Null
    $restored = Get-Acl -LiteralPath $metadata
    Write-Host 'Metadata restore status' $LASTEXITCODE 'owner' ($restored.GetOwner($identity) -eq $accounts['b'].SID) 'group' ($restored.GetGroup($identity) -eq $originalMetadata.GetGroup($identity)) 'ACL' ($restored.GetSecurityDescriptorSddlForm($access) -ceq $originalAccess)
    if ($LASTEXITCODE -or $restored.Sddl -cne $originalMetadata.Sddl) {
        throw 'Cannot restore the original owner on the disposable file'
    }
    $savedSettings = Get-ProfileSnapshot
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
            $site = Join-Path $existing 'LocalStorage'
            $drafts = @(Get-ChildItem -LiteralPath $site -Filter '*.localsto')
            if ($drafts.Count -ne 1) { throw 'Expected a single browser-generated draft' }
            Test-SharedGrant 'site directory add-file grant' $site 'S-1-5-32-545' '(WD)'
            Test-SharedGrant 'persistent preferences' (Join-Path $site 'persistent.cookies') 'S-1-5-11' 'R'
            Test-SharedGrant 'named peer on draft' $drafts[0].FullName $accounts['a'].SID.Value 'R'
            Test-SharedGrant 'website lock' (Join-Path $site '.mmb-data.lock') 'S-1-1-0' 'R'
            Test-SharedGrant 'cookie lock' (Join-Path $site '.mmb-cookies.lock') 'S-1-5-32-545' 'R'
            $checks = foreach ($dir in 'a\MyMiniBrowser','a\MyMiniBrowser\LocalStorage','b\MyMiniBrowser\LocalStorage') {
                Test-PrivateDirectory (Join-Path $root $dir)
            }
            if ($checks -contains $false) { throw 'New browser directories inherited shared access' }
            Write-Host 'Both GUI profiles saved and reopened. Starting parallel account checks'
            foreach ($label in 'a','b') {
                $children.Add((Start-FixtureProcess $label 'accounts-check.exe' '--host'))
            }
            Wait-FixtureProcess $children[-2] 'a' 'account.log'
            Wait-FixtureProcess $children[-1] 'b' 'account.log'
        }
        $label = $Sequence.Substring($i,1)
        Write-Host "Starting GUI $i account $label"
        Test-FixtureGui $label
    }
    if (Compare-Object $savedSettings (Get-ProfileSnapshot) -CaseSensitive | Where-Object SideIndicator -eq '<=') {
        throw 'Original settings or grants changed after correcting sharing'
    }
    Write-Host 'Verified nine fresh GUI launches under two distinct non-administrator accounts'
    Test-LoadedProfiles
} finally {
    foreach ($child in $children) {
        if (!$child.HasExited) { $child.Kill($true); $child.WaitForExit(10000) | Out-Null }
        $child.Dispose()
    }
    $cleanupFailed = $false
    foreach ($account in $accounts.Values) {
        try {
            $deadline = [DateTime]::UtcNow.AddSeconds(30)
            $record = Get-FixtureProfile $account
            while ($record.Loaded -and [DateTime]::UtcNow -lt $deadline) {
                Start-Sleep -Milliseconds 500
                $record = Get-FixtureProfile $account
            }
            if ($record.Loaded) { throw 'Temporary user profile still loaded' }
            if ($record) {
                Remove-CimInstance -InputObject $record
                if ((Get-FixtureProfile $account) -or (Test-Path -LiteralPath $record.LocalPath)) {
                    throw 'Temporary user profile still exists'
                }
            }
        } catch {
            Write-Warning 'Could not remove a temporary Windows profile'
            $cleanupFailed = $true
        }
        Remove-LocalUser -SID $account.SID -ErrorAction Continue
    }
    foreach ($item in $passwords.Values) { $item.Dispose() }
    Remove-Item -LiteralPath $root -Recurse -Force
    foreach ($account in $accounts.Values) {
        if (Get-LocalUser -SID $account.SID -ErrorAction SilentlyContinue) { throw 'Test account remains' }
    }
    if ($cleanupFailed) { throw 'Temporary profile cleanup failed' }
    Write-Host 'Removed temporary test accounts and data including Windows-managed profiles'
}
