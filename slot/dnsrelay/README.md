# DNS fallback over the phone

The 2.6.32 port can carry TCP through ClockworkProxy, but its native UDP path
does not reliably return DNS replies. The optional board service takes only
outbound UDP port 53 addressed to the donor's two IPv4 DNS servers. It maps
each to a separate loopback socket and forwards the message to the same server
over TCP, inside the existing phone connection. It does not change the resolver
setting, add a hosts override, open a LAN listener, or forward unrelated UDP.

The static executable drops to Android's nobody UID with the inet supplementary
group before opening sockets. `KNX01S` sends only the connections of the system
image's packages and of root to the phone, so there it runs as shell, whose
package is one of them (`build.sh --uid 2000`). Its supervisor sets the donor source address on
an unconfigured IFB device, installs rules after both sockets bind, and removes
its rules on exit. Responses must match the transaction ID and have the response
flag set. Upstream socket work has a bounded deadline.

To package it for KGW42N:

1. Run `bash slot/dnsrelay/build.sh <relay-output>` to build the ARM executable.
2. Use a kernel with CONFIG_IFB and the existing Clockwork proxy options enabled.
3. Pass the relay output as the seventh argument to `slot/kgw42n/build.sh` after the
   Bluetooth firmware argument. Use an empty sixth argument if intentionally
   omitting the firmware. Omitting the relay preserves the original build.
4. Verify the ramdisk includes the init file and both files under /sbin.
   Follow the project's backup procedures before staging; building does not
   write either phone or watch.

See [validation](../../docs/validation.md) for temporary on-watch test results and the remaining cold-boot
checks.
