# Exportiert die Startmenü-Symbole der Kacheln als PNG (96 x 96, mit Transparenz).
# Aufruf: powershell -ExecutionPolicy Bypass -File symbole-exportieren.ps1 <kacheln.json> <zielordner>
param([string]$Kacheln, [string]$Ziel)

Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

public static class ShellSymbol {
    [ComImport, Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellItemImageFactory {
        [PreserveSig] int GetImage(SIZE size, int flags, out IntPtr phbm);
    }
    [StructLayout(LayoutKind.Sequential)] struct SIZE { public int cx; public int cy; }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    static extern void SHCreateItemFromParsingName(string path, IntPtr pbc,
        [MarshalAs(UnmanagedType.LPStruct)] Guid riid,
        [MarshalAs(UnmanagedType.Interface)] out IShellItemImageFactory item);

    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);

    public static void Speichern(string parsingName, int groesse, string datei) {
        IShellItemImageFactory f;
        SHCreateItemFromParsingName(parsingName, IntPtr.Zero,
            new Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), out f);
        IntPtr hbm;
        SIZE s = new SIZE { cx = groesse, cy = groesse };
        // 0x4 = SIIGBF_ICONONLY, 0x1 = SIIGBF_BIGGERSIZEOK
        int hr = f.GetImage(s, 0x4 | 0x1, out hbm);
        if (hr != 0) throw new Exception("GetImage HRESULT 0x" + hr.ToString("X8"));
        try {
            // Image.FromHbitmap verwirft den Alphakanal, daher die Rohdaten selbst kopieren.
            using (Bitmap tmp = Image.FromHbitmap(hbm)) {
                Rectangle r = new Rectangle(0, 0, tmp.Width, tmp.Height);
                BitmapData quelle = tmp.LockBits(r, ImageLockMode.ReadOnly, tmp.PixelFormat);
                using (Bitmap ziel = new Bitmap(tmp.Width, tmp.Height, quelle.Stride,
                                                PixelFormat.Format32bppArgb, quelle.Scan0)) {
                    ziel.Save(datei, ImageFormat.Png);
                }
                tmp.UnlockBits(quelle);
            }
        } finally { DeleteObject(hbm); }
    }
}
'@

New-Item -ItemType Directory -Force -Path $Ziel | Out-Null
$liste = Get-Content -Raw -Encoding UTF8 $Kacheln | ConvertFrom-Json
foreach ($k in $liste.kacheln) {
    $datei = Join-Path $Ziel ($k.id + '.png')
    try {
        [ShellSymbol]::Speichern('shell:AppsFolder\' + $k.startmenue, 96, $datei)
        "ok      $($k.id)"
    } catch {
        "FEHLER  $($k.id): $($_.Exception.Message)"
    }
}
