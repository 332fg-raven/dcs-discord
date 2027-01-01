# Overlay

[Back to the README](../README.md)

The overlay shows who is speaking in the voice channel you are in, and follows you when you change
channel. It can also show a [list of voice channels](channels.md#channel-list) to join one.

## Options

Under **Options > Special > DCS Discord Overlay**, all on by default:

| Option | Effect |
|---|---|
| Show who is speaking | Turns the overlay on or off |
| Show self | Includes your own name |
| Show join/leave | Gray "joined" and "left" lines, which stay for 5 seconds |
| Show channel name | A line with your voice channel and the number of people in it, such as "Squadron Ops (5)" |
| Start the DCS-Discord app with DCS | The last one on the page. See [starting with DCS](installation.md#starting-with-dcs) |

**Text shadow**, under the two [colors](#day-and-night) and on by default, draws a thin black shadow behind the text, so that it stays readable
against a bright sky. It is kept in [`settings.ini`](settings.md#text-shadow): **OK** saves it there
and **Cancel** drops it.

## Day and night

The overlay has a primary and a secondary color, such as one for day and one for night. On the
Options page, `>` marks the one in use. To switch
between them, bind **Overlay: primary / secondary color** under **Options > Controls > DCS-Discord**.

The same page as the options above shows both, each as `#rrggbb` with a sample. Type a value and press
Enter, or press **Pick color** for a picker with ready-made swatches, red, green and blue values and a **Br** slider that makes the
chosen color darker or brighter.

The color you pick is the one speakers are shown in. Your channel is shown lighter and the other
channels darker. White gives blue and white. For four colors of your own, edit
[`settings.ini`](settings.md#colors).

**OK** saves a new color to `settings.ini` and **Cancel** drops it. The page shows what the app last
reported; if the app is not running, a saved color reaches it the next time the overlay hears from it.

To change the brightness, bind **Overlay: brighter text** and **Overlay: dimmer text**. Brightness goes
from 25% to 100% of the chosen colors in steps of 5 and is remembered. It has no effect on black text.
To use another step, set [`brightness_step`](settings.md#brightness-step) in `settings.ini`.

None of these keys has a default.

## Moving the overlay

**Left Windows + Esc** switches between windowed and transparent mode. In windowed mode, drag the
title bar to move the overlay; the position is remembered. Change the key, or add a joystick button,
under **Options > Controls > DCS-Discord**. The title bar shows whatever is bound.
