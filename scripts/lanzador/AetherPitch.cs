// Lanzador del pitch de Aether: servidor + voz + Edge en el pitch, con un doble clic.
// Compilar (C# 5, viene con Windows):
//   C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:exe /out:Aether_Pitch.exe scripts\lanzador\AetherPitch.cs
//      /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll
// Tres formas de correr, según lo que haya junto al .exe:
//   - backend\ y python\  -> carpeta portátil (scripts\lanzador\armar_portatil.ps1): su propio Python y modelo de voz.
//   - backend\.venv       -> la carpeta del proyecto, como siempre.
//   - nada                -> .exe de un solo archivo: lleva la carpeta portátil en un zip pegado al final;
//                            la primera vez la desempaca en %LOCALAPPDATA%\AetherPitch y de ahí corre.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Text;
using System.Threading;

class AetherPitch
{
    const string Url = "http://localhost:8000/robot.html?intro=1&deck=pitch&voz=servicio&lang=es";
    static Process servidor, voz, edge;

    static int Main()
    {
        Console.OutputEncoding = Encoding.UTF8;
        Console.Title = "Aether · Pitch";
        Console.WriteLine("AETHER · PITCH\n");
        Console.CancelKeyPress += delegate { Apagar(); };

        string raiz = AppDomain.CurrentDomain.BaseDirectory;
        if (!Directory.Exists(Path.Combine(raiz, "backend")))
        {
            try { raiz = Desempacar(); }
            catch (Exception e) { return Falla("No pude desempacar el pitch: " + e.Message); }
        }
        string backend = Path.Combine(raiz, "backend");
        string py = Path.Combine(raiz, @"python\python.exe");
        bool portatil = File.Exists(py);
        string host = "0.0.0.0";
        if (portatil)
        {
            // Que nada de la otra PC (otro Python, otras variables) se meta en el nuestro.
            Environment.SetEnvironmentVariable("PYTHONHOME", null);
            Environment.SetEnvironmentVariable("PYTHONPATH", null);
            Environment.SetEnvironmentVariable("PYTHONNOUSERSITE", "1");
            Environment.SetEnvironmentVariable("AETHER_VOICE_MODEL", Path.Combine(raiz, "voz"));
            host = "127.0.0.1"; // solo local: así Windows no saca el aviso del firewall encima del pitch
        }
        else py = Path.Combine(backend, @".venv\Scripts\python.exe");
        if (!File.Exists(py)) return Falla("No encuentro " + py + ".");

        if (Responde("http://127.0.0.1:8000/robot/ready"))
            Paso("Servidor: ya estaba encendido, lo uso.");
        else
        {
            Paso("Encendiendo el servidor...");
            string log = Path.Combine(raiz, "aether_pitch_servidor.log");
            servidor = Lanzar("cmd.exe", "/c \"\"" + py + "\" -m uvicorn main:app --host " + host + " --port 8000 > \"" + log + "\" 2>&1\"", backend, ProcessWindowStyle.Hidden, true);
        }

        // Dos servicios de voz oyendo a la vez mandarían cada frase dos veces: se cierra cualquiera anterior.
        Lanzar("powershell.exe", "-NoProfile -Command \"Get-CimInstance Win32_Process -Filter \\\"Name like 'python%'\\\" | Where-Object { $_.CommandLine -match 'voice.service' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }\"", backend, ProcessWindowStyle.Hidden, true).WaitForExit(15000);
        Paso("Abriendo el servicio de voz (ventana minimizada: ahí se ve el micrófono)...");
        voz = Lanzar("powershell.exe", "-NoExit -NoProfile -Command \"$Host.UI.RawUI.WindowTitle='Aether · Voz'; & '" + py.Replace("'", "''") + "' -m voice.service\"", backend, ProcessWindowStyle.Minimized, false);

        Paso("Esperando a que el servidor y la visión estén listos (para que la intro no se trabe)...");
        string logServidor = Path.Combine(raiz, "aether_pitch_servidor.log");
        if (!Esperar(300) && servidor != null && servidor.HasExited && File.Exists(logServidor) && File.ReadAllText(logServidor).Contains("10048"))
            return Falla("El puerto 8000 lo está usando otro programa (¿otro pitch abierto?). Ciérralo o reinicia la PC.");
        if (!Responde("http://127.0.0.1:8000/robot/ready")) return Falla("El servidor no quedó listo en 5 minutos. Revisa " + Path.Combine(raiz, "aether_pitch_servidor.log") + ".");
        Paso("Listo. Abriendo el pitch en Edge a pantalla completa.\n");

        string edgeExe = BuscarEdge();
        if (edgeExe == null) return Falla("No encuentro Microsoft Edge.");
        string perfil = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"AetherPitch\edge");
        edge = Lanzar(edgeExe, "--kiosk \"" + Url + "\" --edge-kiosk-type=fullscreen --no-first-run --autoplay-policy=no-user-gesture-required --user-data-dir=\"" + perfil + "\"", raiz, ProcessWindowStyle.Normal, false);

        Console.WriteLine("  En Edge: clic o flecha = arranca la intro.  Alt+F4 = cerrar Edge.");
        Console.WriteLine("  Antes de empezar: revisa que la ventana 'Aether · Voz' esté oyendo y apunta la cámara al jurado.\n");
        Console.Write("  Presiona ENTER aquí para apagar todo cuando terminen... ");
        Console.ReadLine();
        Apagar();
        return 0;
    }

    static void Paso(string t) { Console.WriteLine("  · " + t); }

    // Ruta completa en System32: una PC con el PATH roto no debe dejar el pitch sin cmd ni powershell.
    static string DeWindows(string exe)
    {
        string sys = Environment.SystemDirectory;
        return exe == "powershell.exe" ? Path.Combine(sys, @"WindowsPowerShell\v1.0\powershell.exe") : Path.Combine(sys, exe);
    }

    // Desempaca el zip pegado al final de este .exe, una sola vez por versión del .exe.
    static string Desempacar()
    {
        string exe = Process.GetCurrentProcess().MainModule.FileName;
        var fi = new FileInfo(exe);
        string casa = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AetherPitch");
        string version = "v" + (fi.Length ^ fi.LastWriteTimeUtc.Ticks).ToString("x"); // corto: torch trae rutas largas
        string destino = Path.Combine(casa, version);
        if (Directory.Exists(Path.Combine(destino, "backend"))) return destino;

        Paso("Primera vez en esta PC: desempacando el pitch (1 a 3 minutos, solo esta vez)...");
        Directory.CreateDirectory(casa);
        foreach (var viejo in Directory.GetDirectories(casa, "v*")) // versiones anteriores: ocupan ~2 GB cada una
            try { Directory.Delete(viejo, true); } catch { }
        string tmp = destino + "_tmp"; // se desempaca aparte y se renombra: un corte a medias no deja una carpeta rota
        ZipFile.ExtractToDirectory(exe, tmp);
        Directory.Move(tmp, destino);
        Paso("Desempacado en " + destino);
        return destino;
    }

    static int Falla(string t)
    {
        Console.WriteLine("\n  ERROR: " + t + "\n  Presiona ENTER para salir.");
        Console.ReadLine();
        Apagar();
        return 1;
    }

    static Process Lanzar(string exe, string args, string dir, ProcessWindowStyle estilo, bool sinVentana)
    {
        if (!Path.IsPathRooted(exe)) exe = DeWindows(exe);
        var psi = new ProcessStartInfo(exe, args);
        psi.WorkingDirectory = dir;
        psi.UseShellExecute = !sinVentana;
        psi.CreateNoWindow = sinVentana;
        psi.WindowStyle = estilo;
        return Process.Start(psi);
    }

    static bool Responde(string url)
    {
        try
        {
            var req = (HttpWebRequest)WebRequest.Create(url);
            req.Timeout = 1500;
            using (var r = (HttpWebResponse)req.GetResponse())
            using (var s = new StreamReader(r.GetResponseStream()))
                return s.ReadToEnd().Contains("\"vision\":true");
        }
        catch { return false; }
    }

    static bool Esperar(int segundos)
    {
        for (int i = 0; i < segundos; i++)
        {
            if (Responde("http://127.0.0.1:8000/robot/ready")) return true;
            if (servidor != null && servidor.HasExited) return false;
            Thread.Sleep(1000);
        }
        return false;
    }

    static string BuscarEdge()
    {
        foreach (var p in new[] { @"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", @"C:\Program Files\Microsoft\Edge\Application\msedge.exe" })
            if (File.Exists(p)) return p;
        return null;
    }

    // taskkill /T cierra también los hijos (python bajo cmd o powershell).
    static void Matar(Process p)
    {
        try { if (p != null && !p.HasExited) Process.Start(new ProcessStartInfo(DeWindows("taskkill.exe"), "/T /F /PID " + p.Id) { CreateNoWindow = true, UseShellExecute = false }).WaitForExit(5000); }
        catch { }
    }

    static void Apagar()
    {
        Matar(edge); Matar(voz); Matar(servidor);
    }
}
