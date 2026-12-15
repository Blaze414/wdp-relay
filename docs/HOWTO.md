# How-to guides

All of these assume the relay is running (`python3 portal_proxy.py <phone ip>`) and `http://127.0.0.1:8097` is open in your browser.

## Install an app

1. In **Deploy apps**, next to *Select the application package*, press **Browse...** and pick the `.appx`, `.appxbundle` or `.xap`.
2. If the app is signed with your own certificate, press the second **Browse...** and pick its `.cer`. The certificate is installed along with the package, so you only need it the first time. It does no harm to include it again.
3. If the app needs other packages, tick **Allow me to select framework packages** or **Allow me to select optional packages** and pick them.
4. Press **Install**. The text under the button shows the upload progress, then *Installing…*, then the result.

When it finishes, the app is selected under **Installed apps**.

To update an app, install the new package the same way. Its version must be higher than the installed one, or the phone refuses it with `0x80073CFB`.

### Check that the upload arrived intact

For each package you upload, the relay prints a line like this in its terminal:

```
upload: package 792078 bytes, sha256 d4e9ec78...
```

Compare it with the file you built:

```bash
shasum -a 256 MyApp_1.0.0.0_neutral.appx
```

If the hashes match, any install error comes from the package itself, not the upload.

## Start, remove or inspect an installed app

1. In **Installed apps**, pick the app in the list. Sideloaded apps are marked *(App)*, Windows Phone 8 apps *(XAP)*.
2. Its version, publisher, full package name and users appear below the list.
3. Press **Start** to open it on the phone, or **Remove** to uninstall it. Removing an app deletes its data on the phone.

Built-in apps can't be removed. For those, *Remove* is greyed out and the reason shows in red.

## Stop a running app

**Running apps** lists the apps running on the phone and refreshes every 5 seconds. Press **✕** at the start of a row to stop that app.

To keep the list still while you read it, press **Pause updates**. Press **Resume updates** to start again, or **Refresh apps** for a single update.

## Use the phone's other pages

The list on the left has the phone's other Device Portal workspaces, such as File explorer, Running processes, Performance, Device manager, Networking and Crash data. They open the phone's own pages through the relay, restyled to match. Live views such as the Performance graphs and Realtime ETW tracing update as normal. **Apps manager** brings you back.

## Pair with the phone

If Device Portal authentication is on, the Apps manager page shows a yellow bar asking you to pair.

1. Follow the link in the bar. It opens the phone's own page.
2. On the phone, go to **Settings → Update & security → For developers** and tap **Pair**.
3. Type the code shown on the phone into the browser.
4. Go back to `http://127.0.0.1:8097`.

Only type the code into your own browser. The relay doesn't store or print it.

## Restart or shut down the phone

Use **Power** at the top right. You're asked to confirm first.

## Use a different phone or address

Stop the relay with Ctrl+C and start it again with the other address:

```bash
python3 portal_proxy.py 192.168.1.42
```

## Troubleshooting

### "Cannot reach the phone" or 502 errors

- The phone is asleep. Wake it, unlock it, and keep the screen on during installs.
- Device Portal is off. Check **Settings → Update & security → For developers**.
- The phone's IP address changed. It's shown on the same settings page. Restart the relay with the new address.

### "No route to host" while `ping` works

macOS is blocking Python from your local network. Turn on the app you run the relay from (Terminal, iTerm, your editor) and Python in **System Settings → Privacy & Security → Local Network**. Then try again; there's no need to restart the relay.

### The install fails

- `0x80073CFB`: a package with the same version is already installed but has different contents. Raise the version and rebuild.
- A certificate error: include the `.cer` the package was signed with.
- Anything else: check the SHA-256 line (see above), then try the phone's own Apps manager page. It's linked from the yellow bar, or open `http://127.0.0.1:8097/default.htm`.

### A page stays empty

The phone fell asleep while the page was loading. The relay's terminal shows `-> unreachable` for those requests. Wake the phone and reload the page.

### The page is blank or out of date

Reload it. The relay always serves the current `portal/index.html` and tells the browser not to cache it.
