// Stromversorgung im Akkubetrieb: Wird das Board mit der PWR-Taste eingeschaltet,
// muss die Firmware die Versorgung selbst halten, sonst geht es beim Loslassen wieder aus.
#pragma once

void strom_start();   // als Erstes in setup() aufrufen, solange die PWR-Taste noch gedrückt ist
