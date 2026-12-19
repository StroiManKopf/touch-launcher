// Die Tasten am Board: BOOT (GPIO 0) und PWR (GPIO 6).
//   2 Sekunden halten  -> Display komplett aus (Panel schläft, kein Licht, Touch reagiert nicht)
//   kurz drücken       -> wieder an (im eingeschalteten Zustand: kurzer Hinweis auf dem Display)
#pragma once

void tasten_starten();      // nach strom_start() aufrufen
void tasten_schleife();     // regelmäßig aus loop() aufrufen
bool tasten_display_aus();  // true, solange das Display per Taste ausgeschaltet ist
