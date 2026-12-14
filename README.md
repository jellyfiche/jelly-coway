# Coway Local

A Home Assistant custom integration for the Coway Airmega 400S (AP-2015E, the model with the WIZnet
Wi-Fi module). It works on the home network only: no Coway account, no IoCare app, no cloud.

Not the same project as [scottjg/coway-local](https://github.com/scottjg/coway-local), which is also shown as
"Coway Local" and covers newer Coway models; this one (domain `jelly_coway`) is for the 400S, which that one
cannot set up.

The purifier cannot be told where its server is. It always asks Google's DNS (8.8.8.8) for
`iocgwo.coway.co.kr` and connects there on port 9090. So your router has to answer that one question
with Home Assistant's address, and this integration plays the server.

**Status: working on one 400S** (module firmware V0.0.0.13). See "What is proven" below.

## What you need

1. **The purifier on your Wi-Fi.** Without the app, use the setup tool of
   [shihanqu/coway-400s-local](https://github.com/shihanqu/coway-400s-local) (hold Wi-Fi + Light for
   3 seconds, join the `Airmega_400s` hotspot, send the Wi-Fi name, password and label serial).
2. **A fixed IP address** for the purifier in your router.
3. **A DNS redirect for that one device.** Either of:
   - a router rule (destination NAT) that sends the purifier's DNS traffic for `8.8.8.8:53` to a DNS
     server you run (Pi-hole, AdGuard Home, dnsmasq), plus a local record there:
     `iocgwo.coway.co.kr` -> Home Assistant's IP; or
   - a router rule that sends the purifier's TCP traffic for port 9090 to Home Assistant's IP.
4. **The purifier must be able to reach Home Assistant on TCP 9090.** Nothing else needs to be open,
   and the purifier can be blocked from the internet.

## Install

Needs Home Assistant 2026.10 or newer and [HACS](https://hacs.xyz).

1. In HACS, open the three-dot menu and choose **Custom repositories**.
2. Add `https://github.com/jellyfiche/jelly-coway` with the type **Integration**.
3. Download **Coway Local** and restart Home Assistant.
4. **Settings > Devices & services > Add integration**, choose it, keep port 9090.
5. Restart the purifier (unplug it for ten seconds). It appears by itself when it connects.

## What you get

| Entity | What it is |
|---|---|
| Fan | Power, three speeds, and the modes Smart and Sleep. Choosing a speed leaves Smart mode. |
| Lights | The display and air quality lights, on or off. |
| Sensor sensitivity | Sensitive, Moderate or Insensitive. |
| Off timer | Off, 1, 4 or 8 hours. |
| PM10, Room brightness | The 400S measures PM10 only; a PM2.5 entity appears if a unit reports it. |
| Pre-filter life left, Max2 filter life left | In percent. |
| Air quality level | The purifier's own grade; 1 is the cleanest. |
| Pre-filter, Max2 filter | Fine, or needs cleaning / replacing. |
| Connection | Whether the purifier is connected to Home Assistant. |

An entity appears only once the purifier has reported its value. "Download diagnostics" on the
integration lists every numbered value the purifier has sent, including ones not understood yet.

## What is proven

Seen working on a real 400S: Wi-Fi setup without the app, the DNS redirect, the connection, live PM10 and
filter readings, power on and off, the three speeds, Smart and Sleep modes, lights, off timer, sensor sensitivity.

Unknown: the meaning of the air quality level's
scale, a purifier that was never registered with Coway. The purifier accepts only a SHA-1 signed certificate;
the integration makes one itself.

## Security

The purifier's Wi-Fi module only speaks TLS 1.0 with a certificate nobody checks. Treat the
connection as unencrypted: keep the purifier on a network you trust or isolate, and **never forward
port 9090 from the internet**. The integration accepts connections only on that port and only speaks
the purifier's protocol.

## Credits

- [shihanqu/coway-400s-local](https://github.com/shihanqu/coway-400s-local) (MIT) worked out how the
  400S is set up and how it talks; this integration follows its protocol notes.
- [scottjg/coway-local](https://github.com/scottjg/coway-local) (MIT) documents the meaning of the
  numbered settings and measurements on newer Coway models, which the 400S shares in part.

- The icon is the one of scottjg/coway-local (MIT).

Not affiliated with Coway.
