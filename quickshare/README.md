# quickshare

A tiny, dependency-free file share server for your Tailscale tailnet.

- **Browser UI**: directory listings, download links, an upload form and drag-and-drop uploads.
- **WebDAV**: `PUT`, `DELETE`, `MKCOL`, `PROPFIND` (Depth 0/1), `OPTIONS`, `LOCK`/`UNLOCK`, so
  phone/desktop WebDAV clients can browse and upload.
- **Private by default**: binds to your Tailscale IPv4 address and requires HTTP Basic auth with a
  randomly generated password.
- **Single file**: `quickshare` is one executable Python 3 script using only the standard library
  (no `pip install`, no virtualenv).

## Quick start

```bash
cd /home/sarath/projects/quickshare

# Share a folder (default: current directory) on your Tailscale IP, port 8080.
./quickshare ~/Downloads

# Explicit bind address / port and no authentication (tailnet-only exposure recommended).
./quickshare ~/Downloads --bind 127.0.0.1 --port 9000 --public

# Pick your own credentials, shut down after 10 minutes idle, cap uploads at 100 MB.
./quickshare ~/Downloads --user alice --password 'choose-something-long' \
    --idle-timeout 600 --max-upload-mb 100

# Or put it on PATH:
ln -s /home/sarath/projects/quickshare/quickshare ~/.local/bin/quickshare
quickshare --help
```

Startup prints a summary like:

```text
quickshare 1.0.0
Root:          /home/sarath/Downloads
Bind:          100.84.12.34:8080
Local URL:     http://100.84.12.34:8080/
Tailscale URL: http://100.84.12.34:8080/
Auth:          HTTP Basic required
User:          share
Password:      Xy7...generated...
Idle timeout:  900s (server stops after this long without requests)
Max upload:    512 MB
Press Ctrl+C to stop.
```

URLs never embed credentials. Open the URL in a browser and enter the printed username/password
when prompted (the browser then caches them for the session). `--port 0` asks the OS for a free
port; the actual port is printed in the URLs.

### CLI reference

```
quickshare [DIR] [--bind ADDR] [--port N] [--user USER] [--password PASS] [--public]
           [--idle-timeout SEC] [--max-upload-mb N] [--help] [--version]
```

| Option | Default | Meaning |
| --- | --- | --- |
| `DIR` | `.` (current directory) | Directory to share (resolved; must exist). |
| `--bind ADDR` | Tailscale IPv4, else `127.0.0.1` | Listen address. The default is the first line of `tailscale ip -4` when that command succeeds, otherwise loopback. Use `0.0.0.0` to listen on all interfaces (e.g. both LAN and tailnet). |
| `--port N` | `8080` | TCP port; `0` = ephemeral port (actual port is printed). |
| `--user USER` | `share` (random password) | HTTP Basic auth username. |
| `--password PASS` | random `secrets.token_urlsafe(12)` | HTTP Basic auth password. |
| `--public` | off | Disable authentication entirely. Anyone who can reach the port can read, write and delete files. `--user`/`--password` are ignored. |
| `--idle-timeout SEC` | `900` | Shut down cleanly after `SEC` seconds without any request. `0` disables the idle timeout. Accepts decimals (e.g. `0.5`). |
| `--max-upload-mb N` | `512` | Maximum size of a `PUT` body in MB; larger uploads get `413`. `0` = unlimited. |
| `--help`, `--version` | | Usage text / version (`quickshare 1.0.0`). |

If only one of `--user`/`--password` is given, the other is defaulted/generated. Every request
counts as activity for the idle timer (including uploads while their body is being received). On
Ctrl+C, `SIGTERM`, or idle timeout the listening socket is closed and the port is released.

## Sharing over Tailscale

`quickshare` uses Tailscale only to find and bind a private address; traffic stays inside your
tailnet (WireGuard-encrypted by Tailscale).

```bash
# Check that this machine and your phone/laptop are logged in to the same tailnet.
tailscale status

# Find this machine's tailnet IPv4 address (what quickshare binds by default).
tailscale ip -4
# e.g. 100.84.12.34

# Share a folder; it binds to that address automatically.
./quickshare ~/Downloads
```

1. On your phone (Tailscale app installed and connected with the same account), open
   `http://100.84.12.34:8080/` in the browser.
2. Enter the printed username/password. Tap files to download; use **Choose files** or drag files
   onto the drop zone to upload them into the current folder (existing names are overwritten).
3. Navigate into subfolders to upload there. The upload UI only creates files inside existing
   folders; to create a folder from a WebDAV client use `MKCOL`, or create it on the host.

### WebDAV clients

Use the URL `http://100.84.12.34:8080/` (no credentials in the URL) and the printed Basic-auth
username/password.

- **Android – Documents (Files) app**: add a storage/WebDAV connection with URL
  `http://100.84.12.34:8080/`, Basic auth, printed user/password.
- **iOS – Files app / third-party WebDAV clients**: "Connect to Server" with
  `http://100.84.12.34:8080/` and the Basic credentials.
- **Desktop**: mount with a WebDAV client (e.g. GNOME Files "Connect to Server", Dolphin, Cyberduck,
  rclone) using the same URL.

Implemented methods and behaviour:

| Method | Behaviour |
| --- | --- |
| `OPTIONS` | `200`, `DAV: 1, 2`, `Allow: OPTIONS, GET, HEAD, PUT, DELETE, MKCOL, PROPFIND, LOCK, UNLOCK`. |
| `GET` / `HEAD` | Directory → HTML listing; file → bytes with `Content-Length`, `Last-Modified`, guessed `Content-Type`, `Accept-Ranges: bytes`. Single `Range: bytes=...` requests return `206` with `Content-Range` (unsatisfiable → `416`; malformed or multi-range → full `200`). |
| `PUT` | Create (`201`) or overwrite (`204`) a file. Parent directory must already exist (`409` otherwise); `PUT` to a directory → `405`. Body is streamed to a temp file in the target folder and atomically moved into place with `os.replace`. Missing `Content-Length`/chunked framing → `411`; chunked bodies are supported; too large → `413`. |
| `DELETE` | Files and empty directories → `204`; non-empty directory → `409`; root → `403`; missing → `404`. |
| `MKCOL` | Create directory → `201`; already exists → `405`; missing parent → `409`; request body → `415`. |
| `PROPFIND` | `Depth: 0` or `1` (default `1`; `infinity` treated as `1`) → `207 Multi-Status` XML with `href` (correctly percent-encoded), `displayname`, `getcontentlength`, `getlastmodified`, `resourcetype` (`<D:collection/>` for directories) and `getcontenttype`. |
| `LOCK` / `UNLOCK` | `LOCK` returns a minimal `200` lock response (XML `lockdiscovery` + `Lock-Token: <opaquelocktoken:UUID>`); `UNLOCK` returns `204`. Tokens are in-memory and **not enforced** — they exist only to satisfy clients that expect lock support. |

## Security notes

- **HTTP, not HTTPS.** Credentials (Basic auth) and file contents are sent in cleartext on the
  wire. That is only acceptable because the default bind address is your Tailscale IP: Tailscale's
  WireGuard tunnel encrypts and authenticates traffic between tailnet devices, and the port is not
  reachable from the public internet. Do **not** use `--bind 0.0.0.0` on untrusted networks without
  a TLS-terminating reverse proxy, and remember `0.0.0.0` exposes the server to your LAN too.
- `--public` turns off authentication completely. Anyone (or any device) that can reach the port
  can read, upload, overwrite and delete files. Use it only briefly on a trusted tailnet or loopback.
- Prefer a long, unique password; the generated password has ~72 bits of entropy. Basic auth is
  verified with constant-time comparisons (`hmac.compare_digest`). There is no query-string/token
  auth and no login cookie; browsers show their native Basic-auth prompt.
- **Path confinement.** Request paths are percent-decoded, NUL bytes are rejected (`400`), any `..`
  segment is rejected (`403`), and the final path is fully resolved (symlinks followed) and must
  remain inside the shared root (`403` otherwise). This also blocks escaping through symlinked
  files/directories; symlinks pointing outside the root are hidden from listings and `PROPFIND`.
  The shared root itself can never be deleted or replaced.
- **Atomic uploads.** `PUT` writes to a hidden `.quickshare-*.part` temp file in the destination
  directory and renames it into place only after the complete body has been received and fsynced.
  Failed, oversized, or aborted uploads leave the previous file untouched and remove the temp file.
- Overwrites are allowed by design. `GET` never renders file contents as HTML (only directory
  listings are HTML, and file names there are HTML-escaped).
- Defaults: maximum upload 512 MB, idle shutdown after 900 s. Both are adjustable.

## Alternative: SFTP (not available on this machine)

If you only need file transfer (no browser UI), SFTP/SSH is a common alternative with stronger
transport security (encrypted and authenticated by SSH keys/passwords). It requires an SSH server
(`openssh-server`, which provides `sshd` and `sftp-server`). **`sshd` is not installed on this
machine**, so SFTP is not an option here without installing and configuring OpenSSH (not done by
this project). `quickshare` needs no system services or root access.

## Running tests

```bash
cd /home/sarath/projects/quickshare
python3 -m unittest discover -s tests -v
```

The suite (49 tests, ~3 s) uses only `unittest` and starts real servers on `127.0.0.1` with
ephemeral ports, plus CLI subprocesses that are terminated cleanly:

- `tests/test_quickshare.py`
  - directory listing HTML, HEAD, filename escaping, downloads, headers and Range requests;
  - path traversal (`..` raw/encoded), NUL bytes, invalid UTF-8 and symlink-escape blocking;
  - `PUT` create/overwrite/atomicity, directory rejection, missing parent, size limit (`413`,
    including chunked), `411`/`400` framing errors;
  - `MKCOL`, `DELETE` (file, empty dir, non-empty dir, root);
  - `OPTIONS`, `PROPFIND` Depth 0/1 XML structure and href quoting, `LOCK`/`UNLOCK`;
  - Basic auth: `401` + `WWW-Authenticate`, wrong/malformed credentials, valid credentials for all
    methods, Unicode credentials;
  - credentials/Tailscale helper functions and idle-timeout shutdown;
  - CLI `--help`, `--version`, invalid arguments, printed credentials, real HTTP requests against
    a CLI-spawned server, `SIGTERM` clean exit + port release, idle-timeout self-exit, upload limit.
  - The idle-timeout tests use short timeouts (0.25–0.4 s) to keep the suite fast.

## Project layout

```text
quickshare/
├── quickshare              # executable Python 3 script (stdlib only)
├── README.md
└── tests/
    └── test_quickshare.py  # unittest suite
```

## Caveats / limitations

- HTTP only; no TLS. Rely on Tailscale (or a TLS reverse proxy) for confidentiality.
- Basic auth over plain HTTP is only as private as the network path (fine inside a tailnet).
- One request per connection (`Connection: close`); fine for a quick share, not tuned for high
  throughput or many parallel clients.
- `LOCK` tokens are issued for client compatibility but never enforced; concurrent writers can
  overwrite each other (last write wins). No conflict detection via `If-Match`/ETags.
- `MKCOL`/`PUT` do not create missing parent directories implicitly; create them first.
- Single range only; multi-range `Range` requests are answered with the full `200` response.
- Symlinks are resolved before checks: a symlink inside the root pointing to another location
  inside the root works like the target (deleting it removes the target), and anything resolving
  outside the root is refused.
- No directory listing sort options, search, rename/move (`MOVE`/`COPY` → `501`), or upload
  progress bar beyond a status line.
- No user database, rate limiting, or brute-force protection; use a strong password and a short
  `--idle-timeout` when sharing with people you don't fully trust.
- The default bind requires `tailscale` to be on `PATH` and logged in; otherwise it falls back to
  `127.0.0.1` (startup output shows which address was chosen).
