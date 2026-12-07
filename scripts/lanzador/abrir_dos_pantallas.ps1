# Presentación en DOS pantallas: el pitch con Lumina en la pantalla principal y el video de simulación en la otra.
#   powershell -ExecutionPolicy Bypass -File scripts\lanzador\abrir_dos_pantallas.ps1
# Necesita la instalación de PRESENTACION_OTRA_PC.md (backend\.venv, backend\.env y el modelo de voz).
$ErrorActionPreference = "Stop"
$raiz = (Resolve-Path "$PSScriptRoot\..\..").Path
$edge = @("C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "C:\Program Files\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { throw "No encuentro Microsoft Edge" }

# 1) Video de simulación en la pantalla que NO es la principal (si solo hay una, se abre en esa).
Add-Type -AssemblyName System.Windows.Forms
$pantallas = [System.Windows.Forms.Screen]::AllScreens
$otra = $pantallas | Where-Object { -not $_.Primary } | Select-Object -First 1
if (-not $otra) { Write-Host "Solo veo una pantalla: el video se abre en la principal (conecta la segunda y vuelve a correrlo)." -ForegroundColor Yellow; $otra = $pantallas[0] }
$b = $otra.Bounds
$video = "file:///" + ("$raiz\scripts\lanzador\video_simulacion.html" -replace '\', '/')
Start-Process $edge -ArgumentList @("--kiosk", "`"$video`"", "--edge-kiosk-type=fullscreen", "--window-position=$($b.X),$($b.Y)",
    "--window-size=$($b.Width),$($b.Height)", "--no-first-run", "--autoplay-policy=no-user-gesture-required",
    "--user-data-dir=`"$env:LOCALAPPDATA\AetherPitch\edge_video`"")
Write-Host "Video de simulación: pantalla $($otra.DeviceName) ($($b.Width)x$($b.Height) en $($b.X),$($b.Y))"

# 2) La presentación (servidor + voz + Edge a pantalla completa en la principal). Va al final para que quede con el foco del teclado.
Start-Sleep -Seconds 2
Start-Process "$raiz\Aether_Pitch.exe" -WorkingDirectory $raiz
Write-Host "Presentación: Aether_Pitch.exe (tarda ~30-60 s en abrir la primera vez)."
