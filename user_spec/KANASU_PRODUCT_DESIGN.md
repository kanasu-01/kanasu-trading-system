# Kanasu Product Design

## Purpose and governing design approach

Kanasu MVP v1 is a browser-based, single-user trading research and simulation application focused on historical backtesting, forward testing and paper trading. The first working version shall contain only the functionality essential to these activities, including minimum security, correctness, data integrity and safe execution. Existing functionality shall be reused wherever appropriate. Live trading is outside MVP v1.

This is the single product design document for approved product-design decisions, including future functionality. Each decision has a stable identifier and a scope classification:

- **MVP v1:** Complete approved feature is included in the first version.
- **MVP v1 Partial:** Only the explicitly stated MVP v1 requirements are included; the remaining requirements are retained for future development.
- **Future:** The feature is deferred; any baseline behaviour stated for MVP v1 does not require implementation of the deferred feature.

Future features shall not be assigned to particular versions until the user decides to implement them. Approved scope shall not be silently changed. Design shall proceed through the application journey, studying relevant products and standards, obtaining approval, and comparing against existing implementation. Complete the minimum MVP v1 building plan before resuming coding under this redesign. Implement and stabilize the initial version, then add individual features or small dependent groups, with applicable functional, integration and regression testing. Codex is the primary development agent; regular ChatGPT continues when required, under the governing SOP. GitHub is the authoritative record after publication. Earlier milestone specifications and accepted semantics remain in force unless explicitly changed by the user.

## Provisional application journey

1. Opening the Kanasu application — approved design and scope.
2. Common application interface and navigation.
3. Login, authentication and account management.
4. Unified Dashboard.
5. Market and instrument selection.
6. Market data acquisition and management.
7. Charts, indicators and analytical tools.
8. Strategy creation.
9. Strategy management.
10. Historical backtest configuration.
11. Historical backtest execution.
12. Historical backtest results and analysis.
13. Strategy refinement and comparison.
14. Forward testing.
15. Paper trading.
16. Portfolio, orders and positions.
17. Performance reports and trade history.
18. Notifications and alerts.
19. Application settings and service management.
20. Saving progress, logout and reopening.

The sequence is a provisional planning aid, not approval of any feature beyond the recorded decisions. The exact semantics of forward testing and its relationship to the existing walk-forward analysis (WFA) workflow shall be addressed in the relevant portion; this document does not change the existing approved M9.8 workflow.

# Portion 1 — Opening the Kanasu Application

Design and scope approved in conversation on 11–12 December 2026. Decision 1.15 includes the subsequently approved conflict-handling refinement. No implementation is authorized by this planning record alone.

## 1.1 — Application Platform

**Scope: MVP v1**

**Approved design and MVP v1 requirements:** Kanasu shall be a web application accessible through a web browser. Users shall not be required to download or install an application.

**Future:** Native applications are outside MVP v1.

## 1.2 — Device Compatibility

**Scope: MVP v1**

**Approved design and MVP v1 requirements:** Kanasu shall support desktops, laptops, tablets and smartphones through a responsive web interface. Layout, navigation and controls shall adapt to the available screen size. All core MVP v1 functionalities shall be accessible across these devices from the beginning.

**Future:** Advanced device-specific customizations may be considered separately.

## 1.3 — Application Access

**Scope: MVP v1 Partial**

**Approved design:** Direct application access in MVP v1 without mandatory registration or login. A dedicated public landing page introducing Kanasu, its features and capabilities in later versions. Authentication is required for protected functionalities and personal data; the exact protected activities are to be specified separately.

**MVP v1:** Direct application access; authentication for protected functionalities.

**Future:** Public marketing landing page, public product introduction and promotional content.

## 1.4 — Integrated Workspace with Configurable Startup Preferences

**Scope: MVP v1 Partial**

**Approved design:** Kanasu shall provide an integrated workspace and a default home page without imposing a fixed startup experience on every user. Settings shall provide System Default, Restore Last Session (last-used page, workspace layout and applicable settings), and Custom Startup Page (any supported page or workspace). Where supported, the preferred layout, chart configuration, selected instruments and display panels may be restored. Browser-local preferences are supported for unauthenticated users; account synchronization is addressed in 1.6. Restoration shall not unintentionally restart a completed test, submit an order or activate a strategy. Future pages can be accommodated, including live trading only when introduced.

**MVP v1:** Common application interface with navigation between workspaces; open the system default page at startup; provide a consistent navigation structure accommodating future functionalities.

**Future:** Configurable startup preferences; restoration of last-used page, layout and settings; user-defined startup page and workspace configurations, including applicable display preferences.

## 1.5 — System Default Startup Page

**Scope: MVP v1 Partial**

**Approved design:** The Unified Dashboard shall be the default startup page for new users and for users selecting System Default. It combines market information, primary activities, recent activities and quick-access shortcuts. Detailed dashboard contents and layout will be designed separately.

**MVP v1:** Basic Unified Dashboard as default; quick access to Historical Backtesting, Forward Testing and Paper Trading; simple responsive layout; essential activity status.

**Future:** Comprehensive market overview, recent activity summaries, customizable dashboard widgets, advanced performance summaries and visualizations.

## 1.6 — Startup Preferences Across Devices

**Scope: Future**

**Approved design:** Users shall be able to choose between common startup preferences across devices and device-specific preferences. Users without an account shall have preferences remembered locally in their browser. Cross-device synchronization requires an account.

**MVP v1 baseline:** All devices open the default Unified Dashboard. No configurable startup preferences.

**Future:** Common and device-specific startup preferences, cross-device synchronization and browser-local startup preference storage for unauthenticated users.

## 1.7 — Startup Page Fallback

**Scope: Future**

**Approved design:** If the preferred startup page is unavailable, Kanasu shall automatically open the Unified Dashboard and display a brief notification explaining the reason. The original startup preference shall remain unchanged. The user can continue without interruption, and subsequent startups shall use the preferred page when accessible again.

**MVP v1 baseline:** Open the default Unified Dashboard; basic error handling for unavailable pages.

**Future:** Detect unavailable preferred startup pages, fall back with notification, preserve original preferences and restore the preferred page when accessible again.

## 1.8 — Application Loading Behaviour

**Scope: MVP v1 Partial**

**Approved design:** Display the application interface as quickly as possible and progressively load required components and data without unnecessarily restricting interaction. Load only required components, indicate loading within sections, permit navigation without waiting for unrelated data, isolate individual loading failures and distinguish loading, unavailable and outdated data.

**MVP v1:** Display the common interface without waiting for all market data; load only the data required for the selected page; basic loading indicators; allow navigation during loading wherever possible; clearly distinguish loading, unavailable and outdated market data; prevent individual data-loading failures from blocking the entire application.

**Future:** Advanced loading optimization, background preloading of frequently used components, advanced animations and placeholders, intelligent caching and performance optimization, advanced performance monitoring and component-level recovery.

## 1.9 — Internet Connection and Service Availability

**Scope: MVP v1 Partial**

**Approved design:** Keep already-loaded pages accessible wherever possible during interruptions. Clearly indicate connected, disconnected or reconnecting conditions. Show the last updated time of previously received market data and never represent outdated data as live. Disable actions requiring unavailable services; preserve unsaved inputs wherever possible; reconnect automatically without requiring a reload. Distinguish internet connectivity, Kanasu server availability and market data connectivity. Prevent duplicate test executions and order submissions during reconnection. Comprehensive offline mode is outside MVP v1.

**MVP v1:** Basic connection and service error messages; keep already-loaded pages accessible wherever possible; identify outdated data and last updated time; disable actions requiring unavailable services; prevent duplicate test executions and order submissions; allow manual retry or reconnection, with basic automatic reconnection where supported.

**Future:** Comprehensive connectivity monitoring, advanced offline functionality, intelligent automatic reconnection and recovery, automatic restoration of interrupted workspace activities, advanced preservation and restoration of unsaved inputs, and advanced reconnection management for individual services.

## 1.10 — Application Updates

**Scope: MVP v1 Partial**

**Approved design:** Apply updates silently wherever possible without requiring user approval. Do not unnecessarily interrupt running activities, erase saved configurations or discard unsaved user inputs. Handle unavoidable reloads safely. A comprehensive user-facing update management system is unnecessary for the sole-user first version.

**MVP v1:** Standard web deployment and updates; load the latest application version when the browser is refreshed or reopened; preserve saved data and configurations; perform disruptive updates when no critical activities are running.

**Future:** Advanced silent update mechanisms, automatic application updates without browser refresh, intelligent protection and restoration of unsaved workspace inputs, and updates without interruption of ongoing backtests, forward tests or paper trading.

## 1.11 — First-Time User Guidance

**Scope: Future**

**Approved design:** Direct application access without introductory tours, tutorials or onboarding guidance in MVP v1. These may be introduced in later versions.

**MVP v1 baseline:** Direct access without introductory guidance; no additional development required.

**Future:** Optional interactive tour, first-time onboarding, tutorials, contextual guidance and help documentation for new users.

## 1.12 — Authentication and User Accounts

**Scope: MVP v1 Partial**

**Approved design:** Single secured user account without public registration or multiple-user management in MVP v1. Users can open the application without logging in. Authentication is required for protected functionality and personal data.

**MVP v1:** Single secured user account; basic login and logout; secure password and session management; authentication for protected pages, data and operations; protection of broker credentials and API configurations.

**Future:** Multiple-user account management, public registration, self-service password recovery, advanced account management settings and advanced authentication options.

## 1.13 — Login Session and Remembering the User

**Scope: MVP v1**

**Approved design and MVP v1 requirements:** Automatically maintain the authenticated session across application and browser restarts until explicit logout or invalidation/expiry for security reasons. Closing the browser shall not automatically log out the user. Reopening restores a valid authenticated session. Each device or browser maintains its own session. Manual logout is available. Expired or invalid sessions require reauthentication. Credentials and session information shall be securely managed; sensitive operations and credentials remain protected.

**Future:** Advanced session management such as viewing and remotely terminating sessions on other devices may be considered separately.

## 1.14 — Startup Behaviour When Authentication Is Required

**Scope: MVP v1 Partial**

**Approved design:** When the preferred startup page requires authentication, open the Unified Dashboard, display a login prompt and automatically open the originally requested page after successful authentication. Dismissing the prompt allows continued access to unprotected functionality; the startup preference remains unchanged. Authentication shall not automatically initiate trades, execute strategies or start backtests. The same behaviour applies to protected pages during normal use.

**MVP v1:** Open default Unified Dashboard; prompt for login when accessing protected pages or functionality; automatically open the requested page after successful login; allow continued unprotected access if the prompt is dismissed. Authentication shall not automatically initiate trades, execute strategies or start backtests.

**Future:** Authentication-aware configurable startup pages, automatic redirection to preferred startup page after login, integration with last-session restoration and advanced workspace restoration after authentication.

## 1.15 — Opening Multiple Browser Tabs and Windows

**Scope: MVP v1 Partial**

**Approved design:** Allow multiple tabs and windows with independent workspace layouts and synchronized shared data and activity status. Each may display a different workspace. Saved strategies, results, orders and positions remain consistent. Running activities continue independently of the active tab; closing a tab does not terminate activities. Multiple tabs shall not duplicate strategies, executions or orders. Logout invalidates authenticated access across tabs sharing the same browser session.

**Approved refinement:** Changes to shared saved configurations shall be reflected across tabs and devices. Unsaved modifications shall not be silently overwritten. Conflicts shall be detected and communicated. The user shall be able to retain modifications, load the latest saved version or save modifications as a separate copy. Editing a saved strategy shall not automatically modify an already-running strategy instance.

**MVP v1:** Allow different pages in multiple browser tabs and windows; maintain consistent saved data through the server; prevent duplicate test executions and order submissions; prevent silent overwriting of conflicting saved modifications; closing a tab shall not terminate server-side activities; logout invalidates authenticated access across tabs sharing the same browser session.

**Future:** Real-time shared-data synchronization across tabs and devices, automatic synchronization of workspace changes, advanced conflict resolution interface and options to compare, merge or save conflicting modifications as separate copies, advanced multi-window and multi-monitor workspace management, advanced cross-device session management.

The approved prohibition on automatically modifying an already-running strategy remains part of the complete design; its implementation details shall be addressed in the strategy and execution portions. No later scope decision authorizes unsafe changes to a running strategy.

## 1.16 — Background Activities When the Application Is Closed

**Scope: MVP v1**

**Approved design and MVP v1 requirements:** All ongoing testing, paper trading and configured market data collection activities shall continue on the server independently of browser closure, logout or device shutdown. Historical backtests continue until completion; forward tests continue according to configured strategy and schedule; paper trading continues automated strategies, simulated order processing and position monitoring; market data collection continues according to configured requirements. Reopening Kanasu allows the user to view current activity status and results. The user shall have explicit stop controls. Essential activity records, results, orders, positions and activity history shall be preserved. Server/service interruptions are addressed separately in 1.17.

**Future:** Sophisticated background management interfaces are not required in MVP v1. Live trading, when introduced, may operate according to configured trading rules and safety controls.

## 1.17 — Recovery After Server Restart or Failure

**Scope: MVP v1 Partial**

**Approved design:** Intelligent recovery according to activity type, automatic wherever safe, with manual intervention only when safe automatic recovery is impossible. Historical backtests resume from saved checkpoints where supported or restart safely. Forward tests resume and identify missed market data or signals. Paper trading restores orders, positions and strategy state before safely resuming. Data collection resumes and recovers missing historical data where available. Future live trading reconciles broker records and positions before resumption under appropriate controls. Preserve interruption and recovery records. No duplicate trades or orders, fabricated trades or prices, or silent loss of saved data.

**MVP v1:** Preserve saved strategies, configurations, results, orders and positions; detect interrupted activities on restart; permit manual restart of interrupted historical backtests; permit safe manual resumption of forward testing and paper trading after restoring recorded state; identify gaps in data collection; prevent duplicate orders, trades and test executions; maintain basic failure and interruption records.

**Mandatory MVP v1 safeguards:** No fabricated trades or execution prices; no silent loss of saved data; no resumption of trading activity when previous execution state is uncertain; no presentation of incomplete test results as completed results.

**Future:** Advanced automatic recovery, automatic continuation where safe, checkpoint resumption of backtests, intelligent automatic strategy resumption, automatic recovery of missing market data, advanced recovery management and diagnostics, detailed recovery reports and notifications.

## 1.18 — Application and Service Status

**Scope: MVP v1 Partial**

**Approved design:** Continuously visible compact service status indicator with access to a detailed service status page showing individual service conditions. Detailed diagnostics and recovery controls are designed separately.

**MVP v1:** Basic application server connectivity indicator; market data connection status and last updated time; current status of historical backtesting, forward testing and paper trading; clear error and failure messages; basic recording of errors and interruptions; accurate status indicators based on actual service conditions. Actual placement and appearance will be finalized in the common-interface portion.

**Future:** Comprehensive service status dashboard, detailed monitoring of individual backend services, service performance monitoring, advanced diagnostics and service logs interface, historical service availability reports, automated service recovery controls and alerts.

## Portion 1 — Scope and implementation comparison

4 MVP v1, 11 MVP v1 Partial, 3 Future. All 18 decisions are design-approved. Implementation is not certified by this approval.

Repository inspection baseline: `kanasu-01/kanasu-trading-system`, branch `m9-v1-research-platform`, commit `5ccf91a5cde7f29c8182ea80930e28ad335c4eb3`. Preliminary static inspection only; no runtime or regression tests were executed. `main` was inspected earlier but is not the M9 development baseline. Existing `user_spec/M9.8.md` and `milestones.md` remain unchanged. Do not infer a completed requirement from a filename or a UI element alone.

| Decision | Existing implementation / status | MVP v1 action |
|---|---|---|
| 1.1 | Browser frontend and routes exist | Reuse; verify deployment and access |
| 1.2 | Responsive layout and dashboard grid exist in source | Verify all core workflows on all four device categories; improve where necessary |
| 1.3 | Direct home route exists; protected access not verified | Retain direct access and verify security boundaries |
| 1.4 | Common layout/navigation and fixed home route exist | Reuse and adapt; defer personalization |
| 1.5 | Basic home page with Backtest, Replay, Paper Trading and Portfolio links | Adapt to approved three primary activities and essential status |
| 1.6 | Not required for MVP v1 | Defer |
| 1.7 | Not required for MVP v1 | Defer personalized fallback; retain baseline error handling |
| 1.8 | Full behaviour not verified | Verify and implement missing minimum behaviour |
| 1.9 | Full behaviour not verified | Verify and implement missing minimum safeguards |
| 1.10 | Update behaviour not verified | Verify minimum deployment/update behaviour |
| 1.11 | Not required for MVP v1 | No introductory guidance |
| 1.12 | Secured account not established by inspected frontend files | Verify existing backend security; implement missing minimum protection |
| 1.13 | Persistent login not established by inspected frontend files | Verify and implement as required |
| 1.14 | Authentication-aware navigation not established by inspected routes | Verify and implement as required |
| 1.15 | Shared state and conflict guarantees not verified | Verify and implement missing safeguards |
| 1.16 | Runtime and paper session foundations exist | Verify actual lifecycle independence, stop controls and persistence |
| 1.17 | Recovery-related tests exist; complete required recovery not verified | Verify and implement missing minimum recovery and safety |
| 1.18 | Shared layout shows static “Connected” text | Replace static status with accurate operational indicators; verify activity status |

## Planning status

Portion 1 design and scope classification complete. Remaining portions pending. Product design publication and implementation are separate operations. No coding or milestone completion is authorized by this document. Existing milestone status must continue to reflect actual verified implementation.
