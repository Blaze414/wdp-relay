# wdp-relay

**Use a Windows 10 Mobile phone's Device Portal from a modern browser on a Mac.**

Windows 10 Mobile's Device Portal only speaks TLS versions that current browsers refuse outright, with no way past the warning. `wdp-relay` is a single Python file. It listens on `http://127.0.0.1:8097`, on your Mac only, and talks the old TLS to the phone for you.

At `/` it serves its own **Apps manager** page, laid out like the desktop Windows Device Portal. Every other path is passed straight through to the phone, so the phone's own pages still work too. The relay restyles those pages to match, and passes their WebSockets through, so live views like Performance and Running processes update.

- **Deploy apps:** install an `.appx`, `.appxbundle` or `.xap` with its signing certificate, plus optional or framework packages, with upload progress and the install result.
- **Installed apps:** see each app's version, publisher, full name and users, then remove or start it.
- **Running apps:** see the phone's running apps with CPU and memory use, refreshed every 5 seconds, and stop any of them.
- **Other workspaces:** File explorer, Running processes, Performance, Realtime ETW tracing, Device manager, Networking, Crash data and the rest open the phone's own pages, restyled to match the Apps manager page.

![The Apps manager page](docs/apps-manager.png)

![The phone's Running processes page through the relay, restyled to match and updating live](docs/running-processes.png)

![The phone's Performance page through the relay, restyled to match, with live graphs](docs/performance.png)

Python 3.8 or later, standard library only. No dependencies.

## Quick start

1. On the phone, turn on **Settings → Update & security → For developers → Developer mode** and **Device Portal**. Note the phone's IP address shown there.
2. On the Mac, run:

   ```bash
   python3 portal_proxy.py 192.168.86.97
   ```

   Replace the address with your phone's.
3. Open **http://127.0.0.1:8097** in your browser.

If the phone asks for pairing, open one of the other workspaces in the list and type the code shown on the phone.

## Documentation

- [How-to guides](docs/HOWTO.md): installing apps and certificates, pairing, managing apps, and troubleshooting.
- [Technical notes](docs/TECHNICAL.md): how the relay works, the Device Portal API calls the page makes, and the security model.

## Privacy and security

- The relay listens on `127.0.0.1` only, so other devices on your network can't use it.
- It prints only the method, path and status of each request, plus the size and SHA-256 of any app package you upload. Query strings are never printed, because the pairing code travels in one.
- It doesn't check the phone's certificate, because Device Portal uses a self-signed one. Use it on a network you trust.

## Files

| Path | What it is |
|---|---|
| `portal_proxy.py` | The relay |
| `portal/index.html` | The Apps manager page served at `/` |
| `portal/theme.css`, `portal/theme.js` | The look added to the phone's own pages |
| `docs/` | How-to guides and technical notes |
