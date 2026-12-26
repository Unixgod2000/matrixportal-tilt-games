# Hardware

| Part | Notes |
| --- | --- |
| [Adafruit Matrix Portal S3](https://learn.adafruit.com/adafruit-matrixportal-s3) | ESP32-S3 with a built-in LIS3DH accelerometer, UP and DOWN buttons, and a HUB75 plug |
| 64x32 HUB75 RGB LED panel, P2.5 | 1/16 scan (four address lines). Other pitches should work if the panel is 64x32 with the same scan |
| Panel power cable | Usually included with the panel |
| 5 V USB-C supply and cable | The cable must carry data to copy files to the board |
| 3D printed case (optional) | See below |

No soldering and no extra sensors are needed.

## 3D printed case

[LED Matrix 64x32 w/ ESP32 M4 Matrix Portal Housing](https://makerworld.com/models/1583919) by Mathias (Coach_Sylv) on MakerWorld.

- It is listed for the older Matrix Portal **M4**. The page says other compatible boards can be used. Check the fit with your S3, and that you can still reach the buttons and USB port.
- Listed print settings: PLA, 0.28 mm layers, 2 walls, 15% infill, no supports, about 106 g and 2 hours.
- The model has its own license, which doesn't allow the files to be redistributed. That is why this repository only links to it.

## Not included: sound

The board has no speaker or analog audio output. [wiring.md](wiring.md) lists two ways to add sound, but the games don't use it yet.
