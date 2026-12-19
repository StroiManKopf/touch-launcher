// Touch-Chip des Waveshare ESP32-S3-Touch-LCD-2.8 an I2C: V1 hat einen CST328, V2 einen CST3530.
// Welcher verbaut ist, wird beim Start erkannt. Koordinaten kommen im Hochformat des Panels
// (x 0..239, y 0..319); das Drehen ins Querformat erledigt anzeige.cpp.
#pragma once
#include <stdint.h>

bool beruehrung_start();                        // false, wenn keiner der beiden Chips antwortet
bool beruehrung_lesen(uint16_t *x, uint16_t *y);  // true mit dem ersten Punkt, solange ein Finger aufliegt
