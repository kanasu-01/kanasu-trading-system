# Milestones Status

*Implemented* means the agreed scope was completed; a design-only milestone does not imply that it produced code.

| Sl. No. | Milestone | Description | Status |
|---:|---|---|---|
| 1 | M0 | Set up the project foundation | Implemented |
| 2 | M1 | Reliable simulated portfolio accounting | Implemented |
| 3 | M2 | Correct trading execution and accounting | Implemented |
| 4 | M2.1 | Consistent execution prices and stop timing | Implemented |
| 5 | M2.2 | Brokerage cost accounting | Implemented |
| 6 | M2.3 | Account profit and loss in drawdown checks | Implemented |
| 7 | M2.4 | Consistent buy execution prices | Implemented |
| 8 | M3 | Historical market data foundation | Implemented |
| 9 | M3.1 | Validate historical price data values | Implemented |
| 10 | M3.2 | Load historical candle data from CSV files | Implemented |
| 11 | M3.3a | Track dataset symbol and timeframe | Implemented |
| 12 | M3.3b | Record dataset timezone | Implemented |
| 13 | M3.4 | Validate the order of market-data candles | Implemented |
| 14 | M3.5 | Safely combine historical data batches | Implemented |
| 15 | M3.6 | Store and retrieve historical data locally | Implemented |
| 16 | M3.7 | Connect and select historical data sources | Implemented |
| 17 | M3.8 | Verify repeatable historical research results | Implemented |
| 18 | M4 | Validate backtesting | Implemented |
| 19 | M4.1 | Define the backtest trading-cost rules | Implemented |
| 20 | M4.2 | Match strategy signals with trade execution | Implemented |
| 21 | M4.3 | Validate trade timing, stops and fills | Implemented |
| 22 | M4.4 | Calculate account returns and performance | Implemented |
| 23 | M4.5 | Validate position sizing and loss limits | Implemented |
| 24 | M4.6 | Record research inputs and result identities | Implemented |
| 25 | M4.7 | Complete integrated backtest validation | Implemented |
| 26 | M5 | Validate walk-forward analysis | Implemented |
| 27 | M6 | Build live market-data support | Implemented |
| 28 | M7 | Run simulated paper-trading sessions | Implemented |
| 29 | M8 | Build the research and paper-trading application | Implemented |
| 30 | M8.1 | Define application and API contracts | Implemented |
| 31 | M8.2 | Run backtests through the application | Implemented |
| 32 | M8.3 | Control paper-trading sessions in the application | Implemented |
| 33 | M8.4 | Provide backtest and paper-trading screens | Implemented |
| 34 | M8.5 | Test and complete application integration | Implemented |
| 35 | M9.1 | Define the research platform design | Implemented |
| 36 | M9.2 | Store research studies and reproducible evidence | Implemented |
| 37 | M9.3 | Verify instruments, universes and datasets | Implemented |
| 38 | M9.4 | Manage registered studies and trial execution | Implemented |
| 39 | M9.5 | Qualify strategies using historical results | Implemented |
| 40 | M9.6 | Confirm candidates using walk-forward analysis | Implemented |
| 41 | M9.7 | Persist qualified paper-trading campaigns | Implemented |
| 42 | M9.8 | Integrate the complete research workspace | Being implemented |
| 43 | M9.8.1 | Financial accounting and replay reconciliation | Implemented |
| 44 | M9.8.1A | Reconcile a single historical long-cash run across execution, accounting, saved records and replay on isolated fixtures | Implemented |
| 45 | M9.8.1B | Extend common financial records to account, evaluation, owner, revision, ordered changes, linked reversals and recoverable balances | Implemented |
| 46 | M9.8.2 | Authentication and application security | Being implemented |
| 47 | M9.8.3 | Error handling, logging, diagnostics and service status | Implemented |
| 48 | M9.8.4 | Reliable background activities, recovery and duplicate prevention | Implemented |
| 49 | M9.8.5 | Common application interface and navigation | Implemented |
| 50 | M9.8.6 | Instruments, market identities and trading sessions | Implemented |
| 51 | M9.8.7 | Historical market data acquisition and storage, including SQLite versus Parquet evaluation under design 6.6 | Being implemented |
| 52 | M9.8.8 | Live market data and automatic historical data collection | Implemented |
| 52a | M9.8.8A | Angel One instrument master and automatic incremental updates for current NSE equities | Being implemented |
| 53 | M9.8.9 | Common indicators, charts and analytics | Implemented |
| 54 | M9.8.10 | Strategy creation and management | Implemented |
| 55 | M9.8.11 | Common trading execution and order management | Implemented |
| 56 | M9.8.12 | Capital, margin, risk, transaction charges and settlement | Implemented |
| 57 | M9.8.13 | Complete historical Backtesting workflow | Being implemented |
| 58 | M9.8.14 | Historical results, reporting and replay | Not implemented |
| 59 | M9.8.15 | Strategy comparison, refinement and optimization | Not implemented |
| 60 | M10 | Walk-Forward Analysis | Being implemented |
| 61 | M11 | Continuous shared-account Paper Trading | Being implemented |
| 62 | M9.8.18 | Portfolio, performance reports and trade history | Not implemented |
| 63 | M9.8.19 | Notifications and alerts | Not implemented |
| 64 | M9.8.20 | Settings, backup, restoration and draft management | Being implemented |
| 65 | M9.8.20A | Independent backup and verified restoration | Being implemented |
| 65a | M9.8.20B | Versioned non-secret drafts and common settings controls | Being implemented |
| 66 | M9.8.21 | Unified Dashboard and complete MVP v1 verification | Not implemented |

M10 takes the place of M9.8.16. Its specification is [user_spec/M10.md](user_spec/M10.md). M11 takes the place of M9.8.17. Its specification is [user_spec/M11.md](user_spec/M11.md). The owner will decide the later milestones.

## M9.8 implementation roadmap

Approved planning baseline: 13 December 2026. The roadmap continues M9.8 against the 21 portions and 241 decisions in [KANASU_PRODUCT_DESIGN.md](user_spec/KANASU_PRODUCT_DESIGN.md), preserving compatible [M9.8 requirements](user_spec/M9.8.md). Earlier milestone completion records remain historical; they do not certify compliance with the expanded product design. The roadmap is not a substitute for the approved human-language specification of each implementation step.

### Dependency-based execution order

- M9.8.1A was completed using isolated development fixtures. M9.8.3 is implemented. The ten M9.8.2 operational verifications remain deferred as recorded below.
- Establish independent consistent backup and verified restoration (M9.8.20A) before migrating existing records; then complete M9.8.1B and M9.8.4–5.
- Introduce versioned non-secret drafts and common settings controls (M9.8.20B) before the Strategy Builder and dependent workspaces. Continue M9.8.6–12 in dependency order.
- Establish the notification inbox and delivery mechanisms (M9.8.19) after M9.8.5; connect each event producer as it becomes available.
- Connect M9.8.13–15 and M10, then M9.8.17–18. Complete remaining shared settings, service controls and restoration (M9.8.20C), and finish integrated Dashboard and MVP verification (M9.8.21).
- Numbers identify milestones, not a rigid execution order. Define smaller delivery steps as needed under the active Global SOP; maintain their statuses here. Complete parent milestones only after their entire approved scope is complete.

### Safeguards and pending decisions

- Reuse existing common strategy, execution, risk, accounting, market-data and research-evidence infrastructure. Preserve immutable historical evidence and independent historical evaluation balances; Paper Trading uses one continuous shared simulated account.
- Do not expose new private functionality for operational use before authentication and authorization. Apply appropriate security, error handling, structured logging, safe retry, recovery and functional, integration and regression testing throughout, including applicable CI and browser checks. No real orders or production deployment are authorized by this roadmap.
- Evaluate representative SQLite versus Parquet storage, retrieval, aggregation, Backtesting performance and migration integrity under decision 6.6. Parquet is preferred subject to successful evaluation; retain SQLite for operational records and preserve existing data until any transition is validated.
- Before implementing mixed Paper Trading batch admission in M9.8.17, resolve the conflict between product design 15.14 and M9.8 sections 5.5, 5.15, 5.20 and 6.18. The proposed interpretation is independent admission for isolated failures, with explicit accepted and blocked selections, and whole-submission blocking for shared safety, ownership, duplicate identity or recovery failures. This interpretation remains pending human confirmation; it does not block M9.8.1A. WFA batch admission remains all-or-none.
- Future-only functionality remains excluded unless separately approved. Follow the current Global SOP for specifications, protected Git operations, verification and completion.

### M9.8.2 — Implementation and outstanding verification

The application implementation and automated functional, integration, regression and browser tests have been completed. Persistent security storage, database integrity, owner account preservation and security audit record preservation across application restarts have been verified.

The following environment-dependent verifications are deferred until an appropriate operational environment is available, as approved on 15 December 2026:

1. Suitability of the secured private deployment.
2. Authentication through the actual deployed application on supported mobile browsers.
3. Authenticated session persistence across physical device restarts.
4. Actual Angel One authentication using officially supported mechanisms.
5. Angel One reauthentication and restoration of authorized market data access.
6. Secure server-side storage of broker credentials.
7. Market-data-only provider permissions, wherever supported.
8. Protection of security storage and audit records against unauthorized operating-system access.
9. Protection of backups, application databases, configuration and administrative access.
10. Final verification of applicable operational deployment security requirements.

M9.8.2 shall remain **Being implemented** until all applicable outstanding requirements and mandatory verifications are completed and milestone completion is approved in accordance with the Global SOP.

The deferral does not remove or modify any approved security requirement and does not authorize operational deployment or actual trading.

### M9.8.3 — Completion

The owner approved completion of M9.8.3 after [the implementation](https://github.com/kanasu-01/kanasu-trading-system/commit/5fe5f09ff9e14d6a1cf30c6264d13b8615404ac9) was published and verified. [GitHub Actions run #276](https://github.com/kanasu-01/kanasu-trading-system/actions/runs/49452624348) passed.

### M9.8.13 — Completion

The owner approved completion of M9.8.13 on 27 December 2026, together with its change to M9.8.5 point 2.2. The implementation was published in commits [3b09ac1](https://github.com/kanasu-01/kanasu-trading-system/commit/3b09ac1), [35bac9f](https://github.com/kanasu-01/kanasu-trading-system/commit/35bac9f) and [a472afc](https://github.com/kanasu-01/kanasu-trading-system/commit/a472afc), and the acceptance checks in [f4442d2](https://github.com/kanasu-01/kanasu-trading-system/commit/f4442d2). [GitHub Actions run](https://github.com/kanasu-01/kanasu-trading-system/actions/runs/52137136920) passed. The browser journey in `tests/browser/owner.py` passed on the owner's PC at desktop and phone sizes; GitHub does not run it. Deferred improvements remain in [M9.8.13 section 8](user_spec/M9.8.13.md).

### M10 — Completion

The owner approved completion of M10 on 28 December 2026. The implementation was published in commit [9309377](https://github.com/kanasu-01/kanasu-trading-system/commit/9309377). [GitHub Actions run](https://github.com/kanasu-01/kanasu-trading-system/actions/runs/52275250258) passed. The owner checked it in the app on saved RELIANCE data. Phone-size, desktop, light, dark and keyboard checks ran on the owner’s PC with made-up prices. Deferred work remains in [M10 section 9](user_spec/M10.md).

### M9.8.20A — Outstanding operational verifications

The [backup and restoration implementation](https://github.com/kanasu-01/kanasu-trading-system/commit/a076986472e9a8459e8eeab6c26e576113b74be1) passed isolated development tests and [GitHub Actions run #279](https://github.com/kanasu-01/kanasu-trading-system/actions/runs/49510516918). Independent protection of operational records remains unverified.

1. **Independent storage.** Verify that the backup destination is physically independent of primary storage, has sufficient capacity and restricts access to authorized users.
2. **Encryption credentials.** Verify that authorized personnel can securely recover the encryption key even if primary storage is lost. Keep the key separate from the archive.
3. **Operational scheduling.** Verify daily operational backups, daily incremental historical backups after successful data collection and scheduled restoration checks (monthly by default).
4. **Operational data coverage.** Confirm that the backup covers the complete authorized dataset, preserves consistency across databases and dependent artifacts, and complies with applicable market-data usage rights.
5. **Isolated recovery.** Restore an independently stored recovery point in isolation. Verify database integrity, financial records, historical coverage, research dependencies and authentication safeguards. Confirm that invalidated sessions stay invalid, active records remain unchanged and trading stays inactive.
6. **Upgrade and migration readiness.** Before any separately authorized upgrade or migration affecting persistent records, verify an independent recovery point covering the records involved, as required by [M9.8.20A §§5.4 and 11.12](user_spec/M9.8.20A.md).
7. **Deployment environment.** Verify filesystem behavior, operating-system permissions and recovery safeguards on the intended host, including safe handling of interrupted restoration.

M9.8.20A and M9.8.20 remain **Being implemented**. This list does not authorize operational migration, replacement of active records, deployment or trading.
