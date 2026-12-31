# The text menu. The window (window.ps1) offers the same choices; both are built from common.ps1.
# Each page is drawn whole on a cleared screen, with where you are at the top and Back at the bottom.
# Kept to plain ASCII and Windows PowerShell 5.1, which every Windows PC has.
param([string]$Action = "")
. "$PSScriptRoot\common.ps1"

function Say([string]$Text, [string]$Color = "Gray") { Write-Host $Text -ForegroundColor $Color }

function Show-Page([string[]]$Path) {
    try { Clear-Host } catch { }                         # (no screen to clear when the output is a file)
    Say ""
    Say ("  " + ((@("FLOOD RISK") + $Path) -join "  >  ")) White
    Say ("  " + "-" * 62) DarkGray
}

# Asks for one of $Count choices. Gives back its number, "b" (back) or "q" (quit). Anything else: asks again.
function Read-Choice([int]$Count, [bool]$Back = $true) {
    Say ""
    if ($Back) { Say "   B. Back" }
    Say "   Q. Quit"
    Say ""
    while ($true) {
        $c = Read-Host "  Your choice"
        if ($null -eq $c) { return "q" }                 # the input has ended
        $c = $c.Trim().ToLower()
        $n = 0
        if ($c -eq "q" -or ($Back -and $c -eq "b")) { return $c }
        if ([int]::TryParse($c, [ref]$n) -and $n -ge 1 -and $n -le $Count) { return $n }
        Say ("  Type a number from 1 to $Count" + $(if ($Back) { ", B or Q." } else { " or Q." })) Yellow
    }
}

function Test-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Say $NoDocker Red; return $false }
    $out = docker @InfoArgs 2>$null
    if ($LASTEXITCODE -ne 0 -or -not (Read-Memory "$out")) { Say $DockerStopped Red; return $false }
    return $true
}

function Build-Image {
    Say $Preparing
    docker @BuildArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { Say $BuildFailed Red; return $false }
    return $true
}

# Sets $script:Code to the script's result (0 = fine).
function Invoke-Model([string[]]$Command) {
    $a = Get-ModelArgs $Command
    docker @a
    $script:Code = $LASTEXITCODE
}

function Update-Running {
    $script:Running = $null
    $ids = @(docker @PsArgs 2>$null)
    if ($LASTEXITCODE -ne 0) { return }
    if ($ids.Count -eq 0) { $script:Running = @(); return }
    $a = Get-InspectArgs $ids
    $lines = docker @a 2>$null
    if ($LASTEXITCODE -eq 0) { Read-Running $lines }
}

function Select-Area([bool]$Archived) {
    Update-Running
    $a = Get-ModelArgs $ListCommand
    $areas = @(Read-Areas (docker @a) | Where-Object { $_.Archived -eq $Archived })
    if ($areas.Count -eq 0) { Say $(if ($Archived) { "  No town is archived." } else { "  No areas found." }) Yellow; return $null }
    for ($i = 0; $i -lt $areas.Count; $i++) {
        Say ("  {0,2}. {1}  -  {2}" -f ($i + 1), $areas[$i].Place, $areas[$i].State)
    }
    $pick = Read-Choice $areas.Count
    if ($pick -eq "q") { exit 0 }
    if ($pick -eq "b") { $script:Pause = $false; return $null }
    return $areas[$pick - 1]
}

function New-Area {
    if (-not (Test-Names)) {
        Say $NamesIntro
        Invoke-Model $NamesCommand
        if ($script:Code -ne 0) { return }
    }
    $place = "$(Read-Host "  Town, village or township (B = back)")".Trim()
    if (-not $place -or $place -eq "b") { $script:Pause = $false; return }
    while ($true) {
        $state = "$(Read-Host "  State: PA, NY, NJ or CT (B = back)")".Trim().ToUpper()
        if (-not $state -or $state -eq "B") { $script:Pause = $false; return }
        if ($States -contains $state) { break }
        Say "  Please give PA, NY, NJ or CT." Yellow
    }
    $county = ""
    while ($true) {
        $a = Get-ModelArgs (Get-NewAreaCommand $place $state $county)
        $out = @(docker @a 2>&1 | ForEach-Object { "$_" })
        $code = $LASTEXITCODE
        $new = Read-NewArea $out
        $new.Text | ForEach-Object { Say $_ }
        if ($code -ne 3 -or $county) { break }           # 3: several places of that name
        $county = "$(Read-Host "  Which county (B = back)")".Trim()
        if (-not $county -or $county -eq "b") { $script:Pause = $false; return }
    }
    if ($code -ne 0) { return }
    if ((Read-Host "$RunNow (y/n)") -eq "y") {
        Start-Choice (Get-Choice "run") ([pscustomobject]@{ Name = $new.Name; Place = $place; State = "" })
    }
}

function Start-Choice($Item, $Town) {
    $script:Code = 0
    if ($Item.Needs -eq "place") { New-Area; return }
    if (-not $Town -and $Item.Needs) {
        $Town = Select-Area ($Item.Needs -eq "archived")
        if (-not $Town) { return }
    }
    if ($Item.Show) { Say (& $Item.Show $Town); return }
    if ($Item.Check) { Update-Running }
    $why = Get-Blocker $Item $Town
    if ($why) { Say $why Yellow; $script:Code = 1; return }
    $ask = if ($Item.Ask) { & $Item.Ask $Town } else { "" }
    if ($ask) {
        Say ""
        if ((Read-Host "$ask (y/n)") -ne "y") { Say "Nothing was changed."; return }
    }
    $job = & $Item.Job $Town
    if ($job.Intro) { Say $job.Intro White }
    if ($job.Awake) { Set-Awake $true }
    Invoke-Model $job.Command
    if ($job.Awake) { Set-Awake $false }
    if ($script:Code -ne 0) { Say $job.Bad Yellow; return }
    Say $job.Good Green
    if ($Item.After) { Say (& $Item.After $Town) }
}

if (-not (Test-Docker)) { exit 1 }
if (-not (Build-Image)) { exit 1 }
if ($Action -eq "download") { Start-Choice (Get-Choice "download"); exit $script:Code }

$section = $null
while ($true) {
    if (-not $section) {
        Show-Page @()
        for ($i = 0; $i -lt $Sections.Count; $i++) {
            Say "   $($i + 1). $($Sections[$i].Title)" White
            Say "      $($Sections[$i].Detail)"
        }
        Say ""
        Say "  Screening tool only: it shows where to look first. Not for safety," DarkGray
        Say "  insurance or construction decisions on its own." DarkGray
        $c = Read-Choice $Sections.Count $false
        if ($c -eq "q") { exit 0 }
        $section = $Sections[$c - 1]
        continue
    }
    Show-Page @($section.Title)
    $items = Get-SectionItems $section.Id
    for ($i = 0; $i -lt $items.Count; $i++) {
        $note = if ($items[$i].Note) { "  ($($items[$i].Note))" } else { "" }
        Say "   $($i + 1). $($items[$i].Title)$note"
    }
    $c = Read-Choice $items.Count
    if ($c -eq "q") { exit 0 }
    if ($c -eq "b") { $section = $null; continue }
    $item = $items[$c - 1]
    Show-Page @($section.Title, $item.Title)
    Say "  $($item.Detail)"
    Say ""
    $script:Pause = $true                                # leave what was said on the screen until it is read
    Start-Choice $item
    if ($script:Pause) {
        Say ""
        [void](Read-Host "  Press Enter to go back to $($section.Title)")
    }
}
