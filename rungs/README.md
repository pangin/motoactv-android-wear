# Rungs

One file per rung. Each one records the plan, what was measured, what was tried and how it ended,
in the order it happened. The rungs and their gates are defined in [`../docs/ladder.md`](../docs/ladder.md).

| Rung | Build | Log | State |
|---|---|---|---|
| 0 | stock 2.3.4 | [`00-baseline.md`](00-baseline.md) | in progress |
| 1 | `KGW42N` (4.4W.1) | [`01-kgw42n.md`](01-kgw42n.md) | in progress: Android Wear starts to its setup screen on the panel; touch, buttons and backlight work, Bluetooth turns on, data survives a restart, the battery is charged while Wear runs, the sensor processor is programmed and Android lists the watch's sensors. SurfaceFlinger composes through the PowerVR driver, through a screen off and on as well; that image is the one to install (twenty-fifth attempt). Touch and buttons work under it by hand, the long press of the power button opens Wear's settings, the accelerometer delivers, and the home shows its watch face (twenty-sixth and twenty-seventh attempts). Motorola's round faces fit the panel and the home's list offers two faces built here for a rectangle (twenty-ninth attempt, by snapshots and injected input); the face chosen is kept over a restart (thirtieth). The light sensor reports (one value indoors, low on its scale; not tried under a strong light, and taken as working by the watch's owner). By hand the home's list of faces opens and both kinds of faces are chosen in it; "Reset device" in Wear's settings leads to the stock firmware and wipes nothing (thirty-first). The owner finds the round faces fine on the panel, which closes the GPU step; Motorola's health part, for sensors the watch lacks, is switched off in the data image, with nothing gained in memory (thirty-second). Google's Fitness, which needs a step counter and a heart rate sensor, is out of the image, and the home's list no longer offers steps and heart rate (thirty-third); the firmware and programs of Moto 360 hardware the watch lacks are out as well (thirty-fourth). In one cold start of the five since a face built here was chosen, the home's face stayed black: SurfaceFlinger's swap into the display the home shows the face through failed (thirty-fourth, second start); cause open. Open: that, pairing, the clock (left until a phone is paired). Wi-Fi: by the owner's decision at rung 6, whose Android Wear can use it; 4.4W is built without it above the driver (thirty-first and thirty-second entries of the log) |
| 2 | `KGW42R` (4.4W.1) | | |
| 3 | `KNX01S` (4.4W.2) | [`03-knx01s.md`](03-knx01s.md) | taken up before rung 2: prepared on a PC, not on the watch yet |
| 4 | `LWX48T` (5.0.1) | | |
| 5 | `LWX49L` (5.0.2) | | |
| 6 | `LDZ22O` (5.1.1) | | |
| 7 | `LCA44B` (5.1.1) | | |
| 8 | `MEC23I` (6.0.1) | | |
