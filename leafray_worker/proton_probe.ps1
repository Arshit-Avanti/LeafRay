param([ValidateSet('status', 'connect', 'signature')][string] $Action)

$ErrorActionPreference = 'Stop'
$protonRoot = Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'Proton\VPN'
if ($Action -eq 'signature') {
    $signature = Get-AuthenticodeSignature -LiteralPath (Join-Path $protonRoot 'ProtonVPN.Launcher.exe')
    if ($signature.Status -eq 'Valid' -and $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -eq 'Proton AG') {
        'proton_signed'
    }
    exit
}

$client = @(Get-Process -Name 'ProtonVPN.Client' -ErrorAction SilentlyContinue | Where-Object {
    $_.Path -and
    (Split-Path (Split-Path $_.Path -Parent) -Parent) -eq $protonRoot -and
    $_.SessionId -eq [System.Diagnostics.Process]::GetCurrentProcess().SessionId
})
$interactive = @($client | Where-Object { $_.MainWindowHandle -ne 0 })
$uiState = 'window_unavailable'
$server = $null

if ($interactive.Count -eq 1) {
    Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
    $root = [Windows.Automation.AutomationElement]::FromHandle($interactive[0].MainWindowHandle)
    if ($root.Current.ProcessId -ne $interactive[0].Id) { throw 'Unexpected Proton window owner.' }
    $elements = $root.FindAll([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.Condition]::TrueCondition)
    $connect = @()
    $disconnect = @()
    $servers = @()
    for ($i = 0; $i -lt [Math]::Min($elements.Count, 1200); $i++) {
        $element = $elements.Item($i)
        $current = $element.Current
        if ($current.ProcessId -ne $interactive[0].Id -or $current.IsOffscreen) { continue }
        if ($current.AutomationId -ceq 'ConnectionCardDescription' -and
            $current.Name -cmatch '\b([A-Z]{2}(?:-FREE)?#[0-9]+)\b') { $servers += $Matches[1] }
        if ($current.ControlType -ne [Windows.Automation.ControlType]::Button -or !$current.IsEnabled) { continue }
        if ($current.AutomationId -ceq 'ConnectionCardConnectButton' -or $current.Name -ceq 'Connect') { $connect += $element }
        if ($current.AutomationId -ceq 'ConnectionCardDisconnectButton') { $disconnect += $element }
    }
    $uiState = 'control_unavailable'
    if ($disconnect.Count -eq 1) {
        $uiState = 'connected_ui'
        $distinct = @($servers | Sort-Object -Unique)
        if ($distinct.Count -eq 1) { $server = $distinct[0] }
    } elseif ($connect.Count -eq 1) {
        $uiState = 'connect_available'
        if ($Action -eq 'connect') {
            $signature = Get-AuthenticodeSignature -LiteralPath $interactive[0].Path
            if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -ne 'Proton AG') {
                throw 'Unexpected Proton signer.'
            }
            $pattern = $null
            if ($connect[0].TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern, [ref]$pattern)) {
                $pattern.Invoke()
                $uiState = 'connect_invoked'
            }
        }
    }
}

$adapters = @(Get-NetAdapter -ErrorAction Stop | Where-Object {
    $_.Status -eq 'Up' -and ($_.Name -match '^ProtonVPN(?:$|[ ._-])' -or $_.InterfaceDescription -match '^Proton ?VPN')
} | ForEach-Object {
    $ix = $_.InterfaceIndex
    $routes = @(Get-NetRoute -InterfaceIndex $ix -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty DestinationPrefix)
    if (($routes -contains '0.0.0.0/0') -or (($routes -contains '0.0.0.0/1') -and ($routes -contains '128.0.0.0/1'))) {
        Get-NetIPAddress -InterfaceIndex $ix -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object { $_.AddressState -eq 'Preferred' } |
            ForEach-Object { @{ index = [int] $ix; address = $_.IPAddress } }
    }
})
@{
    client_running = ($client.Count -gt 0); ui_state = $uiState; server = $server; adapters = $adapters
    window = $(if ($interactive.Count -eq 1) {
        @{ handle = $interactive[0].MainWindowHandle.ToInt64(); process_id = $interactive[0].Id }
    })
} |
    ConvertTo-Json -Depth 4 -Compress
