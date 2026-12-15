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

1. **`GET` or `HEAD` for `/` or `/index.html`.** The relay serves `portal/index.html` from disk with `Cache-Control: no-store`. Nothing goes to the phone.
2. **Anything else.** The relay reads the whole request body and copies the headers.
   - It drops hop-by-hop headers (`Connection`, `Keep-Alive`, `Transfer-Encoding`, `Upgrade` and so on).
   - It sets `Host` to the phone's address.
   - It rewrites `Origin` and `Referer` from `http://127.0.0.1:8097` to `https://<phone>`, so the phone's CSRF checks pass.
3. **Sending it on.** The relay opens a fresh connection to the phone and sends the request.
   - The connection attempt times out after 10 s, so a sleeping phone fails quickly.
   - After that the timeout is 300 s, because uploading and installing a large package can take minutes.
4. **The response.** The relay reads the whole response and sends it back.
   - `Location` headers are rewritten back to the relay's address.
   - `Set-Cookie` headers lose `Secure`, `Domain=` and `SameSite=None`. Otherwise the browser would drop the phone's session and CSRF cookies on plain HTTP, and Safari drops them even on 127.0.0.1.
5. **Failures.** If the phone can't be reached, the relay answers `502` with a plain-text explanation.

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

## Limits

- **No WebSockets.** The relay drops the `Upgrade` header, so pages that stream over a WebSocket don't update: Performance graphs, Realtime ETW tracing and the original Running processes view. The Apps manager page polls instead.
- **Whole bodies are buffered.** Requests and responses are held in memory, so a large file download goes through as one block, without a progress bar.
- **One phone at a time.** Run a second copy with a different `LISTEN` port in the source to reach another phone.
