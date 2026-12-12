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
