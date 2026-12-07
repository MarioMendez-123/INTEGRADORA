# Arma el pitch para llevarlo a otra PC (sin instalar nada allá):
#   Aether_Pitch_Portatil\       carpeta con su propio Python, librerías, modelo de voz, páginas y el lanzador
#   Aether_Pitch_Portatil.exe    esa misma carpeta en UN solo archivo (zip pegado al lanzador)
# Volver a correrlo cada vez que cambien las láminas, Lumina o el backend:
#   powershell -ExecutionPolicy Bypass -File scripts\lanzador\armar_portatil.ps1
# Necesita internet solo la primera vez (pip baja las librerías; luego salen de la caché).
$ErrorActionPreference = "Stop"
$raiz = (Resolve-Path "$PSScriptRoot\..\..").Path
$out = "$raiz\Aether_Pitch_Portatil"
$cfg = Get-Content "$raiz\backend\.env"
function Leer-Env($nombre) { (($cfg | Select-String "^$nombre=(.*)$").Matches | Select-Object -Last 1).Groups[1].Value.Trim() }
$base = ((Get-Content "$raiz\backend\.venv\pyvenv.cfg" | Select-String '^home = (.+)$').Matches[0].Groups[1].Value).Trim()
$modeloVoz = Leer-Env "AETHER_VOICE_MODEL"

function Copiar($de, $a, [string[]]$extra) {
    robocopy $de $a /MIR /NFL /NDL /NJH /NJS /NP @extra | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy falló copiando $de" }
}

Write-Host "1/6 Python base ($base)"
# Sin site-packages (ahí hay cientos de cosas que el pitch no usa) ni pruebas, docs o cabeceras.
Copiar $base "$out\python" @("/XD", "site-packages", "__pycache__", "test", "Doc", "include", "libs", "Scripts")
$py = "$out\python\python.exe"
New-Item -ItemType Directory -Force "$out\python\Lib\site-packages" | Out-Null
# Runtime de Visual C++: torch y opencv no cargan sin él, y una PC recién formateada puede no tenerlo.
foreach ($dll in "msvcp140", "msvcp140_1", "msvcp140_2", "msvcp140_atomic_wait", "msvcp140_codecvt_ids", "vcruntime140", "vcruntime140_1", "concrt140", "vcomp140") {
    Copy-Item "$env:WINDIR\System32\$dll.dll" "$out\python\" -Force
}

Write-Host "2/6 Librerías del pitch (mismas versiones que backend\.venv)"
& $py -I -m ensurepip --upgrade | Out-Null
& $py -I -m pip install --disable-pip-version-check --no-warn-script-location -q `
    --extra-index-url https://download.pytorch.org/whl/cpu `
    fastapi==0.141.1 "uvicorn[standard]==0.52.4" SQLAlchemy==2.0.52 python-dotenv==1.2.3 pyzbar==0.1.9 `
    opencv-contrib-python==5.0.0.93 opencv-python==5.0.0.93 numpy==2.4.6 `
    torch==2.13.0 torchvision==0.28.0 ultralytics==8.4.137 sounddevice==0.5.6 vosk==0.3.45 segno==1.6.6
if ($LASTEXITCODE -ne 0) { throw "pip falló" }
# Solo sirven para compilar contra torch; pesan cientos de MB y alargan las rutas.
Remove-Item -Recurse -Force "$out\python\Lib\site-packages\torch\include", "$out\python\Lib\site-packages\torch\share" -ErrorAction SilentlyContinue
Get-ChildItem "$out\python\Lib\site-packages\torch\lib\*.lib" | Remove-Item -Force
# Las licencias de terceros de torch tienen rutas de ~200 caracteres: desempacadas bajo %LOCALAPPDATA% pasarían
# el límite de 260 de Windows. Van completas, pero en un solo licenses.zip.
foreach ($lic in Get-ChildItem "$out\python\Lib\site-packages\torch-*.dist-info\licenses" -Directory) {
    & $py -I -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[1]); shutil.rmtree(sys.argv[1])" $lic.FullName
}

Write-Host "3/6 Backend, páginas y modelo de voz ($modeloVoz)"
Copiar "$raiz\backend" "$out\backend" @("/XD", ".venv", "logs", "__pycache__", "/XF", ".env", "*.log")
Copiar "$raiz\dashboard" "$out\dashboard"
Copiar $modeloVoz "$out\voz"
# Sin secretos: solo el id de la voz, para que Lumina use las frases ya grabadas en tts_cache\ (sin internet ni key).
Set-Content "$out\backend\.env" "ELEVENLABS_VOICE_ID=$(Leer-Env 'ELEVENLABS_VOICE_ID')" -Encoding ascii
# Aether Vivo: la cámara y el cerebro están en la Jetson (su IP y el código de control; no son claves de terceros).
foreach ($v in "VIVO_HOST", "VIVO_CODIGO") { $x = Leer-Env $v; if ($x) { Add-Content "$out\backend\.env" "$v=$x" -Encoding ascii } }

Write-Host "4/6 Lanzador"
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /target:exe "/out:$out\Aether_Pitch.exe" /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll "$raiz\scripts\lanzador\AetherPitch.cs"
if ($LASTEXITCODE -ne 0) { throw "csc falló" }
try { Copy-Item "$out\Aether_Pitch.exe" "$raiz\Aether_Pitch.exe" -Force } # el del proyecto es el mismo código
catch { Write-Host "   aviso: Aether_Pitch.exe del proyecto está abierto; no lo actualicé." }

Write-Host "5/6 Probando que el Python portátil carga todo"
& $py -I -c "import sys,cv2,torch,ultralytics,vosk,sounddevice,fastapi,uvicorn,sqlalchemy,dotenv; assert 'site-packages' in torch.__file__ and sys.prefix.startswith(r'$out'), sys.prefix; print('   ok', torch.__version__, cv2.__version__)"
if ($LASTEXITCODE -ne 0) { throw "el Python portátil no carga las librerías" }

Write-Host "6/6 Un solo archivo: Aether_Pitch_Portatil.exe"
$empacar = @'
import os, sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
with open(os.path.join(src, 'Aether_Pitch.exe'), 'rb') as f, open(dst, 'wb') as g:
    g.write(f.read())
larga = ''
# Modo 'a' sobre un archivo que no es zip: lo pega al final con offsets absolutos (como un autoextraíble).
with zipfile.ZipFile(dst, 'a', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for d, dirs, fs in os.walk(src):
        dirs[:] = [x for x in dirs if x != '__pycache__']
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, src)
            larga = max(larga, rel, key=len)
            z.write(p, rel)
# Se desempaca bajo C:\Users\<nombre>\AppData\Local\AetherPitch\v...\ (~60 caracteres) y Windows corta en 260.
assert len(larga) < 170, 'ruta demasiado larga: ' + larga
print('   ruta mas larga:', len(larga), 'caracteres')
'@
$tmp = "$env:TEMP\aether_empacar.py"
Set-Content $tmp $empacar -Encoding utf8
& $py -I $tmp $out "$raiz\Aether_Pitch_Portatil.exe"
if ($LASTEXITCODE -ne 0) { throw "no pude empacar" }
Remove-Item $tmp
"{0:N0} MB  {1}" -f ((Get-Item "$raiz\Aether_Pitch_Portatil.exe").Length / 1MB), "$raiz\Aether_Pitch_Portatil.exe"
