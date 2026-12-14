# Kanasu owner administration

Use an independently authorized, interactive server console as the application service account. Use the same working directory, Python environment and configuration as the API. Disable terminal recording and shell debugging. Protect administrative login separately from the Kanasu password. There is no web registration, temporary password or web recovery route.

## Prepare private storage

- Set `KANASU_SECURITY_DIR` to a persistent, private directory outside any served tree. The default is `data/security` relative to the working directory. Use the same absolute directory across restarts, updates and CLI operations. On POSIX use an owner-only directory (0700), files (0600) and umask 077. On Windows restrict ACLs to the service identity and authorized administrators.
- Protect the whole directory, including SQLite side files. Keep private backups encrypted and access controlled. Never check this directory, application data, secrets or backups into Git. If an established account disappears, verify the configured volume and path before taking any action. Restoring an older database can restore old sessions and counters. Keep access closed during restoration, recover the password and check the audit trail before reopening.
- Passwords accept 15–1024 characters, including spaces. Choose a unique passphrase with a password manager. The offline screening uses zxcvbn’s common leaked-password dictionary and common variants. For broader coverage set `KANASU_BREACH_FILE` to a current trusted local, **digest-sorted** Pwned Passwords SHA-1 text file, one hexadecimal digest and count per line, separated by a colon. Verify the file’s integrity, ordering and update process. Missing configured files prevent password updates. This lookup format is independent of Argon2id storage. No password lookup goes over the network.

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

## Isolated development verification

Keep development and test configuration separate. Use disposable data directories and `HISTORICAL_SOURCE_POLICY=LOCAL_ONLY`. Run the API on loopback, for example with `python -m uvicorn api.main:app --host 127.0.0.1 --port 8100 --no-access-log --forwarded-allow-ips=127.0.0.1`. For Vite development, configure a trusted local certificate and private key outside the checkout using `KANASU_TLS_CERT` and `KANASU_TLS_KEY`, and match the API origin to the HTTPS Vite origin. The loopback proxy defaults to port 8100. Never expose the development server publicly.

Run `python -m pytest` at the repository root. In `frontend`, run `npm ci`, `npm test`, `npm run lint` and `npm run build`. For the browser suite install Python Playwright, Chromium and OpenSSL in an isolated test environment, then run `python -m tests.browser.owner` from the repository root. It uses a disposable loopback HTTPS service, a temporary self-signed certificate and fresh browser profiles. Test-only certificate handling provides no evidence of operational certificate trust.
