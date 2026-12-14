# Kanasu owner administration

Use an independently authorized, interactive server console as the application service account. Use the same working directory, Python environment and configuration as the API. Disable terminal recording and shell debugging. Protect administrative login separately from the Kanasu password. There is no web registration, temporary password or web recovery route.

## Prepare private storage

- Set `KANASU_SECURITY_DIR` to a persistent, private directory outside any served tree. The default is `data/security` relative to the working directory. Use the same absolute directory across restarts, updates and CLI operations. On POSIX use an owner-only directory (0700), files (0600) and umask 077. On Windows restrict ACLs to the service identity and authorized administrators.
- Protect the whole directory, including SQLite side files. Keep private backups encrypted and access controlled. Never check this directory, application data, secrets or backups into Git. If an established account disappears, verify the configured volume and path before taking any action. Restoring an older database can restore old sessions and counters. Keep access closed during restoration, recover the password and check the audit trail before reopening.
- Passwords accept 15–1024 characters, including spaces. Choose a unique passphrase with a password manager. The offline screening uses zxcvbn’s common leaked-password dictionary and common variants. For broader coverage set `KANASU_BREACH_FILE` to a current trusted local, **digest-sorted** Pwned Passwords SHA-1 text file, one hexadecimal digest and count per line, separated by a colon. Verify the file’s integrity, ordering and update process. Use a regular file with strictly increasing, unique 40-digit hexadecimal SHA-1 values and positive decimal counts. Use LF or CRLF with no padding, blank lines or headers. The service validates the file on startup and checks for revisions before password writes. Allow time for one full sequential scan per process and file revision. Publish verified replacements atomically. An invalid or missing configured file blocks account creation, password change and recovery. Existing logins continue. An unset variable uses only the bundled dictionary and pattern checks. This lookup format is independent of Argon2id storage. No password lookup goes over the network.

Only the authorized `create` command initializes a new database. Provision the owner before starting the API. Startup requires existing owner storage. A missing, invalid or unsafe volume must be investigated before retrying. Never run `create` to work around a missing volume. Check the mount identity, owner, access modes and backups. Stop the service before replacing the database and restart after validating the restored volume.

To check a configured corpus from the service environment before use, run

```sh
python -c 'from core.security.passwords import validate_corpus; result = validate_corpus(); print("Validated" if result else "No supplemental corpus configured"); raise SystemExit(result is None)'
```

Validation checks ordering and format. Verify provenance, completeness and the publisher's checksum independently. Protect the file against modification by the application and keep it outside served directories.

## Create the single owner

From the repository root with dependencies installed, run

```sh
python -m core.security.admin create
```

Enter the username, then enter and confirm the password at the hidden prompts. The command refuses an existing owner. Never pass passwords as arguments, put them in environment variables or pipe them through automation. Verify owner login through the private HTTPS application.

## Recover or revoke

Verify the administrator’s authority and the owner’s identity outside Kanasu. For a lost password, lockout after 20 failures or possible password compromise, run

```sh
python -m core.security.admin recover
```

Enter and confirm the replacement password. This replaces the hash, clears login restrictions and invalidates every session in one transaction. Verify the old sessions are rejected and a fresh login succeeds. Existing research, financial records and independently running activities are preserved.

To invalidate all owner sessions without changing the password or unlocking the account, run

```sh
python -m core.security.admin revoke
```

Inspect security events from the trusted console with

```sh
python -m core.security.admin audit
```

Rows show UTC time, event, owner reference when applicable, outcome, reason and count. Repeated denials in a minute are counted together. Default retention is 180 days. Set `KANASU_AUDIT_DAYS` only in line with deployment and legal obligations. Shortening it deletes older events on the next maintenance pass or transaction. Monitor critical storage errors, file integrity, available disk space and audit coverage. Investigate failures before restoring service.

## Deployment checks before operational use

1. Keep the deployment private. Password-only access requires a suitably secured environment. Reassess before any public exposure with sensitive broker credentials. An obscure URL or private source repository does not provide network isolation.
2. Set `KANASU_ORIGIN` to the exact browser HTTPS origin including any nonstandard port, without a trailing slash. The default is `https://localhost`. Serve the built frontend and the API from this one origin. Preserve Host and Origin, enforce HTTPS and HSTS, disable cross-origin credentials, block direct external backend access, and strip untrusted forwarding headers. Accept forwarding metadata only from the trusted TLS terminator. Use a single application worker for the existing process-local Paper runtime and provider connections.
3. Serve only the built index and generated assets. Route application paths to the index and `/api/` to FastAPI. Never serve the checkout, public Replay exports, logs, databases, environment files or artifact directories. Remove old exports from web mappings and invalidate stale caches without deleting historical evidence. Disable caching of HTML and API responses, including errors, at every proxy. Use a same-origin Content Security Policy with framing disabled, no-referrer and nosniff. Disable body, URL query, header and cookie logging, third-party tracing of form data, and debug exception pages.
4. Protect provider secrets in server-side configuration. Angel One uses `ANGELONE_API_KEY`, `ANGELONE_CLIENT_ID`, `ANGELONE_CLIENT_PIN` and `ANGELONE_TOTP_SECRET`. Use market-data-only permissions wherever available. Verify supported authentication, permission scope, expiry and reconnect with authorized non-production credentials before use. Provider configuration changes are recorded when the server observes them. Use Account to authenticate or disconnect independently. A deliberate disconnect can interrupt provider-dependent activities. Owner logout never disconnects it. Real orders are prohibited.
5. Check trusted certificates, firewall exposure, storage permissions and backup access, clock synchronization, proxy handling, browser cookie flags, cross-site rejection and redaction on the actual host. Confirm the same owner and restrictions survive a restart before operational use.

## Private staging verification

Use an isolated deployment with generated credentials, a separate persistent security volume, disposable research paths and local historical fixtures. Keep the same HTTPS origin across restarts. Block all public access. Use a single application worker with either direct TLS and `--no-proxy-headers` or a private TLS proxy that replaces forwarded headers. For a proxy, restrict network access to the backend to that proxy alone and set `--forwarded-allow-ips` to its exact source address. Do not trust all sources. Sharing a trusted loopback address with other users or services also lets them assert the scheme.

1. Check the mounted volume and its access controls before provisioning. For an existing staging owner run `python -m core.security.admin audit` from the private console. On Linux inspect the database and any live journal, WAL and shared-memory files with `find "$KANASU_SECURITY_DIR" -maxdepth 1 -printf '%m %u %f\n'`. Verify an unrelated OS identity cannot read or modify them. Verify backup controls, audit retention obligations, critical alert delivery and clock synchronization.
2. With the staging CA trusted, run `curl -sS -D - -o /dev/null "$KANASU_ORIGIN/api/backtest/config"`. Expect 401, private no-store caching and HSTS. Repeat with `-H 'Origin: https://other.invalid'` and expect 403. Check HTTPS for the index, static asset allowlist, framing controls, browser history after logout, edge cache rules and absence of credential logging. Never put a password or session cookie on a command line.
3. Sign in with a disposable owner. Restart the browser and reboot a physical device with normal persistent cookies enabled. Verify access on reopening, then revoke from the trusted console and verify denial. Repeat across a service restart and staging release replacement with the original volume mounted. Verify the account, security history and active login restrictions survive. Confirm missing storage prevents startup in a separate disposable instance.
4. Only with separate authorization and non-production provider access, verify the provider's actual data-only grant where supported. Use Account to authenticate, check connectivity and a fresh data read, let provider access expire, then reconnect and confirm another data read. Verify owner access continues, manual disconnect stops provider data and local research remains available. Never use a real order as a test.

## Isolated development verification

Keep development and test configuration separate. Use disposable data directories and `HISTORICAL_SOURCE_POLICY=LOCAL_ONLY`. Run the API on loopback, for example with `python -m uvicorn api.main:app --host 127.0.0.1 --port 8100 --no-access-log --forwarded-allow-ips=127.0.0.1`. For Vite development, configure a trusted local certificate and private key outside the checkout using `KANASU_TLS_CERT` and `KANASU_TLS_KEY`, and match the API origin to the HTTPS Vite origin. The loopback proxy defaults to port 8100. Never expose the development server publicly.

Run `python -m pytest` at the repository root. In `frontend`, run `npm ci`, `npm test`, `npm run lint` and `npm run build`. For the browser suite install Python Playwright, Chromium and OpenSSL in an isolated test environment, then run `python -m tests.browser.owner` from the repository root. It uses a disposable loopback HTTPS service, a temporary self-signed certificate and fresh browser profiles. Test-only certificate handling provides no evidence of operational certificate trust.
