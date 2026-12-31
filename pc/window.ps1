# The window behind START-HERE.bat: the same choices as the text menu (floodrisk.ps1), built from common.ps1.
# Colours are those of the planner's map (floodrisk/map_template.html).
# Kept to plain ASCII and Windows PowerShell 5.1, which every Windows PC has. Nothing to install.
#
# How it stays responsive: every Docker command is a separate process. A timer looks at it ten times a second,
# shows what it printed, and when it ends calls the next step. Only one runs at a time.

try {
. "$PSScriptRoot\common.ps1"
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase

[xml]$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Flood risk" Width="1120" Height="760" MinWidth="860" MinHeight="600" WindowStartupLocation="CenterScreen"
        Background="White" FontFamily="Segoe UI" FontSize="14" Foreground="#1b1b1b" UseLayoutRounding="True">
  <Window.Resources>
    <SolidColorBrush x:Key="Muted" Color="#5f6368"/>
    <SolidColorBrush x:Key="Line" Color="#dadce0"/>
    <SolidColorBrush x:Key="Accent" Color="#1f5f8b"/>
    <Style TargetType="Button">
      <Setter Property="Background" Value="White"/>
      <Setter Property="Foreground" Value="{StaticResource Accent}"/>
      <Setter Property="FontWeight" Value="SemiBold"/>
      <Setter Property="Padding" Value="16,8"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="FocusVisualStyle" Value="{x:Null}"/>
      <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
        <Border x:Name="b" Background="{TemplateBinding Background}" BorderBrush="{StaticResource Accent}" BorderThickness="1"
                CornerRadius="6" Padding="{TemplateBinding Padding}">
          <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
        </Border>
        <ControlTemplate.Triggers>
          <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="Opacity" Value="0.85"/></Trigger>
          <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="#1b1b1b"/></Trigger>
          <Trigger Property="IsEnabled" Value="False"><Setter TargetName="b" Property="Opacity" Value="0.4"/></Trigger>
        </ControlTemplate.Triggers>
      </ControlTemplate></Setter.Value></Setter>
    </Style>
    <Style x:Key="Tile" TargetType="Button">
      <Setter Property="AutomationProperties.Name" Value="{Binding Title}"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Margin" Value="0,0,12,12"/>
      <Setter Property="Width" Value="390"/>
      <Setter Property="FocusVisualStyle" Value="{x:Null}"/>
      <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
        <Border x:Name="b" Background="White" BorderBrush="{StaticResource Line}" BorderThickness="1" CornerRadius="8" Padding="18,14">
          <DockPanel>
            <TextBlock Text="{Binding Glyph}" FontFamily="Segoe Fluent Icons, Segoe MDL2 Assets" FontSize="26" Width="46" DockPanel.Dock="Left"
                       Foreground="{StaticResource Accent}" VerticalAlignment="Center"/>
            <StackPanel VerticalAlignment="Center">
              <TextBlock Text="{Binding Title}" FontSize="16" FontWeight="SemiBold" TextWrapping="Wrap"/>
              <TextBlock Text="{Binding Note}" Foreground="{StaticResource Muted}" TextWrapping="Wrap" Margin="0,2,0,0"/>
            </StackPanel>
          </DockPanel>
        </Border>
        <ControlTemplate.Triggers>
          <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="{StaticResource Accent}"/>
            <Setter TargetName="b" Property="Background" Value="#f3f8fb"/></Trigger>
          <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="#1b1b1b"/></Trigger>
        </ControlTemplate.Triggers>
      </ControlTemplate></Setter.Value></Setter>
    </Style>
    <Style x:Key="Card" TargetType="ListBoxItem">
      <Setter Property="AutomationProperties.Name" Value="{Binding Label}"/>
      <Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Margin" Value="0,0,0,5"/>
      <Setter Property="HorizontalContentAlignment" Value="Stretch"/>
      <Setter Property="FocusVisualStyle" Value="{x:Null}"/>
      <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="ListBoxItem">
        <Border x:Name="b" Background="White" BorderBrush="{StaticResource Line}" BorderThickness="1" CornerRadius="6" Padding="10,7">
          <ContentPresenter/>
        </Border>
        <ControlTemplate.Triggers>
          <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="{StaticResource Accent}"/></Trigger>
          <Trigger Property="IsSelected" Value="True">
            <Setter TargetName="b" Property="Background" Value="{StaticResource Accent}"/>
            <Setter TargetName="b" Property="BorderBrush" Value="{StaticResource Accent}"/>
            <Setter Property="Foreground" Value="White"/>
          </Trigger>
          <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="#1b1b1b"/></Trigger>
        </ControlTemplate.Triggers>
      </ControlTemplate></Setter.Value></Setter>
    </Style>
    <Style TargetType="ListBox">
      <Setter Property="Background" Value="Transparent"/>
      <Setter Property="BorderThickness" Value="0"/>
      <Setter Property="Padding" Value="0"/>
      <Setter Property="ItemContainerStyle" Value="{StaticResource Card}"/>
      <Setter Property="ScrollViewer.HorizontalScrollBarVisibility" Value="Disabled"/>
    </Style>
  </Window.Resources>
  <DockPanel>
    <Border DockPanel.Dock="Top" Background="#fafafa" BorderBrush="{StaticResource Line}" BorderThickness="0,0,0,1" Padding="22,12">
      <DockPanel>
        <StackPanel DockPanel.Dock="Right" Orientation="Horizontal">
          <Button x:Name="TextMenu" Content="Text menu" Margin="0,0,8,0"/>
          <Button x:Name="Quit" Content="Quit"/>
        </StackPanel>
        <Button x:Name="Back" DockPanel.Dock="Left" Margin="0,0,16,0" ToolTip="Back (Esc)" AutomationProperties.Name="Back">
          <StackPanel Orientation="Horizontal">
            <TextBlock Text="&#xE72B;" FontFamily="Segoe Fluent Icons, Segoe MDL2 Assets" VerticalAlignment="Center" Margin="0,0,8,0"/>
            <TextBlock Text="Back"/>
          </StackPanel>
        </Button>
        <TextBlock x:Name="Path" VerticalAlignment="Center" Foreground="{StaticResource Muted}" TextTrimming="CharacterEllipsis"/>
      </DockPanel>
    </Border>
    <Border DockPanel.Dock="Bottom" Background="#fff4e5" Padding="22,7">
      <TextBlock TextWrapping="Wrap" FontSize="12.5"><Bold>Screening tool only.</Bold> It shows where to look first. Not for safety, insurance or construction decisions on its own.</TextBlock>
    </Border>
    <Border DockPanel.Dock="Bottom" Background="#fafafa" BorderBrush="{StaticResource Line}" BorderThickness="0,1,0,0" Padding="22,10">
      <DockPanel>
        <StackPanel DockPanel.Dock="Right" Orientation="Horizontal" VerticalAlignment="Center">
          <Button x:Name="ShowJob" Content="Show progress" Margin="10,0,0,0"/>
          <Button x:Name="Retry" Content="Try again" Margin="10,0,0,0"/>
          <Button x:Name="Stop" Content="Stop" Margin="10,0,0,0" MinWidth="80"/>
        </StackPanel>
        <StackPanel VerticalAlignment="Center">
          <TextBlock x:Name="Status" TextWrapping="Wrap" AutomationProperties.LiveSetting="Polite"/>
          <ProgressBar x:Name="Bar" Height="6" Foreground="{StaticResource Accent}" Background="#e4e7ea" BorderThickness="0" Margin="0,6,0,0"/>
        </StackPanel>
      </DockPanel>
    </Border>
    <DockPanel Margin="22,18,22,14">
      <StackPanel DockPanel.Dock="Top">
        <TextBlock x:Name="Title" FontSize="24" FontWeight="Bold" TextWrapping="Wrap"/>
        <TextBlock x:Name="Detail" TextWrapping="Wrap" Foreground="{StaticResource Muted}" Margin="0,4,0,16"/>
      </StackPanel>
      <ScrollViewer x:Name="TilePage" VerticalScrollBarVisibility="Auto" Focusable="False">
        <WrapPanel x:Name="Tiles" MaxWidth="820" HorizontalAlignment="Left" Margin="0,0,-12,0"/>
      </ScrollViewer>
    <Grid x:Name="TaskPage">
      <Grid.RowDefinitions><RowDefinition Height="0"/><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/><RowDefinition Height="*"/></Grid.RowDefinitions>
      <Grid Grid.Row="1">
        <ListBox x:Name="Towns" MaxHeight="232" Margin="0,0,0,7" AutomationProperties.Name="Towns">
          <ListBox.ItemTemplate><DataTemplate>
            <DockPanel>
              <TextBlock Text="{Binding State}" DockPanel.Dock="Right" FontSize="12.5" Margin="12,0,0,0" VerticalAlignment="Center"/>
              <TextBlock Text="{Binding Place}" FontWeight="SemiBold" TextTrimming="CharacterEllipsis"/>
            </DockPanel>
          </DataTemplate></ListBox.ItemTemplate>
        </ListBox>
        <TextBlock x:Name="NoTowns" Foreground="{StaticResource Muted}" Margin="0,0,0,12"/>
        <StackPanel x:Name="PlaceForm" Orientation="Horizontal" Margin="0,0,0,12">
          <StackPanel Margin="0,0,12,0">
            <TextBlock Text="Town, village or township" FontSize="12.5" Foreground="{StaticResource Muted}" Margin="0,0,0,3"/>
            <TextBox x:Name="Place" Width="270" Padding="6" AutomationProperties.Name="Town, village or township"/>
          </StackPanel>
          <StackPanel Margin="0,0,12,0">
            <TextBlock Text="State" FontSize="12.5" Foreground="{StaticResource Muted}" Margin="0,0,0,3"/>
            <ComboBox x:Name="State" Width="80" Padding="6" AutomationProperties.Name="State"/>
          </StackPanel>
          <StackPanel x:Name="CountyForm">
            <TextBlock Text="Which county?" FontSize="12.5" Foreground="{StaticResource Muted}" Margin="0,0,0,3"/>
            <ComboBox x:Name="County" Width="170" Padding="6" AutomationProperties.Name="Which county"/>
          </StackPanel>
        </StackPanel>
      </Grid>
      <Button x:Name="Go" Grid.Row="2" HorizontalAlignment="Left" Margin="0,0,0,16" Background="{StaticResource Accent}" Foreground="White"
              MinWidth="150" IsDefault="True"/>
      <Border x:Name="OutputBox" Grid.Row="3" BorderBrush="{StaticResource Line}" BorderThickness="1" CornerRadius="6" Background="#fafafa" Padding="4">
        <TextBox x:Name="Output" IsReadOnly="True" BorderThickness="0" Background="Transparent" FontFamily="Consolas" FontSize="13"
                 VerticalScrollBarVisibility="Auto" TextWrapping="Wrap" Padding="6" AutomationProperties.Name="Output"/>
      </Border>
    </Grid>
    </DockPanel>
  </DockPanel>
</Window>
'@
$window = [Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $xaml))
$ui = @{}
foreach ($n in "Back", "Path", "TextMenu", "Quit", "TilePage", "Tiles", "TaskPage", "OutputBox", "ShowJob", "Retry", "Title", "Detail", "Towns", "NoTowns", "PlaceForm", "Place", "State", "CountyForm", "County",
               "Go", "Stop", "Status", "Bar", "Output") { $ui[$n] = $window.FindName($n) }

$script:Page    = ""              # what is shown: "" (Home), a section's Id or a choice's Id
$script:Areas   = @()             # every area, archived ones too
$script:Ready   = $false          # Docker answers and the image is built
$script:Busy    = $true           # something is running, or about to
$script:Proc    = $null           # the Docker command running now
$script:Job     = $null           # the menu job it belongs to, if any
$script:Item    = $null           # the menu choice being carried out, and its town
$script:Town    = $null
$script:Began   = $null
$script:Stopping = $false
$script:Next    = $null           # what to do once Update-Running is done
$script:Jobs    = 0

# ---------------------------------------------------------------- showing things
$Colors = @{ Plain = "#1b1b1b"; Good = "#1e6b3a"; Bad = "#a32a12"; Warn = "#8a4b00" }
function Set-Status([string]$Text, [string]$Kind = "Plain") {
    $ui.Status.Text = $Text
    $ui.Status.Foreground = $Colors[$Kind]
}

function Add-Output([string]$Text) {
    if (-not $Text) { return }
    $box = $ui.Output
    if ($script:Item -and $script:Page -eq $script:Item.Id) { $ui.OutputBox.Visibility = "Visible" }
    $end = $box.VerticalOffset + $box.ViewportHeight -ge $box.ExtentHeight - 4      # do not pull a reader down
    $box.AppendText(($Text -replace "\r+\n", "`n" -replace "\r", "`n"))
    if ($box.Text.Length -gt 400000) { $box.Text = $box.Text.Substring(200000); $end = $true }      # the log has it all
    if ($end) { $box.ScrollToEnd() }
}

function Get-Glyph($Entry) { return [string][char]$Entry.Icon }
function Get-Section([string]$Id) { return $Sections | Where-Object { $_.Id -eq $Id } | Select-Object -First 1 }

# The page above this one; $null on Home.
function Get-Above {
    if (-not $script:Page) { return $null }
    $item = Get-Choice $script:Page
    if ($item) { return $item.Section }
    return ""
}

# Replaces what is shown with another page. The keyboard goes to $Focus, or to the first thing on the page.
function Show-Page([string]$Id, [string]$Focus = "") {
    $script:Page = $Id
    if ($script:Ready -and -not $script:Busy) { Set-Status "Ready." }               # the last page's message stays there
    $ui.Towns.SelectedItem = $null
    $ui.Tiles.Children.Clear()
    $entries = if (-not $Id) { $Sections } elseif (Get-Section $Id) { Get-SectionItems $Id } else { @() }
    foreach ($e in $entries) {
        $b = New-Object Windows.Controls.Button
        $b.Style = $window.FindResource("Tile")
        $b.DataContext = [pscustomobject]@{ Title = $e.Title; Note = $(if ($e.Note) { $e.Note } else { $e.Detail }); Glyph = (Get-Glyph $e) }
        $b.Tag = $e.Id
        [Windows.Automation.AutomationProperties]::SetAutomationId($b, "tile-$($e.Id)")
        $b.Add_Click({ param($sender, $e) $id = $sender.Tag; Invoke-Safely { Open-Entry $id } })
        [void]$ui.Tiles.Children.Add($b)
    }
    Update-View
    $window.UpdateLayout()
    $to = @($ui.Tiles.Children | Where-Object { $_.Tag -eq $Focus }) + @($ui.Tiles.Children) | Select-Object -First 1
    if (-not $to) { $to = if ($ui.PlaceForm.Visibility -eq "Visible") { $ui.Place } elseif ($ui.Towns.Visibility -eq "Visible") { $ui.Towns } else { $ui.Go } }
    if (-not $to.Focus()) { [void]$ui.Back.Focus() }
}

# A tile was chosen. What needs no questions and no Docker happens at once; the rest has a page.
function Open-Entry([string]$Id) {
    $item = Get-Choice $Id
    if ($item -and $item.Show -and -not $item.Needs) { Start-Choice $item $null } else { Show-Page $Id }
}

function Step-Back {
    if ($script:Page) { $from = $script:Page; Show-Page (Get-Above) $from }       # back on the tile it came from
}

# Shows the page's contents, and switches on only what can be used now.
function Update-View {
    $item = Get-Choice $script:Page
    $section = Get-Section $script:Page
    $ui.Back.Visibility = if ($script:Page) { "Visible" } else { "Collapsed" }
    $path = @("Home")
    if ($section) { $path += $section.Title } elseif ($item) { $path += (Get-Section $item.Section).Title, $item.Title }
    $ui.Path.Text = $path -join "   >   "
    $ui.TilePage.Visibility = if ($item) { "Collapsed" } else { "Visible" }
    $ui.TaskPage.Visibility = if ($item) { "Visible" } else { "Collapsed" }
    if (-not $item) {
        $ui.Title.Text = if ($section) { $section.Title } else { "Flood risk" }
        $ui.Detail.Text = if ($section) { $section.Detail + "." } else { "Where a big storm would do the most damage, town by town." }
        Update-Buttons
        return
    }
    $ui.Title.Text = $item.Title
    $ui.Detail.Text = $item.Detail
    $ui.Go.Content = $item.Button
    $mine = $script:Item -and $script:Item.Id -eq $item.Id          # the output shown is this choice's own
    $ui.OutputBox.Visibility = if ($ui.Output.Text -and ($mine -or -not $script:Ready)) { "Visible" } else { "Collapsed" }
    $ui.PlaceForm.Visibility = if ($item.Needs -eq "place") { "Visible" } else { "Collapsed" }
    $ui.CountyForm.Visibility = if ($ui.County.Items.Count) { "Visible" } else { "Collapsed" }
    $ui.Towns.Visibility = "Collapsed"
    $ui.NoTowns.Visibility = "Collapsed"
    $pick = @("town", "archived") -contains $item.Needs
    if ($pick) {
        $was = if ($ui.Towns.SelectedItem) { $ui.Towns.SelectedItem.Name } else { "" }
        $rows = @($script:Areas | Where-Object { $_.Archived -eq ($item.Needs -eq "archived") })
        $ui.Towns.ItemsSource = $rows
        $ui.Towns.SelectedItem = $rows | Where-Object { $_.Name -eq $was } | Select-Object -First 1
        if ($rows.Count) { $ui.Towns.Visibility = "Visible" }
        else {
            $ui.NoTowns.Text = if (-not $script:Ready) { "The list appears once Docker is ready." }
                               elseif ($item.Needs -eq "archived") { "No town is archived." } else { "No areas found." }
            $ui.NoTowns.Visibility = "Visible"
        }
    }
    Update-Buttons
}

function Update-Buttons {
    $item = Get-Choice $script:Page
    if ($item) {
        $chosen = -not (@("town", "archived") -contains $item.Needs) -or $ui.Towns.SelectedItem
        # Opening results needs no Docker, so it works during a run too.
        $ui.Go.IsEnabled = [bool]($script:Ready -and $chosen -and (-not $script:Busy -or $item.Show))
    }
    # These are on every page: a job can be watched for, found again and stopped from anywhere.
    $ui.ShowJob.Visibility = if ($script:Job -and $script:Item -and $script:Page -ne $script:Item.Id) { "Visible" } else { "Collapsed" }
    $ui.Retry.Visibility = if ($script:Ready -or $script:Busy) { "Collapsed" } else { "Visible" }
    $ui.Stop.Visibility = if ($script:Job -and -not $script:Job.Quick) { "Visible" } else { "Collapsed" }
    $ui.Stop.IsEnabled = -not $script:Stopping
    $ui.Bar.Visibility = if ($script:Busy) { "Visible" } else { "Collapsed" }
}

function Set-Busy([bool]$On) {
    $script:Busy = $On
    $ui.Bar.IsIndeterminate = $On
    Update-View
}

function Confirm-Choice([string]$Question, [string]$Icon = "Question") {
    return [Windows.MessageBox]::Show($window, $Question, "Flood risk", "YesNo", $Icon, "No") -eq "Yes"
}

# ---------------------------------------------------------------- running Docker without freezing the window
function New-DockerProcess([string[]]$Arguments) {
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo.FileName = @(Get-Command docker -CommandType Application)[0].Source
    # No argument here holds a double quote (common.ps1 sees to that), so quoting each is enough.
    $p.StartInfo.Arguments = ($Arguments | ForEach-Object { if ($_ -match "\s") { "`"$_`"" } else { $_ } }) -join " "
    $p.StartInfo.WorkingDirectory = $Root
    $p.StartInfo.UseShellExecute = $false
    $p.StartInfo.CreateNoWindow = $true
    return $p
}

# Starts a Docker command. $Done gets its exit code and what it printed (both streams).
function Start-Docker([string[]]$Arguments, [scriptblock]$Done, [bool]$Show = $false) {
    $p = New-DockerProcess $Arguments
    $p.StartInfo.RedirectStandardOutput = $true
    $p.StartInfo.RedirectStandardError = $true
    $p.StartInfo.StandardOutputEncoding = [Text.Encoding]::UTF8
    $p.StartInfo.StandardErrorEncoding = [Text.Encoding]::UTF8
    [void]$p.Start()
    $streams = foreach ($r in $p.StandardOutput, $p.StandardError) {
        $buffer = New-Object char[] 8192
        @{ Reader = $r; Buffer = $buffer; Task = $r.ReadAsync($buffer, 0, $buffer.Length); Open = $true }
    }
    $script:Proc = @{ Process = $p; Streams = @($streams); Text = (New-Object Text.StringBuilder); Show = $Show; Done = $Done; Name = "" }
}

function Watch-Docker {
    $now = $script:Proc
    if (-not $now) { return }
    foreach ($s in $now.Streams) {
        for ($i = 0; $i -lt 20 -and $s.Open -and $s.Task.IsCompleted; $i++) {
            $n = if ($s.Task.IsFaulted) { 0 } else { $s.Task.Result }
            if ($n -eq 0) { $s.Open = $false; break }
            $text = New-Object string($s.Buffer, 0, $n)
            $s.Task = $s.Reader.ReadAsync($s.Buffer, 0, $s.Buffer.Length)
            if ($now.Show) { Add-Output $text; Read-Step $text } else { [void]$now.Text.Append($text) }
        }
    }
    if ($script:Began -and $script:Job -and -not $script:Stopping) {
        $t = [DateTime]::Now - $script:Began
        Set-Status ("{0}  {1}{2:00}:{3:00} so far" -f $script:Doing, $(if ($t.TotalHours -ge 1) { "$([math]::Floor($t.TotalHours)):" }), $t.Minutes, $t.Seconds)
    }
    if (@($now.Streams | Where-Object { $_.Open }).Count -eq 0 -and $now.Process.HasExited) {
        $code = $now.Process.ExitCode
        $now.Process.Dispose()
        $script:Proc = $null
        & $now.Done $code $now.Text.ToString()
    }
}

# "[12 of 58]", which run_locale.py prints before each step, moves the bar.
function Read-Step([string]$Text) {
    $m = [regex]::Matches($Text, "\[(\d+) of (\d+)\]")
    if ($m.Count) {
        $last = $m[$m.Count - 1]
        $ui.Bar.IsIndeterminate = $false
        $ui.Bar.Maximum = [int]$last.Groups[2].Value
        $ui.Bar.Value = [int]$last.Groups[1].Value - 1
        $script:Doing = "$($script:What): step $($last.Groups[1].Value) of $($last.Groups[2].Value)."
    }
}

function Get-Lines([string]$Text) { return @($Text -split "\r?\n" | Where-Object { $_.Trim() }) }

# ---------------------------------------------------------------- getting ready
function Start-Checks {
    $script:Ready = $false
    Set-Busy $true
    if (-not (Get-Command docker -CommandType Application -ErrorAction SilentlyContinue)) { Stop-Checks $NoDocker; return }
    Set-Status "Checking Docker..."
    Start-Docker $InfoArgs { param($code, $text)
        if ($code -ne 0 -or -not (Read-Memory (Get-Lines $text | Select-Object -First 1))) { Stop-Checks $DockerStopped; return }
        Set-Status $Preparing
        Start-Docker $BuildArgs { param($code, $text)
            if ($code -ne 0) { Add-Output $text; Stop-Checks $BuildFailed; return }
            $script:Ready = $true
            Set-Status "Reading the list of areas..."
            Update-Areas "Ready." "Plain"
        }
    }
}

function Stop-Checks([string]$Why) { Set-Busy $false; Set-Status $Why "Bad" }

# Finds out what is running in Docker, then does $script:Next.
function Update-Running([scriptblock]$Then) {
    $script:Next = $Then
    $script:Running = $null
    Start-Docker $PsArgs { param($code, $text)
        if ($code -ne 0) { & $script:Next; return }
        $ids = Get-Lines $text
        if ($ids.Count -eq 0) { $script:Running = @(); & $script:Next; return }
        Start-Docker (Get-InspectArgs $ids) { param($code, $text)
            if ($code -eq 0) { Read-Running (Get-Lines $text) }
            & $script:Next
        }
    }
}

# Reads the areas again, then shows this message.
function Update-Areas([string]$Say, [string]$Kind) {
    $script:Say = $Say; $script:Kind = $Kind
    Update-Running {
        Start-Docker (Get-ModelArgs $ListCommand) { param($code, $text)
            if ($code -eq 0) { $script:Areas = @(Read-Areas (Get-Lines $text)) }
            else { Add-Output $text; $script:Say = "$($script:Say) The list of areas could not be read; see below."; $script:Kind = "Bad" }
            Set-Busy $false
            Set-Status $script:Say $script:Kind
        }
    }
}

# ---------------------------------------------------------------- carrying out a choice
function Start-Choice($Item, $Town) {
    if ($Item.Show) {
        $said = & $Item.Show $Town
        if ($script:Busy) { $ui.Detail.Text = $said } else { Set-Status $said }      # the strip is showing the job
        return
    }
    $script:Item = $Item
    $script:Town = $Town
    if ($Item.Needs -eq "place") { Start-Place; return }
    Set-Busy $true
    Set-Status "Checking what is running..."
    if ($Item.Check) { Update-Running { Resume-Choice } } else { Resume-Choice }
}

function Resume-Choice {
    $why = Get-Blocker $script:Item $script:Town
    if ($why) { Set-Busy $false; Set-Status $why "Warn"; return }
    $ask = if ($script:Item.Ask) { & $script:Item.Ask $script:Town } else { "" }
    if ($ask -and -not (Confirm-Choice $ask)) { Set-Busy $false; Set-Status "Nothing was changed."; return }
    $ui.Output.Clear()
    Start-ModelJob (& $script:Item.Job $script:Town) { param($code, $text)
        $job = Complete-Job
        if ($script:Stopping) {
            $script:Stopping = $false
            Update-Areas "Stopped. What had finished is saved; choose it again to carry on." "Warn"
        } elseif ($code -ne 0) { Update-Areas $job.Bad "Bad" }
        else {
            $more = if ($script:Item.After) { & $script:Item.After $script:Town } else { "" }
            Update-Areas "$($job.Good) $more".Trim() "Good"
        }
    }
}

# Runs one script of the project, in a container with a name of its own so that Stop can find it.
function Start-ModelJob([hashtable]$Job, [scriptblock]$Done, [bool]$Show = $true) {
    $script:Jobs++
    $script:Job = $Job
    $script:Began = [DateTime]::Now
    $script:What = $script:Item.Title + $(if ($script:Town) { ", " + $script:Town.Place } else { "" })
    $script:Doing = "$($script:What)."
    if ($Job.Awake) { Set-Awake $true }
    if ($Job.Intro) { Add-Output "$($Job.Intro)`n" }
    $name = "floodrisk-window-$PID-$($script:Jobs)"
    Start-Docker (Get-ModelArgs $Job.Command $name) $Done $Show
    $script:Proc.Name = $name
    Set-Busy $true
}

function Complete-Job {
    $job = $script:Job
    if ($job.Awake) { Set-Awake $false }
    $script:Job = $null
    $script:Began = $null
    return $job
}

function Stop-ModelJob {
    $script:Stopping = $true
    Set-Status "Stopping... (up to ten seconds)" "Warn"
    Update-Buttons
    $p = New-DockerProcess @("stop", $script:Proc.Name)
    [void]$p.Start()
    return $p
}

# ---------------------------------------------------------------- adding an area
function Start-Place {
    if (-not $ui.Place.Text.Trim()) { Set-Status "Type the town's name first." "Warn"; [void]$ui.Place.Focus(); return }
    if ($ui.County.Items.Count -and -not $ui.County.SelectedItem) { Set-Status "Choose the county first." "Warn"; return }
    $ui.Output.Clear()
    if (Test-Names) { Add-Place; return }
    Start-ModelJob @{ Command = $NamesCommand; Intro = $NamesIntro } { param($code, $text)
        [void](Complete-Job)
        if ($script:Stopping -or $code -ne 0) {
            $script:Stopping = $false
            Set-Busy $false
            Set-Status "The place names did not arrive, so the area was not added. Try again." "Bad"
        } else { Add-Place }
    }
}

function Add-Place {
    $command = Get-NewAreaCommand $ui.Place.Text "$($ui.State.SelectedItem)" "$($ui.County.SelectedItem)"
    Start-ModelJob @{ Command = $command; Quick = $true } { param($code, $text)
        [void](Complete-Job)
        $new = Read-NewArea (Get-Lines $text)
        Add-Output (($new.Text -join "`n") + "`n")
        if ($code -eq 3) {                               # several places of that name
            foreach ($l in $new.Text) { if ($l -match "^  (.+?) County  \(") { if (-not $ui.County.Items.Contains($Matches[1])) { [void]$ui.County.Items.Add($Matches[1]) } } }
            Set-Busy $false
            Set-Status "There are several places called $($ui.Place.Text.Trim()). Choose the county, then add it again." "Warn"
            return
        }
        if ($code -ne 0) { Set-Busy $false; Set-Status "The area was not added. The message below says why." "Bad"; return }
        $town = [pscustomobject]@{ Name = $new.Name; Place = $ui.Place.Text.Trim(); State = "" }
        $ui.Place.Clear()                                # (this clears the counties too)
        if (Confirm-Choice "$($town.Place) is set up.`n`n$RunNow") {
            Show-Page "run"
            Start-Choice (Get-Choice "run") $town
        } else { Update-Areas "$($town.Place) is set up. 'Run or finish an area' runs it." "Good" }
    } $false
}

# ---------------------------------------------------------------- what the user does
# An error in a step must not leave the window stuck, or close it.
function Invoke-Safely([scriptblock]$What) {
    try { & $What } catch {
        if (-not $script:Proc) {
            if ($script:Job) { [void](Complete-Job) }
            Set-Busy $false
        }
        Set-Status "Something went wrong: $($_.Exception.Message)" "Bad"
    }
}

$States | ForEach-Object { [void]$ui.State.Items.Add($_) }
$ui.State.SelectedIndex = 0
$ui.Back.Add_Click({ Invoke-Safely { Step-Back } })
$ui.ShowJob.Add_Click({ Invoke-Safely { if ($script:Item) { Show-Page $script:Item.Id } } })
$ui.Retry.Add_Click({ Invoke-Safely { Start-Checks } })
$window.Add_PreviewKeyDown({ param($sender, $e)
    $alt = $e.Key -eq "System" -and $e.SystemKey -eq "Left"
    if ($script:Page -and ($alt -or ($e.Key -eq "Escape" -and -not $ui.State.IsDropDownOpen -and -not $ui.County.IsDropDownOpen))) {
        $e.Handled = $true
        Invoke-Safely { Step-Back }
    }
})
$window.Add_MouseDown({ param($sender, $e) if ($e.ChangedButton -eq "XButton1") { Invoke-Safely { Step-Back } } })
$ui.Towns.Add_SelectionChanged({ Invoke-Safely { Update-Buttons } })
$ui.Place.Add_TextChanged({ $ui.County.Items.Clear(); $ui.CountyForm.Visibility = "Collapsed" })
$ui.State.Add_SelectionChanged({ $ui.County.Items.Clear(); $ui.CountyForm.Visibility = "Collapsed" })
$ui.Go.Add_Click({ Invoke-Safely { Start-Choice (Get-Choice $script:Page) $ui.Towns.SelectedItem } })
$ui.Stop.Add_Click({ Invoke-Safely { if (Confirm-Choice "Stop this job? What it has finished is saved; choose it again later to carry on." "Warning") {
    if ($script:Job) { [void](Stop-ModelJob) } } } })
$ui.Quit.Add_Click({ $window.Close() })
$ui.TextMenu.Add_Click({ Invoke-Safely { Start-Process (Join-Path $Root "START-HERE.bat") -ArgumentList "text" } })

$window.Add_Closing({ param($sender, $e)
    if (-not $script:Proc) { return }
    if ($script:Job -and $script:Job.Quick) {
        [void][Windows.MessageBox]::Show($window, "This takes only a few seconds. Close the window once it is done.", "Flood risk", "OK", "Information")
        $e.Cancel = $true
        return
    }
    if ($script:Job) {
        $q = "Still running: $($script:What).`n`nClosing this window STOPS it. What it has finished is saved, and choosing it again " +
             "later carries on.`n`nStop it and close?"
        if (-not (Confirm-Choice $q "Warning")) { $e.Cancel = $true; return }
        if (-not $script:Job) { return }                 # it ended while the question was open
        $p = Stop-ModelJob
        $window.Hide()
        [void]$p.WaitForExit(25000)
        Set-Awake $false
    } elseif (-not $script:Proc.Process.HasExited) { $script:Proc.Process.Kill() }      # only getting ready
})

$timer = New-Object Windows.Threading.DispatcherTimer
$timer.Interval = [TimeSpan]::FromMilliseconds(100)
$timer.Add_Tick({ Invoke-Safely { Watch-Docker } })
$window.Add_ContentRendered({ $timer.Start(); Invoke-Safely { Start-Checks } })
Show-Page ""
[void]$window.ShowDialog()
$timer.Stop()
} catch {
    # No window on this PC: say so, and fall back on the text menu.
    $why = "The window could not open ($($_.Exception.Message)). The text menu opens instead."
    try { (New-Object -ComObject WScript.Shell).Popup($why, 0, "Flood risk", 48) | Out-Null } catch { }
    Start-Process (Join-Path (Split-Path -Parent $PSScriptRoot) "START-HERE.bat") -ArgumentList "text"
}
