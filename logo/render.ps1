# Renders the logo SVGs to PNG with headless Edge.
#   powershell -File render.ps1            -> 512 px PNGs
#   powershell -File render.ps1 -Scale 2   -> 1024 px PNGs (name_1024.png)
param([string[]]$names = @('logo_tool', 'logo_discord', 'logo_icon'), [int]$Scale = 1)
$edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
$ud = Join-Path $env:TEMP 'dcsmt_edge_render'
foreach ($n in $names) {
    $svg = Join-Path $PSScriptRoot "$n.svg"
    $suffix = if ($Scale -gt 1) { "_$(512 * $Scale)" } else { '' }
    $png = Join-Path $PSScriptRoot "$n$suffix.png"
    $url = 'file:///' + ($svg -replace '\\', '/')
    Start-Process -FilePath $edge -Wait -ArgumentList '--headless=new', '--disable-gpu', '--hide-scrollbars',
        "--user-data-dir=$ud", '--default-background-color=00000000', '--window-size=512,512',
        "--force-device-scale-factor=$Scale", "--screenshot=$png", $url
}
