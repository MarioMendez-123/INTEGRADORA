# QR público de la demo: abre un túnel de Cloudflare (gratis, sin cuenta) hacia la página de Vivo en la Jetson,
# para que el QR de la lámina "Demo en vivo" funcione desde cualquier red (datos del teléfono incluidos).
#   powershell -ExecutionPolicy Bypass -File scripts\lanzador\tunel_vivo.ps1
# Déjalo abierto durante la presentación; Ctrl+C lo cierra. Por el túnel solo se MIRA: Vivo rechaza control y órdenes
# de quien llega por Cloudflare (cabecera Cf-Connecting-Ip), aunque traiga el código.
$ErrorActionPreference = "Stop"
$raiz = (Resolve-Path "$PSScriptRoot\..\..").Path
$dir = "$env:LOCALAPPDATA\AetherPitch\tunel"
New-Item -ItemType Directory -Force $dir | Out-Null
$exe = "$dir\cloudflared.exe"
if (-not (Test-Path $exe)) {
    Write-Host "Bajando cloudflared (programa oficial de Cloudflare, ~60 MB, solo la primera vez)..."
    Invoke-WebRequest "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile $exe
}
$vh = ((Get-Content "$raiz\backend\.env" | Select-String '^VIVO_HOST=(.*)$').Matches | Select-Object -Last 1).Groups[1].Value.Trim()
if (-not $vh) { throw "Falta VIVO_HOST en backend\.env (la IP de la Jetson)" }
$url = "$dir\url.txt"
Remove-Item $url -ErrorAction SilentlyContinue
Write-Host "Túnel hacia http://${vh}:8780 ... (espera la línea 'QR listo')"
# cloudflared escribe todo en stderr: con "Stop", PowerShell 5.1 lo toma como error y corta el túnel al primer mensaje.
$ErrorActionPreference = "Continue"
try {
    & $exe tunnel --no-autoupdate --protocol http2 --url "http://${vh}:8780" 2>&1 | ForEach-Object {
        $linea = "$_"
        if ($linea -match 'https://[a-z0-9-]+\.trycloudflare\.com') {
            Set-Content $url $Matches[0] -Encoding ascii
            Write-Host "`nQR listo: $($Matches[0])  (la lámina 'Demo en vivo' ya lo muestra)`n" -ForegroundColor Green
        } elseif ($linea -match 'ERR|error') { Write-Host $linea -ForegroundColor Yellow }
    }
} finally {
    Remove-Item $url -ErrorAction SilentlyContinue  # sin túnel, el QR vuelve al de la red local
}
