# Wiring

Disconnect USB before connecting or changing anything.

1. Remove the protective tape from the two metal standoffs on the Matrix Portal S3, if it is still there.
2. Plug the board straight into the panel's HUB75 **input** connector. The board should overhang the edge of the panel.
3. Connect the panel's power cable to the board's screw terminals: **red to +5V, black to GND**.
4. Plug the other end into the panel's power connector, matching the markings on the panel.
5. Connect USB-C.

> **Warning:** the +5V and GND screw terminals are outputs. Don't feed power into them while USB is connected, or you could damage the board.

These steps follow [Adafruit's Matrix Portal S3 guide](https://learn.adafruit.com/adafruit-matrixportal-s3), which has photos.

## Pins used by the code

Everything is on the board already. This is for reference.

| Function | CircuitPython names |
| --- | --- |
| Colors | `MTX_R1` `MTX_G1` `MTX_B1` `MTX_R2` `MTX_G2` `MTX_B2` |
| Row address | `MTX_ADDRA` to `MTX_ADDRD` |
| Clock, latch, enable | `MTX_CLK` `MTX_LAT` `MTX_OE` |
| Accelerometer | `board.I2C()`, address `0x19` |
| Buttons | `BUTTON_UP` `BUTTON_DOWN`, active low |

## Ideas for adding sound

The code doesn't support these yet, and the wiring is untested.

| Option | Connect |
| --- | --- |
| Passive piezo buzzer | A3 and GND |
| MAX98357A I2S amplifier and speaker | A2 to BCLK, A3 to LRC, A4 to DIN, plus 3V and GND |

Don't connect a bare speaker straight to a pin. It draws more current than the pin can supply.
