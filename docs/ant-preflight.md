# KGW42N ANT+ offline preflight

Run the preflight against the stock system partition backup and a KGW42N recovery image.
It reads both images in place and prints command counts, opcodes, address overlap and
whether the recovery's command stream matches the stock firmware. The BTS checks cover
the send/wait format produced by `hci2bts.py`.

```sh
python3 -B scripts/ant-preflight.py <stock-system-backup> <kgw42n-recovery>
```

The lean W.1 recovery has exactly the 172 stock Bluetooth commands in
`firmware/image/TIInit_7.6.15.bts`. The ANT file adds a distinct stream of 133 commands.
Its 124 write-memory commands (`0xff05`) cover addresses disjoint from the Bluetooth
stream's 98 writes. The ANT stream also contains other vendor commands, including
`0xfd0c`, which also occurs in the Bluetooth stream. Address separation alone cannot
establish safe firmware ordering, controller readiness or concurrent radio operation.

## Stock controller and client paths

- `libbluedroid.so` exports `enableANT`. It calls `bt_enable`, opens a raw HCI socket bound
  to `hci0` and passes `/system/etc/firmware/wl1271_ANT.bin` to `load_firmware`. The loader
  writes the H4 command packets through that socket after Bluetooth has been enabled.
  The stock BT bring-up uses `hciattach` on `/dev/ttyS1`.
- `libant_stack.so` uses `AF_BLUETOOTH`, `SOCK_RAW` and `BTPROTO_HCI` and binds by HCI
  device index. It wraps ANT messages in vendor opcode `0xfdd1`. The asynchronous read
  path accepts HCI event `0xff` with payload prefix `00 05`.
- In W.1, KIM sends the Bluetooth BTS during TI shared-transport initialization and
  the Wear Bluetooth stack owns `/dev/hci_tty`. The TI driver's `tty_hci` registers
  H4 event, ACL and SCO channels and passes them to that character device. There is
  no kernel `hci0` for this transport. The ANT command and event envelope fits the
  existing H4 framing. The stock raw socket client and loader still require an HCI
  device that this Wear path does not create. See [TI shared transport patch 0005](../kernel/patches/g2/0005-ti-st-shared-transport-for-wl1271.patch).

To reproduce the stock observations, extract the two libraries from the stock backup
with `scripts/ext4.py extract` and inspect them on the host. The disassembly tool requires
Capstone. Keep the extracted files outside version control.

```sh
python3 -B scripts/ext4.py extract "$STOCK" /lib/libbluedroid.so "$WORK/libbluedroid.so"
python3 -B scripts/ext4.py extract "$STOCK" /lib/libant_stack.so "$WORK/libant_stack.so"
python3 -B scripts/elfdis.py "$WORK/libbluedroid.so" thumb
python3 -B scripts/elfdis.py "$WORK/libant_stack.so" thumb
```

In the inspected stock build, `enableANT` begins at `0x1a9c` and passes the firmware path
to `load_firmware` at `0x1b20`. The client calls `socket` at `0x1440`, builds the vendor
command in the block starting at `0xf90` and checks the vendor event at `0xeec`.

## Single-owner integration

The first controller trial should run through the existing Wear Bluetooth owner after
its normal initialization. That owner needs to serialize firmware commands and
`0xfdd1` with other Bluetooth HCI traffic, account for command credits and completion
status, and route the matching vendor events back to the ANT client. The backend also
needs to handle controller reset or Bluetooth restart before advertising ANT support.
A command or firmware failure should leave the existing Wear Bluetooth recovery path
available.

The offline check leaves the recovery, kernel and Bluetooth userspace unchanged. ANT+
acceptance still requires discovery and changing readings from a real sensor, loss and
reacquisition, and a working Wear phone link during and after the ANT session.
