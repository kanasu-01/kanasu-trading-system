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

# Portion 2 — Common Application Interface and Navigation

Design and scope approved in conversation on 12 December 2026. All 19 decisions are classified MVP v1 Partial. The approved research catalogue (20 research categories, 155 individually numbered products, firms and frameworks, plus supporting technologies and standards) is the reference base for ongoing portion-specific study. Research references are not mandatory dependencies or implementation commitments. Proprietary systems are studied only through available public information. The interface previews in the discussion were illustrative, not binding pixel-level designs. Existing approved milestone semantics remain unchanged; in particular, historical replay and walk-forward analysis are not silently redefined as forward testing. No implementation is authorized by this planning record alone.

## 2.1 — Fundamental Application Layout

**Classification: MVP v1 Partial.** Approved Option C — Hybrid Adaptive Workspace.

**MVP v1:** A common application header, collapsible main navigation, central working area, page-specific controls, responsive navigation across supported devices and a basic service status indicator. Global navigation is separate from page-specific actions. Preserve usable working space for charts and tables.

**Future:** Customizable toolbars, user-defined menu arrangements, dockable/detachable panels, multiple panels in a single workspace, saved custom workspace layouts and advanced workspace management.

## 2.2 — Main Navigation Behaviour

**Classification: MVP v1 Partial.**

**MVP v1:** Support expanded (icons and names), compact (icons with accessible labels and tooltips), and hidden navigation modes; allow manual switching among all three. The header menu button remains accessible to reopen hidden navigation. Default to expanded on desktop/laptop-sized windows, compact on tablet-sized windows, and hidden on smartphone-sized windows. Adapt to available window width, not merely device identity.

**Future:** User-defined default mode, remembering the preferred mode across sessions, device-specific navigation preferences, customizable icons and menu ordering.

## 2.3 — Organization of Main Navigation

**Classification: MVP v1 Partial.** Approved Option C — Hybrid Navigation.

**MVP v1:** Logically group related navigation items while making Historical Backtesting, Forward Testing and Paper Trading directly accessible whenever main navigation is open. Highlight the active page, maintain consistent organization across devices and display only available functionalities. Avoid unnecessary nesting and inactive future features.

**Future:** User-customizable arrangements, favourites/pinned items, recently visited pages, personalized shortcuts and advanced navigation search.

## 2.4 — Common Application Header

**Classification: MVP v1 Partial.**

**MVP v1:** A consistent compact responsive header containing navigation toggle, Kanasu name/logo (identity and shortcut to Dashboard), theme toggle, Settings access, and account access for login/logout/account information as applicable. Frequently used global controls remain directly accessible; page-specific controls stay within their workspaces. Future features shall not appear as unnecessary inactive controls. Detailed identity, account and theme design is addressed in relevant decisions and portions.

**Future:** Application-wide global search across instruments, strategies, reports and functionalities; notification centre; full-screen mode; customizable toolbar.

## 2.5 — Common Workspace Structure

**Classification: MVP v1 Partial.**

**MVP v1:** Consistent reusable workspace structure supporting title, workspace-specific actions, secondary navigation where needed, responsive content area (forms, charts, tables and results), and basic activity status and error information. Use only applicable elements; simple pages remain simple. Changing sections or workspaces must not unintentionally restart a test, submit an order or discard unsaved inputs without warning.

**Future:** Custom workspace arrangements, custom toolbars, multiple simultaneous panels, resizable/detachable panels and saved workspace templates.

## 2.6 — Application Appearance and Theme

**Classification: MVP v1 Partial.**

**MVP v1:** Light, Dark and System themes; System follows device preference and is default on first access. Switch through the common header and remember selected theme within the browser. Maintain consistent appearance across pages, charts and tables, adequate contrast, and consistent profit/loss/warning/error colours supported by labels or symbols. Theme changes must not reload the application, discard inputs or interrupt ongoing activities.

**Future:** Additional themes, custom colour schemes, cross-device theme synchronization, independent chart/workspace themes, dedicated high-contrast themes and customizable financial colour conventions. Final palette and branding remain to be determined.

## 2.7 — Common Application Status Bar

**Classification: MVP v1 Partial.** Implements the presentation of the minimum status information approved in 1.18.

**MVP v1:** Common bottom status bar visible across workspaces, detailed on larger screens and compact with expandable details on smaller screens. Report actual server connectivity (connected/disconnected/reconnecting), market data connectivity (connected/interrupted/delayed/unavailable), last received data timestamp, and essential Historical Backtesting, Forward Testing and Paper Trading activity states. Show errors clearly. If unreachable, report unverifiable current activity as Unknown rather than stopped. Do not use colour alone or misrepresent stale information as current.

**Future:** Customizable status bar, network latency measurements, database/individual service monitoring, advanced activity monitoring, detailed performance metrics and advanced diagnostics/recovery controls.

## 2.8 — Navigation and Unsaved Changes

**Classification: MVP v1 Partial.**

**MVP v1:** Detect unsaved changes and indicate them. Navigate immediately when no changes would be lost. Before navigation that would lose changes, offer Save and continue (only after successful save), Discard and continue, or Stay on this page. Failed saving preserves inputs and displays error without navigating. Use browser refresh/closure warnings where supported; they cannot guarantee recovery after unexpected shutdown. Protect against conflicting saved modifications consistent with 1.15. Allow navigation during server-side activities without interruption. Saving a configuration must not automatically start a test, activate a strategy or submit an order.

**Future:** Automatic draft saving, recovery of unsaved drafts after failure, configurable autosave preferences, configuration version history, cross-device draft synchronization and advanced conflict comparison/resolution.

## 2.9 — Common Notifications, Confirmations and Error Messages

**Classification: MVP v1 Partial.**

**MVP v1:** Reusable components for temporary success feedback (only after actual success, sufficient reading time), contextual information, field-specific validation until corrected, prominent warnings while attention is required, persistent errors with corrective action where possible, explicit confirmations for destructive/consequential actions, and processing/progress indicators. Show actual progress when measurable; otherwise use indeterminate processing without fabricated percentages. Use understandable language, labels in addition to colour, and useful basic diagnostics without exposing secrets. Important errors must not automatically disappear. Avoid unnecessary confirmations for routine actions. Never present failures as completed successfully.

**Future:** Central notification centre, searchable notification history, notification preferences, email/SMS/push notifications, audible alerts and advanced diagnostic reporting. Portion 18 addresses detailed alerting functionality.

## 2.10 — Common Behaviour of Tables and Data Grids

**Classification: MVP v1 Partial.**

**MVP v1:** Reusable table structure; sorting, searching and filtering where applicable; pagination for large datasets; responsive tables with local horizontal scrolling when required; basic row inspection where applicable; record counts and appropriate totals; CSV export for relevant records; accessible headers and controls; loading, empty and failure states. Sorting/filtering applies to the intended dataset, not just the current visible page. Filtering does not alter stored records. Totals identify whether they cover all or filtered records. Missing values are not zero; dates, currencies, quantities and precision remain consistent. CSV export identifies the dataset and respects selected export scope.

**Future:** Customizable columns, multi-condition filters, grouping/pivots, resizable/pinnable columns, bulk editing/advanced selection, calculated columns, Excel/PDF export and saved table preferences/layouts. Library selection remains open pending implementation assessment.

## 2.11 — Common Chart Behaviour and Interaction

**Classification: MVP v1 Partial.**

**MVP v1:** Reusable responsive, theme-compatible chart structure; zooming, horizontal scrolling, crosshairs/tooltips, reset view, basic legends and series visibility controls, mouse and touchscreen interaction, accessible underlying numerical data, accurate axis labels/timestamps/units, and loading/empty states. Chart values match corresponding stored numerical records; missing data is not fabricated. Identify stale, delayed and incomplete data. Chart viewing actions do not change source data or strategy results. Future information is never exposed during historical replay.

**Future:** Customizable chart layouts, advanced drawing tools, custom annotations, synchronized multiple charts, simultaneous chart panels, advanced keyboard shortcuts, independent chart themes, chart image/PDF exports and advanced scale customization. Detailed market charts, indicators, drawing tools and library selection are addressed under Portion 7.

## 2.12 — Common Input Forms and Data Validation

**Classification: MVP v1 Partial.**

**MVP v1:** Reusable form components, clear labels and mandatory field indicators, appropriate controls, visible appropriate defaults, contextual instructions/units, basic dependent fields, logical grouping, frontend and server-side validation, contextual error messages, responsive keyboard-accessible controls, duplicate submission protection and reset to defaults where applicable. Server validation is authoritative; respect instrument-specific quantity, price, lot, tick and precision constraints. Missing input is not silently zero. Invalid input cannot initiate an activity. Failed submission preserves inputs; repeated clicks or network retries must not create duplicate runs/orders. Defaults must not silently change saved strategies. Saving, resetting or validating cannot initiate execution automatically. Detailed parameter rules are finalized in their respective portions.

**Future:** Customizable forms, personalized input preferences, advanced mathematical expression inputs, user-defined presets, advanced dynamic form builders, intelligent recommendations, AI-assisted configuration, advanced shortcuts, bulk editing and custom default profiles.

## 2.13 — Common Search and Instrument Selection

**Classification: MVP v1 Partial.** Workspace-specific search, not global search.

**MVP v1:** Reusable search/selection components, partial-text and case-insensitive matching, name/symbol search where applicable, suggestions while typing, basic category filters, single/multiple selection where required, clear selection indicators and clearing controls, responsive keyboard-accessible operation, and loading/no-match/failure distinctions. Distinguish identical symbols across exchanges; identify derivative expiry, strike and option type as applicable. Expired instruments remain searchable for historical research where data exists but must not be shown as currently tradable. Search respects workspace/data availability. Selection must not start a test or place an order. Search failure is not an empty result. Detailed instrument coverage/catalogue is determined under Portion 5.

**Future:** Global search, fuzzy search, natural-language search, advanced compound filters, saved searches, recent searches, favourites/frequently used instruments and AI-assisted discovery.

## 2.14 — Responsive Design and Screen Space Management

**Classification: MVP v1 Partial.** Extends 1.2, 2.1 and 2.2.

**MVP v1:** One responsive browser application across desktop, laptop, tablet and smartphone. Adapt navigation, forms, cards, charts, tables, dialogs, status bar and action controls to window width; support portrait and landscape, mouse, keyboard and touch. Preserve inputs during resizing/rotation; avoid unnecessary page-wide horizontal scrolling, allow local scrolling for wide tables/charts. Essential functionality and financial information remain accessible on smaller screens. Resizing cannot interrupt server-side activities. Test representative screen sizes. Exact breakpoints determined from implementation assessment.

**Future:** Dedicated native Android/iOS apps if required, multi-monitor management, customizable responsive layouts, specialized foldable layouts, advanced gestures, saved device-specific workspaces and advanced device-specific optimization.

## 2.15 — Accessibility and Ease of Use

**Classification: MVP v1 Partial.** WCAG 2.2 Level AA is the guiding accessibility standard; full conformance is not claimed without verification.

**MVP v1:** Basic keyboard navigation and visible focus, readable text and adequate contrast, browser zoom/text enlargement, sufficiently sized and spaced touch controls, meaningful labels/tooltips, basic screen-reader compatibility, consistent financial terminology, signs/labels rather than colour alone, and basic accessibility testing as part of normal development. Apply relevant WCAG requirements (including ordinary text 4.5:1 and large text 3:1 contrast, subject to defined exceptions). Do not create a separate accessibility milestone solely for these baseline practices.

**Future:** Custom keyboard shortcuts, advanced command system, dedicated high-contrast themes, custom font/text-size preferences, gestures, guided tutorials, enhanced accessible chart exploration, multilingual interface, accessibility profiles and comprehensive formal accessibility audit.

## 2.16 — Browser Navigation, Page Addresses and Direct Access

**Classification: MVP v1 Partial.**

**MVP v1:** Unique addresses for major workspaces, direct links to saved strategies/results, browser Back/Forward and bookmarking, descriptive tab titles, safe refresh retrieving saved information, independent tab views, authentication and authorization checks, appropriate invalid-page/missing-record/denied-access messages. Protected direct access requests authentication before access; knowing a URL does not authorize access. No passwords, keys or tokens in URLs. All records private. Opening/refreshing/bookmarking must not start tests or orders; respect 2.8 unsaved-change protection and preserve server activities when refreshing/closing. Exact routing structure is determined after assessing implementation.

**Future:** URLs preserving advanced workspace layouts, chart positions/filters, app-level navigation history, internal bookmarks, personalized shortcuts, complete temporary workspace restoration, controlled sharing with other users and advanced history management.

## 2.17 — Financial Information Display Standards

**Classification: MVP v1 Partial.**

**MVP v1:** Common formatting, Indian numbering conventions for Indian information (e.g. ₹1,00,000.00), accurate currency symbols/units, instrument-appropriate precision, consistent dates (e.g. 11 Dec 2026) and time (24-hour, e.g. 15:30:00 IST); IST default for Indian-market activity, correct time-zone context internationally. Explicit positive/negative values, zero distinct from N/A, consistent terminology and clear simulation labels. Distinguish gross/net and realized/unrealized P&L, capital, equity, return relative to identified basis, and drawdown from preceding equity peak. Distinguish recorded market data, simulated historical results, forward tests on newly arriving data and paper orders/positions/P&L. Never present simulated transactions or profits as actual earnings. Display rounding does not affect underlying calculations; do not confuse currency, index points, quantity or percentage; no silent conversion; consistent financial totals; identify incomplete, estimated and stale information. Display agrees with stored records; colours supplement signs and labels. Exact calculation/accounting definitions remain to be finalized in relevant portions.

**Future:** Custom number formats, international numbering preferences, multi-currency reporting/conversion, display precision preferences, user-configurable time zones, custom financial colours, advanced display customization, personalized reporting formats and custom report templates.

## 2.18 — Interface Performance and Loading Behaviour

**Classification: MVP v1 Partial.** Extends 1.8 and 1.16.

**MVP v1:** Progressive loading of essential interface and workspace-specific information, manageable retrieval of large datasets, responsive interface during server activities, workspace-specific loading indicators, measurable actual progress or indeterminate processing, distinct loading/empty/error states, safe retry and basic performance testing. Unrelated workspaces remain usable subject to legitimate safety/resource constraints; slow connectivity does not lose saved data; avoid unnecessary duplicate requests; stale responses cannot overwrite newer selections; retries must not duplicate runs/orders; optimization must not undermine calculation accuracy or integrity. Google's 200 ms INP benchmark is a guiding target for ordinary frontend interactions, not a guarantee for financial calculations or API requests. Processing targets are determined later based on workloads and hosting.

**Future:** Predictive preloading, advanced optimization, intelligent background caching, distributed high-performance computation, estimated completion times, advanced performance dashboards, advanced automatic retry/recovery policies and continuous performance benchmarking.

## 2.19 — Main Navigation Menu Contents

**Classification: MVP v1 Partial.**

**MVP v1:** Nine proposed main destinations subject to approved functionality and availability, with consistent naming/order and logical grouping. Home: Dashboard. Preparation: Market Data, Strategies. Primary Activities: Historical Backtesting, Forward Testing, Paper Trading. Analysis: Portfolio, Reports. System: Settings. The three primary activities are directly accessible. Show only implemented and available functionality; no live trading menu.

Related functions initially reside in parent workspaces: instrument selection in Market Data and relevant activity workspaces; charts in relevant workspaces; strategy creation/editing in Strategies; backtest configuration/history/results in Historical Backtesting; forward monitoring in Forward Testing; simulated orders in Paper Trading; simulated positions in Paper Trading/Portfolio; trade history in Reports and relevant activity workspaces; connections in Settings/Market Data; account management through account controls/Settings. Detailed secondary navigation is determined in respective portions. Approval of the menu does not approve additional Portfolio, Reports or other functional requirements. Preserve previously approved replay and WFA semantics; their placement is considered in the relevant portions.

**Future:** Dedicated advanced charting, strategy optimization, advanced market scanners, dedicated risk management, notification centre and custom menu arrangements.

## Portion 2 — Existing implementation comparison (planning evidence)

Read-only source comparison against `kanasu-01/kanasu-trading-system`, development branch `m9-v1-research-platform`, commit `44bcbe2d1dd7f4245ea7eb92effc03d0592ab1e1` (the published Portion 1 commit). No code changes, deployment inspection or runtime tests performed for this comparison. Findings are not implementation acceptance results; unverified behaviours require verification before a gap can be closed. Preserve the approved earlier milestone behaviour while reusing existing components. The gap disposition is planning guidance, not a new approved technical design or authorization to implement.

Existing frontend stack is React, TypeScript, Vite, Tailwind CSS, React Router, Radix Select, Lightweight Charts and Vitest. Retain and evaluate existing foundations before considering replacement. No new dependencies selected.

| Decision | Existing source evidence | MVP v1 planning disposition |
|---|---|---|
| 2.1 | AppLayout has a common header, horizontal navbar, runtime sidebar and scrollable content | Reuse shell and adapt to hybrid workspace |
| 2.2 | Responsive wrapping navbar; no three-mode toggle in inspected layout | Add missing modes and width-based defaults |
| 2.3 | NavLink highlights active page; menu is flat | Reorganize into approved groups; preserve relevant existing routes |
| 2.4 | Header displays identity and navbar only | Add required global controls when their related features are available |
| 2.5 | AppLayout, DashboardSection, MetricCard and page-local controls exist | Reuse shared components; verify navigation safety and standardize applicable structure |
| 2.6 | Fixed dark styles in index.css, AppLayout and chart creator; chartTheme.ts empty | Establish shared theme handling, persistence and chart compatibility |
| 2.7 | Layout displays static Connected text; PaperTradingPage has actual page-local status handling | Replace static status with verified global indicators; reuse runtime status where suitable |
| 2.8 | Editable page-local state exists; no common unsaved-change mechanism shown by inspected routes/layout | Verify persistence/conflict safeguards and introduce common protection |
| 2.9 | Page-local loading, alert/status messages and API error type exist; paper failures displayed | Reuse actual states and error handling; standardize messaging and confirmations |
| 2.10 | Backtest result tables, sticky equity headers, overflow and empty states exist | Reuse table data/formatting; add applicable shared search/filter/sort/pagination/export/inspection |
| 2.11 | Lightweight Charts replay candlesticks, SMAs, trade markers/zones and cursor-bounded candles; backtest equity displayed as a table | Reuse chart engine; verify interactions, responsive sizing and replay leakage safeguards; add missing common features |
| 2.12 | Backtest selects, labels, numeric/date inputs, client validation and busy button; paper lifecycle controls | Reuse; verify server validation, retry/idempotency and add shared form behaviours |
| 2.13 | Configuration dropdowns in BacktestPage/PaperTradingPage | Extend to applicable searchable selectors; instrument identity and history rules require later study |
| 2.14 | Breakpoint-based grids, wrapping controls, scrollable content and narrow-screen layout | Retain responsive groundwork; verify charts, touch, portrait/landscape and state preservation |
| 2.15 | Some labels, alert/status roles and Radix controls exist; home cards use click handlers | Verify keyboard operation, semantics, contrast, focus, target sizes and assistive technology support |
| 2.16 | BrowserRouter and routes for Home, Backtest, Replay, Paper and Portfolio exist | Reuse routing; verify deep-link hosting, security, saved-record routes, titles and error handling |
| 2.17 | en-IN number formatting, percentages, timezone conversion and separate P&L fields exist; page-specific formatting and raw timestamps remain | Standardize shared display conventions without altering approved calculations |
| 2.18 | Async backtest API call, paper polling/status refresh, loading states, busy controls and error handling exist | Verify server-side persistence, request races, safe retry and responsiveness; avoid claiming background durability from frontend alone |
| 2.19 | Current destinations Home, Backtest, Replay, Paper Trading, Portfolio; Portfolio is a placeholder | Align with approved conditional menu; preserve replay semantics; determine remaining destinations through respective portions |

Source references (all pinned to the comparison commit): `frontend/src/App.tsx`, `frontend/src/main.tsx`, `frontend/src/app/AppLayout.tsx`, `frontend/src/app/AppNavbar.tsx`, `frontend/src/index.css`, `frontend/package.json`, `frontend/src/pages/HomePage.tsx`, `BacktestPage.tsx`, `ReplayPage.tsx`, `PaperTradingPage.tsx`, `PortfolioPage.tsx` (under `frontend/src/pages/`), `frontend/src/chart/core/createChart.ts`, `frontend/src/chart/core/chartTheme.ts`, `frontend/src/components/CandleChart.tsx`, `frontend/src/PerformancePanel.tsx`, `frontend/src/api/apiClient.ts`, `frontend/tests/BacktestPage.states.test.tsx`, `frontend/tests/PaperTradingPage.states.test.tsx`.

## Planning status — Portion 2

Portions 1 and 2 design and scope classification complete. Portion 2 contains 19 MVP v1 Partial decisions; combined totals are 37 decisions: 4 MVP v1, 30 MVP v1 Partial and 3 Future. Subsequent portions remain pending. Publication and implementation are separate operations. No coding or milestone completion is authorized by this record. Existing milestone status must continue to reflect actual verified implementation.

# Portion 3 — Login, Authentication and Account Management

**Design status:** All 14 decisions approved by the owner. Publication pending until separately authorized. Implementation is outside this design exercise.

**Scope:** Browser-based, single-user trading research and simulation application. Historical backtesting, forward testing and paper trading only; no actual market orders in MVP v1. All 14 decisions below are classified MVP v1 Partial. Earlier approved portions remain unchanged, including Decisions 1.3, 1.12–1.16, 2.4, 2.8 and 2.16. The Future classification does not assign a release version.

## 3.1 — User Account Model and Access Permissions

**Scope: MVP v1 Partial**

**Approved design:** A single secured owner account without public registration. Opening the application, viewing a basic unprotected welcome Dashboard and changing the application theme are available before login. Personal Dashboard information, market data management, strategies, historical backtesting, forward testing, paper trading, portfolio, reports, broker/API configuration and account management require authentication. Available functionality remains subject to its own authorization and safety requirements.

**MVP v1:** Single secured owner account; secure initial administrative account creation; basic unauthenticated access; authentication for private data and functional workspaces; server-side authorization of every protected request; no public account creation. No default or hardcoded password. Do not deliver private financial information to unauthenticated clients. Hiding frontend controls does not constitute security. New functionality is protected by default unless expressly designated public. Authentication must not automatically start trading or testing; logout must not interrupt server-side activities.

**Future:** Multiple accounts, public registration, dedicated guest/demo accounts, user-specific permissions, role-based access and institutional team management.

## 3.2 — Login and Authentication Method

**Scope: MVP v1 Partial**

**Approved design:** Option A: username and password only, conditional on a suitably secured private deployment. No mandatory MFA for MVP v1. Reassess authentication security if deployment becomes publicly accessible; see revised Decision 3.13. Do not assume a single account or an obscure URL establishes private deployment.

**MVP v1:** Secure server-side credential verification, username/password form, password visibility toggle, password manager compatibility, protection against repeated failed attempts, persistent sessions and clear generic login failures. HTTPS for network-based authentication and authenticated communication. No plaintext password storage, passwords in URLs or logs, or disclosure of whether a username exists. Successful login opens the originally requested valid protected workspace; it never starts trading or testing.

**Future:** Authenticator-app MFA, other MFA methods, passkeys, external identity providers, supported biometric authenticators, physical security keys, risk-based authentication, advanced trusted-device management and suspicious-login notifications.

## 3.3 — Password Requirements and Protection

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Minimum 15 characters, support a maximum length of at least 64 characters, permit uppercase/lowercase letters, numbers, special characters, spaces and passphrases without mandatory character-composition rules. Reject common and compromised passwords. Do not require periodic changes absent compromise. Support password managers, copy/paste and visibility toggle; hide passwords by default. Change-password interface requests current password, new password and confirmation; verify existing password and enforce the approved policy. Use modern adaptive password hashing, preferably Argon2id, with unique random salts; plaintext passwords must not be recoverable from hashes. Never store passwords in GitHub, source code, browser storage, application logs or URLs. Successful password change invalidates all existing sessions and requires fresh login. Ongoing server-side activities continue.

**Future:** Advanced password policy customization, enterprise policies, continuous credential exposure monitoring, advanced credential management and password strength visualization, integrated password generation and passwordless authentication.

## 3.4 — Initial Account Creation and Password Recovery

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Secure authorized administrative procedure creates the sole account at initial deployment, setting a username and policy-compliant password and storing only the password hash. No public registration. Restart, update or redeployment shall not recreate the account or reset its password. Forgotten password recovery is performed through independently authorized secure server administration; replace the hash, invalidate all prior sessions and require fresh login. No default or temporary hardcoded password; no passwords in GitHub, command history, deployment logs or source code. Creation/recovery must not be publicly accessible. Preserve saved configurations, strategies, trading records and results, and do not interrupt ongoing server activities merely because a password is reset. Document and test both administrative procedures before operational use.

**Future:** Public registration, self-service password recovery, email recovery links, SMS recovery, offline recovery codes, external identity-provider recovery and dedicated account administration interface.

## 3.5 — Login Session Duration and Persistence

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Restore valid sessions after browser closure, device restart and application server restart. Separate sessions for distinct browsers/devices. Maximum absolute duration of 30 days since authentication, regardless of usage; expire after seven consecutive days of user inactivity. Background requests, automatic market data refresh and server-side activities do not count as user interaction. Server enforces expiry and invalidation; manual logout invalidates the current session, password change/recovery invalidates all sessions, and suspected compromise invalidates affected sessions. Use securely generated session identifiers and appropriately configured Secure, HttpOnly and SameSite browser authentication cookies; protect authenticated operations against cross-site request forgery. Invalidated or expired sessions cannot be reused. Reauthenticate when required without deleting saved information, stopping ongoing activities or automatically repeating execution operations. Limits are Kanasu-specific decisions conditional on the approved secured private deployment.

**Future:** Configurable session duration, trusted-device management, risk-based expiry, device/session dashboard, remote logout from selected devices, advanced suspicious-session detection and session security analytics.

## 3.6 — Login Interface and Authentication Workflow

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Simple consistent responsive login dialog, adapting to full-screen presentation on smaller devices where necessary. Valid session restores authenticated access automatically; otherwise open unprotected Unified Dashboard. Header Login control and selection of protected workspaces invoke a dismissible prompt. Success opens the originally requested valid internal destination. Generic incorrect-credentials messages, distinguish connection failures, allow cancel/retry and communicate login restriction periods. Cancellation leaves the user in an available unprotected workspace. Expiry requires reauthentication for protected access. Support keyboard operation, password managers, credential pasting and hidden-by-default passwords with visibility toggle. Prevent duplicate login submissions; do not display protected information before authentication. Restrict post-login redirects to valid internal destinations. Preserve eligible non-sensitive unsaved inputs where safely possible; never automatically initiate backtests, forward tests or simulated orders. Kanasu and broker authentication remain separate.

**Future:** Custom login appearance, external identity providers, account switching, advanced login history/security notifications, passwordless interface and advanced post-login workspace restoration.

## 3.7 — Logout Behaviour and Session Termination

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Logout through common account controls with confirmation dialog explaining that ongoing server-side activities continue. Apply approved Save/Discard/Stay behaviour to unsaved changes. Server invalidates current session; all shared-session browser tabs lose access and remove protected information. Independently authenticated devices remain authenticated until their own expiry/invalidation. Clear sensitive browser data appropriately; browser Back must not restore protected access. If server logout cannot be confirmed due to connection failure, hide private information and clearly indicate that termination is unconfirmed. On confirmed logout return to unprotected Unified Dashboard. Preserve saved strategies, trading records and theme preference. Historical backtests continue until completion; forward testing, paper trading and market data collection continue according to configuration. Broker connections remain governed by their own rules. Logout never automatically stops, cancels or closes activities; explicit activity Stop controls are used for that purpose.

**Future:** Selected remote-device logout, configurable logout preferences, logout from all devices through account interface, advanced session dashboard/history, custom post-logout destinations and configurable activity shutdown workflows.

## 3.8 — Protection Against Unauthorized Login Attempts

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Server-side failed-attempt tracking and progressive restriction policy for consecutive failures: attempts 1–4 allow another attempt; after 5 wait 30 seconds; after 6 wait 1 minute; after 7 wait 2 minutes; after 8 wait 5 minutes; after 9 wait 15 minutes; after each of attempts 10–19 wait 30 minutes; after 20 require authorized administrative recovery. Successful login resets the counter. Attempts made during restriction periods do not extend the restriction indefinitely. Enforce restrictions across devices/network addresses and preserve them through browser refresh, additional tabs and server restarts. Generic failure messages must not disclose account existence. Record successes and failures securely, without passwords or session credentials. Authorized administrative recovery remains available. Failed attempts alone must not interrupt valid existing sessions or server-side activities. No CAPTCHA service, external security subscription or sophisticated threat detection required for MVP v1.

**Future:** Advanced threat detection, risk-based restrictions, intelligent bot detection, advanced automated recovery, security monitoring dashboard, email/mobile alerts and geographical anomaly detection.

## 3.9 — Account Management Interface

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Minimal Account Overview and Security section accessible through common header after authentication. Show actual account username, type/status, current authentication method, last successful login, password last changed, current session expiry information (including applicable inactivity limit) and simulation-only context; provide change-password and logout controls and application settings shortcut. Do not collect unnecessary phone number, email, date of birth, residential address or other personal information. Never display passwords, hashes or session identifiers. Verify current password before changing it and invalidate all sessions after successful change. Use actual server records; viewing account or changing password does not interrupt server-side activities. Manage broker and market data provider credentials separately under connection settings. Responsive interface.

**Future:** Editing username in UI, profile picture, personal contact information, advanced profile management, active-device/session dashboard, detailed login history, MFA/passkey management, remote device management, account deletion interface and multiple-account management.

## 3.10 — Authentication Expiry During Active Usage

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Display advance warning five minutes before known expiry wherever possible, allowing save or reauthentication. Warning does not itself extend validity. Server-enforced expiry immediately restricts access and hides private data. Temporarily retain eligible unsaved inputs where secure; successful reauthentication restores requested workspace and eligible inputs, refreshes actual server activity status and retrieves current saved data with approved conflict handling. Failed authentication continues to restrict access; dismissal returns to unprotected Dashboard. Do not retain passwords, API keys or sensitive credentials as recoverable form inputs; do not expose unsaved inputs to unauthenticated users or insecure persistent browser storage. If safe retention is impossible, communicate the limitation. Existing backtests, forward tests and paper trading continue; saved records remain intact. Rejected execution requests require explicit resubmission after login; uncertain outcomes require server-status verification before another submission. No automatic resubmission or duplicate execution.

**Future:** Custom warning intervals, advanced authentication, complete workspace restoration, secure persistent draft recovery, cross-device recovery and advanced interruption recovery tools.

## 3.11 — Kanasu Authentication and Broker Authentication

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Independent owner and provider authentication systems. Login to Kanasu does not automatically authenticate the broker; Kanasu logout does not automatically disconnect the broker; broker expiry does not log owner out of Kanasu. Broker-independent functionality remains available, including backtesting saved historical data. Show actual provider authentication status to authenticated owner and distinguish it from connectivity and data freshness. Reauthenticate using officially supported provider mechanisms; successful reauthentication restores authorized data access subject to actual connectivity. Manual provider disconnection stops using that connection without deleting saved data. Keep passwords separate; securely manage server-side API secrets and tokens, never expose in GitHub, browser storage, logs or unprotected interfaces. Use market-data-only permissions where supported; even if provider credentials have trading permissions, enforce server-side prohibition of actual market order submission. Never bypass broker security. Detailed interruption handling for forward and paper trading is decided in their own portions.

**Future:** Advanced centralized credential management and rotation, proactive expiry notifications, automated renewal where officially supported, advanced provider account management and live trading subject to separate approval.

## 3.12 — Security Activity Records and Audit Trail

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Record successful and failed login, temporary restriction, administrative unlock, manual logout, session expiry/invalidation, unauthorized protected access, password change, administrative recovery, initial account creation, broker credential configuration changes and broker authentication failures. Routine navigation, chart interactions and ordinary authenticated requests need not be security events. Each record contains relevant event type, server-generated timestamp, associated account reference where applicable, outcome and necessary diagnostics. Server-side records available through authorized administration only; preserve across restart/update/logout/password recovery. Default retention 180 days subject to applicable legal and deployment requirements; automatic retention management and controlled storage growth. Protect from unauthorized access, alteration and deletion; ordinary application interfaces cannot modify records. Never include passwords, hashes, API secrets, tokens or session credentials. Avoid unnecessary personal data. Detect recording failures and prevent repeated unauthorized requests from exhausting storage. Separate security records from trading history and performance reports; avoid unnecessary interference with testing and simulated trading activities.

**Future:** Graphical security dashboard, advanced analytics and automated suspicious-activity detection, real-time monitoring, configurable retention, security record search/filter/export, email/mobile alerts and centralized security monitoring integrations.

## 3.13 — Private Deployment and Secure Application Access

**Scope: MVP v1 Partial**

**Approved revised design:** Do not introduce dedicated VPN infrastructure, private access gateways or advanced network security management in MVP v1. Reassess local, cloud or hybrid deployment architecture and additional access infrastructure when live trading is considered. No particular additional security service, subscription or hosting architecture is selected now. This revised decision supersedes the earlier unapproved proposal to require dedicated restricted-access infrastructure in MVP v1. The approved password-only condition from 3.2 remains: a suitably secured private deployment is necessary; if publicly accessible with sensitive broker credentials, reassess that condition before operational use. A local-only deployment is an available option to limit public exposure. A single user or private GitHub repository is not itself private deployment.

**MVP v1:** Username/password authentication, HTTPS for network-based access, secure credential storage, server-side authorization, basic database and server protection, secure administrative access. Development/test environments must be appropriately secured; avoid sensitive production broker credentials in publicly exposed password-only testing environments. Verify applicable deployment security before operational use.

**Future:** Dedicated VPN, private gateways, advanced network/device security management, reassessment of local/cloud/hybrid architecture and additional live-trading security infrastructure.

## 3.14 — Authentication and Security Validation

**Scope: MVP v1 Partial**

**Approved design and MVP v1:** Incorporate essential security validation into normal implementation and regression testing using existing suitable tools. Unit, integration, browser, negative, regression and deployment tests. Use controlled test clocks or equivalent for session expiry and restriction periods; test credentials instead of sensitive production credentials. Correct security defects affecting MVP v1. No additional mandatory independent review, separate security milestone or separate approval procedure solely for these tests. No formal certification required.

Minimum approved validation scenarios (the enumerated list contains 28 scenarios; the conversational caption stated 27 in error; no scenario is removed):

1. Correct credentials allow login.
2. Incorrect credentials are rejected.
3. Public account registration is unavailable.
4. Unauthorized access to protected data and operations is blocked.
5. Approved password requirements are enforced.
6. Passwords are securely hashed.
7. Password change and administrative recovery work correctly.
8. Passwords and secrets do not appear in logs.
9. Valid sessions survive browser and server restarts.
10. 30-day maximum session duration is enforced.
11. Seven-day inactivity expiry is enforced.
12. Logout invalidates current session across shared tabs.
13. Password changes invalidate all sessions.
14. Progressive login restrictions work correctly.
15. Restrictions cannot be bypassed through another browser or server restart.
16. Authorized administrative recovery works.
17. Logout does not interrupt running backtests.
18. Session expiry does not interrupt forward testing or paper trading.
19. Reauthentication does not duplicate execution requests.
20. Saved information remains intact following password recovery.
21. Broker authentication remains independent of Kanasu authentication.
22. Provider credentials remain protected.
23. Expired provider credentials are handled correctly.
24. Actual market order submission is prohibited.
25. Required security events are recorded.
26. Security records contain no sensitive credentials.
27. Approved retention policy works correctly.
28. Essential deployment security requirements are verified.

**Future:** Comprehensive penetration testing programme, advanced automated vulnerability scanning infrastructure, institutional compliance programmes, dedicated security testing environments, continuous monitoring infrastructure and formal external security certification. Expand testing when live trading or further functionality is introduced.

### Portion 3 — Existing implementation comparison (design-stage observation)

Repository: `kanasu-01/kanasu-trading-system`; development branch `m9-v1-research-platform`; inspected commit `a52cfe9bebf064f3423318c2596e8cb19f205abc`.

| Area | Existing evidence and gap |
|---|---|
| Owner authentication, account, password and session functionality (3.1–3.10) | `frontend/src/App.tsx` declares direct routes without visible authentication guards; `api/main.py` mounts backtest, paper and research routers without visible global authorization enforcement. Inspected routers do not establish the approved owner authentication. Required functionality not established by this inspection. |
| Browser/API security (3.2, 3.5, 3.13) | `api/main.py` uses wildcard CORS origins with credentials enabled; revise and verify appropriate origin, cookie and request-forgery protection before authenticated operation. |
| Provider authentication (3.11) | `core/app/session_manager.py` manages broker instances, not owner sessions. `core/broker/angelone_config.py` loads provider configuration from environment variables. `core/broker/angelone.py` provides provider authentication and token handling. Reuse suitable functionality and verify the complete credential lifecycle. |
| Actual-order prohibition (3.11) | Inspected AngelOne adapter rejects non-paper orders; `core/execution/broker_execution_engine.py` includes a live-trading flag defaulting to false. Preserve safeguards and verify prohibition across all reachable MVP paths; an adapter-level check alone is not comprehensive proof. |
| Security records (3.12) | `core/logging/log_config.py` provides basic file/console logging. Approved security audit events, access restrictions and retention are not established. Verify sensitive-data redaction. |
| Deployment (3.13) | Existing deployment was not inspected in this comparison; private-deployment condition and operational security remain unverified. No new hosting service selected. |
| Validation (3.14) | Existing frontend Vitest/testing-library tooling and backend test suite are available; specific approved authentication coverage not established. No tests executed. |

Reuse existing FastAPI, React, React Router, broker authentication, logging and test foundations wherever suitable. This comparison is a read-only source inspection, not a comprehensive security audit or runtime verification. Exact libraries, storage implementation and deployment architecture remain open for implementation. Persistent Project control files could not be retrieved; current canonical design and Global SOP registry were consulted. No repository files were modified in this design step.

### Portion 3 completion status

14 approved decisions, all MVP v1 Partial. Design approval complete; publication and implementation are separate activities. Following verified append-only publication, cumulative product design will comprise 3 of 20 portions and 51 approved decisions (4 MVP v1, 44 MVP v1 Partial, 3 Future). Earlier canonical text shall be preserved byte-for-byte. Next design portion: Unified Dashboard.

# Portion 4 — Unified Dashboard

**Design status:** All 13 decisions approved by the owner. Publication pending until separately authorized. Implementation is outside this design exercise.

**Scope:** Browser-based, single-user trading research and simulation application. MVP v1 supports historical backtesting, forward testing and paper trading; live trading remains Future. The Dashboard is the default startup page under 1.5. Preserve the accepted requirements of Portions 1–3, including progressive loading (1.8), connectivity and freshness (1.9), server-side activity continuity (1.16), service status (1.18), common header and status bar (2.4, 2.7), navigation (2.19), authentication (3.1) and session lifecycle. The complete design is not permission to implement deferred functionality.

## 4.1 — Seven-Box Modular Unified Dashboard

**Scope: MVP v1 Partial.**

**Approved design:** Adopt a QuantConnect-inspired modular Dashboard instead of a navigation-only home page. Seven principal boxes comprise the complete design: Indian Markets, Global Markets, Historical Backtesting, Forward Testing, Paper Trading, Live Trading and Portfolio. Each box summarizes its respective functionality and provides access to the dedicated workspace. Combine useful research monitoring, market overview, execution monitoring and financial overview principles found in QuantConnect, TradingView, Dhan, AlgoTest, Zerodha and Interactive Brokers, while preserving Kanasu's separate Forward Testing and Paper Trading workspaces. Boxes use consistent styling but need not have identical dimensions. The layout adapts to available screen space, and boxes load and refresh independently.

**MVP v1:** Default responsive Unified Dashboard; five active boxes (Indian Markets, Historical Backtesting, Forward Testing, Paper Trading, Portfolio) with the specific minimum contents approved below; essential status and common status bar integration; authentication-aware content; navigation into dedicated workspaces. Before authentication, only the unprotected welcome Dashboard and permitted navigation/login controls are available. Private information must not be delivered to unauthenticated clients. No automatic execution when opening the Dashboard or a box. No fabricated market information, financial figures or progress; unavailable information is not zero. Use actual server records and distinguish different activity environments. Individual section failures must not block unrelated navigation.

**Future:** Global Markets and Live Trading boxes, comprehensive market overview, advanced performance summaries and visualizations, recent activity summaries, watchlists, heatmaps, customizable widgets, resizing/rearrangement/hiding and saved or multiple Dashboard layouts. No inactive placeholders for deferred boxes. Specific contents and scope follow 4.2–4.13.

## 4.2 — Indian Markets Box

**Scope: MVP v1 Partial.**

**Approved design:** Compact Indian equity market overview within a single Dashboard box, using a consistent presentation of index names, exchange identification, latest values, changes, mini charts, market session status and freshness. Six indicators in the complete design: NIFTY 50, SENSEX, NIFTY BANK, NIFTY Financial Services, NIFTY Midcap 100 and INDIA VIX. The last is a volatility indicator, not an equity price index. NSE and BSE session status may be shown in the box.

**MVP v1:** NIFTY 50, SENSEX and NIFTY BANK; index name, exchange name, latest available index value, point change and percentage change, small intraday chart where authorized data is available, market status, timestamp and freshness; automatic updates using available authorized provider data; access to the Indian Markets section of Market Data. During market hours display latest available data; after close retain latest valid session data; show holidays when verified; identify delayed data and interruptions and last received timestamp. Show N/A or equivalent for unavailable data, not zero. One unavailable index must not hide other available indices. Do not fabricate a chart when data is missing. Protected market information is hidden before authentication. Respect provider coverage, licensing and refresh limits; do not purchase a new paid data subscription solely for this box.

**Future:** NIFTY Financial Services, NIFTY Midcap 100 and INDIA VIX; additional sectoral/derivatives-related indicators; configurable index selection; day high/low, previous closing value display, 52-week high/low, multiple chart timeframes, market breadth, sector heatmaps, advanced market analytics and customizable widgets. The underlying previous close needed to compute changes must still be valid in MVP v1 even though its separate display is deferred.

## 4.3 — Global Markets Box

**Scope: Future.**

**Approved complete design:** A Global Markets box consistent with Indian Markets, containing eight international equity indices: S&P 500, NASDAQ 100, Dow Jones Industrial Average, FTSE 100, DAX, Nikkei 225, Hang Seng and Shanghai Composite. Group separately four additional global indicators: GIFT NIFTY futures, Brent Crude Oil, Gold and USD/INR. Each indicator displays name and geographical region where applicable, latest value with appropriate currency/unit, point or price change and percentage change, mini chart, market session status, timestamp and live/delayed/closed-session/unavailable data status. Determine each market's session independently using its own calendar/time zone. Clicking the box opens Global Markets in Market Data. Future custom indicators and chart timeframes may be supported.

**MVP v1 baseline:** Architecture accommodates a future Global Markets box. Do not implement or display the box, create inactive placeholders, integrate global data solely for it or purchase an additional data subscription. Exact indicator/provider identities, data rights and international calendar coverage shall be verified when the feature is implemented.

## 4.4 — Historical Backtesting Box

**Scope: MVP v1 Partial.**

**Approved design:** Consolidated historical research statistics and operational monitoring, with navigation to the main Historical Backtesting workspace and supported individual execution details/results.

**MVP v1:** Number of distinct strategies backtested; total, completed, running, queued (where supported), failed and interrupted backtests; running backtest name and configuration summary (including applicable instrument, timeframe and historical period); actual execution progress; latest completed backtest; independent automatic refresh; navigation to dedicated workspace and individual details where supported. Present queued, running, completed, failed, interrupted, cancelled and unknown states as applicable to the authoritative lifecycle. Unknown means current status cannot be verified. Map presentation states without changing previously approved execution semantics. Use measurable progress only; otherwise indicate indeterminate progress. Multiple runs of one strategy must not inflate distinct strategy counts; retries must not incorrectly inflate backtest counts. Incomplete results are not completed results. Opening a box or result never starts execution. Historical simulated profits must not be added to paper trading or actual balances.

**Future:** Latest result financial metrics (net P&L, return, maximum drawdown, profit factor, win rate, trade count), mini equity/drawdown curves, best-performing strategies, performance rankings, comparison summaries, resource usage and execution analytics, customizable statistics and filters, advanced Dashboard controls. Detailed financial analysis remains in the dedicated backtesting workspace subject to its own approved scope.

## 4.5 — Forward Testing Box

**Scope: MVP v1 Partial.**

**Approved design:** Consolidated overview of strategies evaluated on subsequent market data, emphasizing operational status, duration, simulated trade counts and data interruptions, with Forward Testing distinct from Paper Trading.

**MVP v1:** Distinct strategies forward tested; total, active, completed, interrupted, failed and cancelled tests; active strategy names, instrument and timeframe, commencement date, elapsed duration, simulated trade counts, market data availability, latest completed forward test summary; independent status refresh and navigation to Forward Testing. Presentation states: scheduled, active, waiting for hours/data, paused where supported, completed, interrupted, failed, cancelled and unknown, mapped to authoritative lifecycle without changing its semantics. Open-ended tests display duration rather than invented completion percentages. Multiple tests of a strategy must not inflate distinct strategy count. Identify data gaps and interruptions. No future market data exposed to a forward test. Editing a saved strategy shall not automatically modify a running test. Opening Dashboard shall not start, stop or restart tests; testing continues independently of browser closure/logout, subject to previously approved recovery safeguards.

**Future:** Net simulated P&L summary, mini equity curves, win rate, profit factor, maximum drawdown, advanced financial analytics, comparison against historical backtesting, strategy rankings, customizable statistics/filters and advanced Dashboard execution controls. Detailed analysis is subject to the separate Forward Testing design.

## 4.6 — Paper Trading Box

**Scope: MVP v1 Partial.**

**Approved design:** Operational and financial overview with the owner's refinement that overall Paper Trading running status must be prominently displayed first, separate from individual strategy states and market data connectivity. The box provides access to the Paper Trading workspace. A running strategy does not imply that orders are executing at that instant.

**MVP v1:** Prominent overall execution status; number of active strategies, open simulated positions, pending simulated orders and completed simulated trades; total net, realized and unrealized simulated P&L; active strategy names and status; market data availability and last received timestamp; essential execution errors and interruptions; independent automatic refresh; navigation. Overall presentation states: Running (confirmed active), Waiting (active operation waiting for market hours or data), Idle (no running activity), Paused (where supported), Stopped (explicitly stopped), Interrupted (unexpected interruption), Failed and Unknown (cannot verify). When individual strategies have different states, show individual states and highlight failures or interruptions alongside the overall status. Map states to authoritative server records without changing existing semantics. A data interruption alone does not establish that execution stopped. Overall running status must reflect actual execution records, not browser activity or connectivity alone.

**Financial safeguards:** Realized P&L represents simulated closed-position profit/loss; unrealized P&L represents simulated open-position valuation using available prices; net P&L accounts for both and applicable simulated transaction costs without double counting. Use consistent reporting periods, scope, valuation rules and cost treatment; precise calculations belong to Paper Trading and Portfolio design portions. Clearly label all figures simulated. Exclude historical backtest and forward test profits from paper trading balances. Counts come from authoritative records. Identify stale prices, unavailable values, errors and interruptions; never replace missing data with zero or present stale valuation as current. Paper Trading and Portfolio financial figures shall be consistent for matching scope and valuation. Dashboard opening never starts, stops or modifies activity. Server-side operations continue independently of logout/closure subject to interruption safeguards. Actual market orders remain prohibited.

**Future:** Individual strategy P&L summaries, mini equity/P&L curves, win rate, profit factor, maximum drawdown, performance ranking, advanced risk/exposure and execution statistics, advanced lifecycle monitoring, customizable statistics/filters and Dashboard trading controls. Detailed order, position and execution controls remain within Paper Trading initially.

## 4.7 — Live Trading Box

**Scope: Future.**

**Approved complete design:** Future actual trading overview with prominent overall execution status (running, waiting, paused, stopped, interrupted, failed or unknown, as applicable), active strategies and individual states, actual positions/exposure, pending/completed/rejected orders, realized/unrealized/net actual P&L, account equity and available funds, used/available margin and utilization, equity/P&L curve, broker authentication/connectivity, market data freshness, risk status/limit violations, reconciliation status, critical errors and direct navigation to Live Trading.

**Future safety boundaries:** Keep actual and simulated figures separate. Stopped strategy does not establish that positions are closed; broker disconnection does not establish that orders are cancelled. Clearly identify unverified exposure, orders and positions; reconcile broker records before safely resuming interrupted trading. Opening Dashboard must never initiate real trading. Emergency stop, order cancellation and position square-off are distinct operations. Detailed controls, financial calculations, regulatory and security requirements await the separate future design; reassess local, cloud or hybrid deployment as approved in 3.13.

**MVP v1 baseline:** Dashboard architecture accommodates a future Live Trading box. No displayed placeholder, actual market orders, Live Trading workspace implementation or additional live trading infrastructure under this decision.

## 4.8 — Portfolio Box

**Scope: MVP v1 Partial.**

**Approved design:** Financial position overview, distinct in purpose from Paper Trading operational monitoring. Use the same authoritative accounting records and consistent valuations where scope and period match.

**MVP v1:** Initial simulated capital, current portfolio equity, available simulated capital, realized and unrealized P&L, total net P&L, net return percentage, open position count, valuation timestamp/freshness, independent refresh and navigation to Portfolio. Distinguish available capital, equity and allocated capital. Label all financial figures simulated. Exclude historical backtest profits and forward testing research records from paper trading balances. Do not aggregate independently allocated simulated capital as though it were one shared portfolio; exact capital allocation and accounting model belongs to Portion 16. Use authoritative server records and consistent P&L/valuation calculations with Paper Trading. Do not double-deduct transaction costs; identify stale and incomplete valuations, never treat missing values as zero. Actual and simulated capital must never be combined. Clicking opens the workspace without initiating trading.

**Future:** Mini equity curve, capital allocation chart, maximum drawdown, daily/weekly/monthly returns, benchmark comparison, advanced risk-adjusted metrics, sector/instrument exposure, configurable performance periods, advanced risk/allocation analytics, multiple portfolio management and separate actual live trading portfolio overview. Detailed financial calculations and reporting rules remain subject to the respective design portions.

## 4.9 — Dashboard Layout and Arrangement of Boxes

**Scope: MVP v1 Partial.**

**Approved design:** Fixed logical responsive modular grid with consistent card styling, flexible dimensions and spacing. MVP v1 default arrangement on sufficient desktop workspace width: Indian Markets across the top; Historical Backtesting, Forward Testing and Paper Trading in a row beneath; Portfolio across the bottom. Complete design: Indian and Global Markets side by side; Historical Backtesting and Forward Testing, then Paper Trading and Live Trading in an adaptive two-column activity grid; Portfolio full width beneath. These are logical arrangements, not fixed pixel dimensions. The complete arrangement does not authorize Future implementation.

**MVP v1:** Five active boxes with no blank reserved spaces. Multiple columns on wide screens; two or three columns on laptops as width permits; generally two on tablets; one vertical column on mobile. Adapt to actual workspace width including expanding/collapsing navigation. Consistent spacing, flexible heights and widths, vertical scrolling without unnecessary horizontal page scrolling; readable numbers and mini charts; prominent running states and failures; Light/Dark themes. Resize without reload or interruption of activities. Layout changes never start, stop or modify activities.

**Future:** Manual drag-and-drop rearrangement, box resizing, hide/show options, saved personalized layouts, device-specific layouts and multiple Dashboard configurations. Exact dimensions/breakpoints are implementation details.

## 4.10 — Dashboard Navigation and Box Interactions

**Scope: MVP v1 Partial.**

**Approved design:** Two-level navigation: box opens its dedicated workspace; individual entries open relevant details where supported. Dashboard is primarily a monitoring/navigation interface, not an execution console.

**MVP v1:** Indian Markets opens Market Data — Indian Markets; Historical Backtesting opens Historical Backtesting; Forward Testing opens Forward Testing; Paper Trading opens Paper Trading; Portfolio opens Portfolio. Supported index links open instrument details/chart; running backtests open execution details, completed backtests saved results, active forward tests monitoring details and paper strategies execution details. Individual links only when destinations exist. Kanasu logo returns to Dashboard; browser Back returns to previous page. Clear interaction cues, mouse/touch/keyboard accessibility, visible focus, distinguish independent links so they do not trigger parent navigation. Protected destinations require authentication; on successful login open the requested supported destination. Retrieve current information on return. Respect unsaved-change safeguards. Server activities continue independently of navigation. No automatic execution; no Dashboard start/stop controls, order submission/cancellation or strategy editing in MVP v1. No inactive or misleading controls for unimplemented features.

**Future:** Global Markets and Live Trading links when implemented; customizable box actions, advanced context menus, execution shortcuts and quick actions, custom navigation preferences, advanced restoration and configurable keyboard shortcuts. Exact routes and supported detail destinations determined against the existing implementation.

## 4.11 — Dashboard Data Refresh and Synchronization

**Scope: MVP v1 Partial.**

**Approved design:** Independent adaptive automatic refresh, using simple periodic server requests and existing mechanisms where suitable. Approved starting display refresh intervals: Indian indices 5 seconds during market hours; running historical backtest progress 2 seconds; active forward testing status 5 seconds; active paper trading running status 2 seconds; active paper trading P&L 5 seconds; active portfolio valuation 5 seconds; inactive activity statistics 30 seconds. Subject to provider limits and actual performance validation. These intervals govern display, not strategy event processing or order execution frequency.

**MVP v1:** Retrieve current information on opening/returning to Dashboard; independently refresh boxes while visible; suspend unnecessary hidden-tab refreshes; reduce unnecessary refresh after market close; display backtest completion on next update; identify stale data when disconnected and retry with controlled intervals/backoff; refresh immediately upon reconnection; unaffected boxes continue updating; stop protected requests on logout/expiry; manual refresh without entire app reload. Dashboard reads authoritative server records; execution processes remain independent. Refresh must not initiate or repeat execution. Distinguish data timestamp from Dashboard refresh timestamp. Prevent older responses overwriting newer data and duplicate/overlapping requests. Paper Trading and Portfolio use consistent server-side valuation snapshots. Automatic refresh does not extend user inactivity period. Respect provider limits/licensing, avoid unnecessary direct provider requests from individual tabs and mark last-known information stale where current status cannot be verified.

**Future:** Global/Live Trading refresh design, advanced event-driven updates, tick-by-tick visualization, configurable intervals, distributed caching, advanced cross-device synchronization, adaptive performance optimization, latency monitoring and streaming infrastructure. No additional library or paid service selected.

## 4.12 — Dashboard Loading, Empty States and Error Handling

**Scope: MVP v1 Partial.**

**Approved design:** Reusable independent loading, empty and error states for all boxes and potentially other workspaces. Distinguish loading (local indicator/skeleton), empty (confirmed no records), available (actual current information), refreshing (retain existing valid information), stale (last known with timestamp/warning), partial (valid fields plus unavailable indicators), unavailable (N/A or equivalent), error (explanation/retry where applicable), unknown (unverifiable operational state) and authentication required (hide private data/request login). Zero only when confirmed actual zero.

**MVP v1:** First-time states: Indian Markets — data unavailable or configuration required; Historical Backtesting — no backtests executed; Forward Testing — no tests configured; Paper Trading — no activity yet; Portfolio — no simulated portfolio initialized. Provide navigation to respective implemented workspace. Never create demonstration strategies, trades, balances or fabricated results to fill empty Dashboard. Box failures do not prevent other boxes from working; loading does not unnecessarily block navigation. Failed refresh does not erase previously valid information without explanation. Stale information never presented as current; failures distinct from empty state. Retry retrieves information only and does not restart executions. No passwords, API credentials or sensitive technical details in messages. Important errors remain visible until resolved or appropriately acknowledged. Accessible messages not dependent on colour alone.

**Future:** Advanced loading animation, onboarding, advanced recovery interfaces, diagnostic Dashboard, intelligent automated recovery, comprehensive offline Dashboard and customizable error presentation.

## 4.13 — Dashboard Validation and Regression Testing

**Scope: MVP v1 Partial.**

**Approved design:** Minimum 37 validation scenarios across nine groups, integrated into normal development and regression testing without a separate independent review, testing milestone or additional approval procedure. These are planned validation requirements, not results of completed tests.

**MVP v1 validation scenarios:**

1. Dashboard structure (4): Default opening page; all five approved boxes available; Global Markets and Live Trading absent; no private information before authentication.
2. Indian Markets (4): Correct approved index values and changes; mini charts accurately reflect available data; correct session status and freshness; unavailable data not represented as zero.
3. Historical Backtesting (4): Accurate strategy/backtest counts; measurable progress reflects actual execution; completed, failed and interrupted states distinguished; latest completed result links to correct record.
4. Forward Testing (4): Accurate active/completed counts; correct duration and simulated trade count; data interruptions indicated; statistics separate from paper trading.
5. Paper Trading (4): Overall running status reflects actual execution; correct strategy/order/position counts; correct realized/unrealized/net P&L; connectivity and execution status separate.
6. Portfolio (4): Accurate capital/equity/return; financial consistency with Paper Trading; transaction costs not double-counted; historical/forward test profits excluded.
7. Layout/navigation (4): Responsive desktop/tablet/mobile layout; correct box destinations; supported individual links open correct records; navigation never initiates execution.
8. Refresh/error handling (5): Approved refresh intervals; older responses cannot overwrite newer; isolated box failures; stale/empty/unavailable/unknown distinctions; protected requests stop after logout/expiry.
9. Operational continuity (4): Refresh does not duplicate executions; browser closure does not terminate server activity; returning retrieves current status; no actual market orders through Dashboard.

**Testing approach:** Unit tests for statistics/formatting/presentation; integration tests against authoritative records; browser tests for layout/navigation/interactions; negative tests for failures and unauthorized access; regression tests; basic performance tests for refresh load. Use existing tools where suitable and controlled data to avoid unnecessary dependencies on live markets. Verify financial calculations against underlying records, not just matching displayed values; compare Paper Trading and Portfolio for the same scope, period, valuation timestamp and cost treatment. Correct defects affecting approved MVP v1 behaviour.

**Future:** Advanced visual regression infrastructure, comprehensive performance benchmarking, large-scale load/stress testing, advanced accessibility audits, continuous Dashboard performance monitoring, advanced automated monitoring and institutional QA systems.

### Portion 4 — Design references and existing implementation comparison

Research references used for design principles during the decision discussions: QuantConnect research and deployment monitoring; AlgoTest strategy/execution monitoring; TradingView market and strategy presentation; Dhan and Groww market overviews; Moneycontrol and NSE market information; Zerodha Kite and Interactive Brokers portfolio and account summaries; NautilusTrader post-backtest reporting; IBM Carbon and Material Design responsive modular layouts; PatternFly empty/loading states; W3C WCAG 2.2 accessibility; MDN Page Visibility and TanStack Query refresh patterns; Playwright user-facing testing. These are publicly documented reference practices, not a requirement to adopt their software, subscribe to services, reproduce their interfaces or claim conformance. Specific provider data coverage, licensing and implementation compatibility require later verification.

Repository inspection at `9e9ea17adfe112f034e78bbd1e23c00a0683975d` on `kanasu-01/kanasu-trading-system`, branch `m9-v1-research-platform` (source inspection only, not runtime tests):

| Decisions | Existing source evidence | Assessment |
|---|---|---|
| 4.1, 4.9, 4.10 | `frontend/src/pages/HomePage.tsx`, `frontend/src/App.tsx`, `frontend/src/components/dashboard/DashboardSection.tsx`, `frontend/src/components/dashboard/MetricCard.tsx` | Root route opens HomePage; responsive navigation cards and reusable section/metric components exist. Current cards link Backtest, Replay, Paper Trading and Portfolio, not the approved monitoring grid. Reuse components; preserve accepted Replay/WFA behaviour and account for their placement separately. |
| 4.2, 4.3 | `core/market_data/instrument_registry.py`; market-data feed, provider binding and candle store modules in repository tree | Market data foundations exist; approved three-index Dashboard coverage, authorized data rights and mini charts not established. Global box deferred. |
| 4.4 | `api/routes/research_routes.py`, `core/research/research_job_queue.py`, existing backtest/research APIs | Research progress and queue snapshots exist; cross-activity Dashboard counts, lifecycle mapping and actual progress need verification/integration. Preserve existing semantics and identities. |
| 4.5 | `frontend/src/App.tsx`, `frontend/src/pages/ReplayPage.tsx`, walk-forward modules present | No dedicated Forward Testing route in inspected App.tsx. Do not assume replay or walk-forward equals approved Forward Testing. Preserve existing semantics. |
| 4.6 | `frontend/src/pages/PaperTradingPage.tsx`, `api/routes/paper_trading_routes.py`, `api/models/paper_trading_models.py` | Status endpoint, 2-second polling, session identity, CREATED/RUNNING/STOPPED/FAILED states and financial snapshot fields provide reusable foundations. Single-session response is not evidence of multi-strategy aggregate support; overall status and counts must follow approved execution model. |
| 4.7 | Live Trading outside approved MVP scope | No new implementation authorized. Preserve existing real-order prohibition and verify across relevant paths during development. |
| 4.8 | `frontend/src/pages/PortfolioPage.tsx`, `core/portfolio/pnl_snapshot.py`; portfolio manager in tree | Portfolio frontend is a placeholder; P&L snapshot fields exist. Integrate only with approved accounting model and consistent valuation scope. |
| 4.11, 4.12 | `frontend/src/api/apiClient.ts`, `frontend/src/pages/PaperTradingPage.tsx`, `frontend/src/app/AppLayout.tsx` | API errors and polling foundations exist. Independent Dashboard refresh/state handling not established. Current common status literal Connected is not verified connectivity. Replace with actual service status; enforce authentication in accordance with Portion 3. |
| 4.13 | Existing API, research, market data, portfolio and runtime test paths | Existing test infrastructure available; approved Dashboard-specific validation remains to be implemented and run. |

No framework replacement, new provider, paid service or specific Dashboard refresh library selected. No runtime tests performed. Persistent Project control documents could not be retrieved at the beginning of Portion 4; live canonical design and Global SOP registry were consulted. Global SOP requires separate human approval for staging, commit and push. No earlier portion may be rewritten as part of this append.

### Portion 4 completion status

13 approved decisions: 11 MVP v1 Partial, 2 Future (4.3 and 4.7), 0 fully MVP v1. Design approval complete; publication and implementation separate. After verified append-only publication, cumulative design will comprise 4 of 20 portions and 64 approved decisions (4 MVP v1, 55 MVP v1 Partial, 5 Future). Earlier canonical text shall be preserved byte-for-byte. Next design portion: Market and Instrument Selection.
