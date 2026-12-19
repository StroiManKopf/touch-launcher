# Holt das Windows-Symbol einer App (shell:AppsFolder\<AppID>), Datei oder eines Ordners als PNG mit Transparenz.
# Aufruf: powershell -NoProfile -ExecutionPolicy Bypass -File symbol_holen.ps1 -Name <Parsing-Name> -Datei <png> [-Groesse 256]
# Beendet mit 0 bei Erfolg, mit 1 bei Fehler.
param([string]$Name, [string]$Datei, [int]$Groesse = 256)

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

try {
    [ShellSymbol]::Speichern($Name, $Groesse, $Datei)
    exit 0
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
