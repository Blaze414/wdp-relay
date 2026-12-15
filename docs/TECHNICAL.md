# Technical notes

## Why a relay is needed

Windows 10 Mobile's Device Portal (build 15063 and earlier) serves HTTPS with TLS 1.0/1.1 and old cipher suites. Current browsers have removed these and give no way to continue, so the portal can't be opened at all.

`portal_proxy.py` accepts plain HTTP from the browser on `127.0.0.1:8097` and opens its own HTTPS connection to the phone with a deliberately permissive TLS context:

| Setting | Value | Why |
|---|---|---|
| `minimum_version` | `TLSv1` | The phone offers nothing newer |
| Ciphers | `DEFAULT:@SECLEVEL=0` with OpenSSL, `ALL` with LibreSSL | Allows the phone's old suites; LibreSSL has no security levels |
| `OP_LEGACY_SERVER_CONNECT` | on | The phone doesn't support secure renegotiation |
| Certificate checks | off | Device Portal uses a self-signed certificate |

## Request flow

```
browser ──HTTP──▶ 127.0.0.1:8097 (portal_proxy.py) ──TLS 1.0──▶ phone:443 (Device Portal)
```

For each request the relay works as follows:

1. **`GET` or `HEAD` for `/` or `/index.html`.** The relay serves `portal/index.html` from disk with `Cache-Control: no-store`. Nothing goes to the phone. `/__relay/theme.css` and `/__relay/theme.js` are served from `portal/` the same way.
2. **WebSocket upgrades.** A request with `Upgrade: websocket` is tunnelled. The relay opens a TLS connection to the phone and sends the upgrade request (with `Host`, `Origin` and `Referer` rewritten), then copies bytes in both directions until either side closes.
3. **Anything else.** The relay reads the whole request body and copies the headers.
   - It drops hop-by-hop headers (`Connection`, `Keep-Alive`, `Transfer-Encoding`, `Upgrade` and so on).
   - It sets `Host` to the phone's address.
   - It rewrites `Origin` and `Referer` from `http://127.0.0.1:8097` to `https://<phone>`, so the phone's CSRF checks pass.
4. **Sending it on.** The relay opens a fresh connection to the phone and sends the request.
   - The connection attempt times out after 10 s, so a sleeping phone fails quickly.
   - After that the timeout is 300 s, because uploading and installing a large package can take minutes.
5. **The response.** The relay reads the whole response and sends it back.
   - `Location` headers are rewritten back to the relay's address.
   - The phone's main page (an `.htm` or `text/html` response that contains the portal header) gets the theme added before `</head>`; see below. The relay unzips it first if the phone sent it gzipped, and drops `Content-Encoding`, `ETag` and `Last-Modified`, because the body changed. Tool pages are fragments the main page loads into itself, so they're left alone.
   - `Set-Cookie` headers lose `Secure`, `Domain=` and `SameSite=None`. Otherwise the browser would drop the phone's session and CSRF cookies on plain HTTP, and Safari drops them even on 127.0.0.1.
6. **Failures.** If the phone can't be reached, the relay answers `502` with a plain-text explanation.

The server is threaded (`ThreadingMixIn`), so the page's polling doesn't block an upload.

## Logging

The relay logs one line per request: method, path without its query string, and status. The query string is left out because pairing sends the PIN in one.

For uploads it also logs the size and SHA-256 of the package inside the multipart body. It finds the package by its first zip local-file header (`PK\x03\x04`) and its end-of-central-directory record (`PK\x05\x06`), including the zip comment. If the body holds a certificate and a package, only the package is hashed.

## The Apps manager page

`portal/index.html` is a single file of HTML, CSS and ES5 JavaScript with no libraries. It calls the same REST endpoints, in the same way, as the phone's own `js/rest.js`.

### CSRF

Device Portal sets a `CSRF-Token` cookie. Every request that isn't `GET` must echo it in an `X-CSRF-Token` header. The page does this for every POST and DELETE, exactly as `rest.js` does.

### Endpoints used

| What | Request | Notes |
|---|---|---|
| Install | `POST /api/app/packagemanager/package?package=<file name>` | `multipart/form-data`. Each field is named after its file: the package first, then the `.cer`, then dependencies. Answers `202` |
| Install progress | `GET /api/app/packagemanager/state` | `204` means still installing. `200` means finished, with `Success`, `Code`, `CodeText` and `Reason` in the body. `404` means no install is running |
| Installed apps | `GET /api/app/packagemanager/packages` | `InstalledPackages[]`: `Name`, `PackageFullName`, `PackageRelativeId`, `Publisher`, `Version{Major,Minor,Build,Revision}`, `CanUninstall`, `UninstallDeniedReason`, `IsXAP`, `RegisteredUsers[]` |
| Remove | `DELETE /api/app/packagemanager/package?package=<PackageFullName>` | |
| Start | `POST /api/taskmanager/app?appid=<base64 PackageRelativeId>` | |
| Running apps | `GET /api/resourcemanager/processes` | `Processes[]`. The page shows those with a `PackageFullName`: `ImageName`, `AppName`, `CPUUsage`, `PrivateWorkingSet`, `WorkingSetSize`, `TotalCommit`, `Version` |
| Stop a process | `DELETE /api/taskmanager/process?pid=<ProcessId>` | |
| Current user | `GET /api/users/activeuser` | Not on every phone; the line is hidden if it fails |
| Restart, shut down | `POST /api/control/restart`, `POST /api/control/shutdown` | |

GET requests carry a `_=<timestamp>` parameter so that no cache answers in the phone's place.

A `401` or `403` from any call shows the pairing bar, which links to the phone's own page.

### Tabs that are greyed out

The desktop Device Portal's *Network*, *Run from Network* and *Install Certificate* tabs have no matching endpoint in this phone's API (`rest.js` has none), so they're shown but disabled. A certificate is installed by adding it to a package upload, which is what the phone's own page does too.

### Look

The colours and sizes are taken from the phone's own `css/common.css`, as rendered:

- header `#0078d7`;
- workspace list `#0060ac`, with the selected item `#005496`;
- page `#f2f2f2`, with white panels;
- primary buttons `#0078d7`.

Icons are inline SVG, because the portal's Segoe MDL2 Assets icon font isn't on a Mac. Text uses Segoe UI where it's installed and falls back to the system sans-serif.

## The phone's own pages

`portal/theme.css` restyles the phone's pages to match the Apps manager page:

- **Header and list:** a 32 px header and a 184 px workspace list with 26 px rows. The page's own sizing assumes a 48 px header and a 254 px list, so the CSS also resizes the body and content wrapper.
- **Type and controls:** the same 12 px body text, 19 px panel titles, grey 23 px buttons, inputs with a 1 px border, and table type.
- **Icons:** the header, list and navigation icons are drawn as SVG masks in the text colour. The phone's stylesheet asks for symbols (`\E700`, `\E11B`, `\E170`, `\E07D`, `\E0E2`, `\E27E` and others) that its own icon font, `/fonts/MgmtMDL2.woff`, doesn't contain, so they showed as empty boxes. Icons that the font does contain, such as folders, devices and battery levels, still use it.
- **Tables:** the same 12 px cells with hairline borders, in 26 px rows.

`portal/theme.js` does three things:
- It wraps `Slick.Grid` so that every table the tools create uses 26 px rows, the same as the Apps manager page. Slickgrid places rows in script from the `rowHeight` option, which every tool sets to 36.5, so CSS alone can't change it. `slick.grid.js` loads before the theme script and the tools load after it, so the wrapper reaches every grid.
- It sends *Apps manager* in the list to the relay's page at `/`.
- It fires a `resize` once the page has loaded, so the page measures the shorter header again.

## Limits

- **Whole bodies are buffered.** Requests and responses are held in memory, so a large file download goes through as one block, without a progress bar.
- **Requests before the WebSocket handshake ends.** The tunnel copies from the raw socket, so bytes the browser sends before the phone answers the upgrade would be lost. Browsers don't send any, so this doesn't happen in practice.
- **One phone at a time.** Run a second copy with a different `LISTEN` port in the source to reach another phone.
