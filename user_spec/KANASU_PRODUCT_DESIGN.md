# Kanasu Product Design

> **Owner decision, 28 December 2026:** Walk-Forward Analysis for version 1 is specified in [M10](M10.md). Items in Portions 12, 13 and 14 that are not yet built and are not in M10 are later work.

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

**MVP v1:** Reusable search/selection components, partial-text and case-insensitive matching, name/symbol search where applicable, suggestions while typing, basic category filters, single/multiple selection where required, clear selection indicators and clearing controls, responsive keyboard-accessible operation, and loading/no-match/failure distinctions. Distinguish identical symbols across exchanges; identify derivative expiry, strike and option type as applicable. Expired instruments remain searchable for historical research where data exists but must not be shown as currently tradable. Search respects workspace/data availability. Selection must not start a test or place an order. Search failure is not an empty result. Detailed instrument coverage/catalogue is determined under Portion 5. Use the shared catalogue search and selection rules in §5.3.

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

**MVP v1:** Ten proposed main destinations subject to approved functionality and availability, with consistent naming/order and logical grouping. Home: Dashboard. Preparation: Market Data, Strategies. Primary Activities: Historical Backtesting, Walk-Forward Analysis, Paper Trading. Analysis: Portfolio, Reports. System: Settings, Control Panel. The three primary activities are directly accessible. Show only implemented and available functionality; no live trading menu.

Control Panel is an owner-only main navigation destination. Its initial page, Instrument Master, provides instrument master download, validation results, catalogue updates and automatic refresh status. Control Panel also holds Charges. Common application preferences remain in Settings.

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

# Portion 5 — Market and Instrument Selection

**Status:** Human design approved on 12 Dec 2026; implementation and publication are separate. All eleven decisions are classified MVP v1 Partial. This is a human-language specification, not an implementation or an authorization to change application code. It is to be appended to `user_spec/KANASU_PRODUCT_DESIGN.md` without changing any earlier content.

**Objective:** Provide consistent selection of markets, exchanges, individual instruments, derivative contracts, reusable instrument groups and historically applicable research universes across Market Data, Charts, Strategy Creation, Historical Backtesting, Forward Testing, Paper Trading and relevant Portfolio functionality. Preserve previously accepted instrument, provider-binding, research lineage, historical coverage, replay and walk-forward semantics. No actual market order submission in MVP v1. All market coverage is conditional on verified instrument identities, authorized data, applicable specifications and supported simulation capabilities.

## 5.1 — Supported Markets and Asset Classes

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** Indian-market-first, globally extensible architecture. A common hierarchy distinguishes market/country, exchange, segment or asset class, and individual instruments. Additional markets and asset classes must be introducible without invalidating existing saved strategies and research results.

**MVP v1:** NSE and BSE partial coverage: cash equities, market indices, index futures, index options, stock futures and stock options, where actually listed and supported. Market indices support observation, analysis and strategy signals, not direct order execution. Identical company symbols on different exchanges must remain distinguishable. Derivative contracts must identify the underlying, expiry, strike and option type as applicable. Historical research may select expired and delisted instruments wherever reliable records exist. Catalogue membership is not proof of data availability. Unimplemented instruments must not appear as selectable execution options. No actual market orders.

**Future:** MCX commodity derivatives (including gold, silver, crude oil and natural gas), NCDEX agricultural derivatives, international markets, ETFs, currency derivatives, commodity futures and options, bonds and fixed income, REITs/InvITs, international equities and derivatives, forex, cryptocurrencies, and comprehensive additional asset-class coverage. No unsupported Future options presented as operational in MVP v1.

**Comparative design references:** NSE market and contract classification, Zerodha Kite instrument master, QuantConnect multi-asset architecture, SEBI exchange/segment classification. Exact production coverage and data acquisition remain subject to verification.

## 5.2 — Instrument Identification and Master Catalogue

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** One authoritative, provider-independent instrument master catalogue shared by all workspaces. Permanent Kanasu instrument identities must remain independent of trading symbols and provider-specific identifiers. Reuse existing canonical registry and effective-dated provider bindings; do not create a competing identity system.

**MVP v1:** Each record includes a unique Kanasu ID, name, trading symbol, country/market, exchange, exchange segment, instrument type, currency, lifecycle status, information source and update timestamp. Exchange identifier or ISIN where applicable and available; derivative underlying and expiry, option strike and Call/Put; applicable lot size, tick size, contract multiplier, listing/expiry dates where available; applicable provider instrument mappings. Distinguish unavailable fields from not-applicable fields. Historical specifications must be effective-dated and preserved. Provider identifiers may be reused and shall not be used as permanent canonical IDs.

**Lifecycle:** Active instruments may be eligible for historical research and current simulation, subject to data and activity checks. Suspended instruments may be historically researched but are ineligible for new execution while suspended; expired and delisted instruments may be historically researched but cannot be used for current execution; not-yet-listed instruments cannot be used before listing or for current execution; unknown lifecycle requires verification and blocks current execution. Indices remain non-executable. Historical eligibility is evaluated for the historical period, not today's lifecycle.

**Changes:** Verified symbol changes preserve identity; exchange-specific listings remain separate; expired contracts are retained; new contracts receive distinct identities; changes in lot/tick sizes preserve their historically applicable values; provider token changes update effective-dated mappings. Mergers/restructuring require authoritative evidence of identity continuity and must not assume equivalence. Updated records shall not retrospectively change research results. Preserve accepted gap, overlap and ambiguity handling.

**Future:** Comprehensive global security master, cross-market relationships, corporate relationship mapping, sector/industry/market-capitalization and fundamental classifications, advanced corporate-action automation, comprehensive historical coverage, multi-provider reconciliation and instrument data-quality analytics.

**Comparative design references:** QuantConnect permanent security identifiers; Zerodha Kite instrument catalogue; NSE contract specifications. Acquisition, synchronization and storage design belongs to Portion 6.

## 5.3 — Market and Instrument Search Interface

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** A reusable, searchable selector across workspaces, with contextual eligibility restrictions. Users may search directly without selecting an exchange or asset class first; filters are optional.

**MVP v1:** Name and symbol search, partial and case-insensitive matching, suggestions while typing, exact name/symbol priority, exchange and asset-class filters, derivative underlying/expiry/strike/Call-Put filters, historical search, single/multiple selection where supported. Search results originate from the authoritative catalogue and display name, symbol, exchange, type, relevant derivative specifications, historical/expired/delisted status, analysis-only or execution eligibility, and verified data availability. Distinct exchange listings stay distinguishable. Selections reference canonical IDs; duplicate selections are prevented, filters do not silently remove existing selections, selections can be cleared. Distinguish loading, no matches and failures; keyboard, mouse and touch accessibility. Selecting instruments never starts a test or submits an order.

Instrument suggestions use the shared validated Kanasu catalogue. Match by symbol and name, display exchange and instrument type, and store the permanent Kanasu ID when the user chooses a result. Current feed observations support current discovery. Historical searches require dated evidence.

**Workspace behaviour:** Market Data browses supported current and historical instruments; Charts selects instruments for analysis; Strategy Creation selects signal, execution or underlying instruments; Historical Backtesting includes verified expired/delisted instruments for applicable dates; Forward Testing selects eligible subsequent observation/simulation instruments; Paper Trading distinguishes current eligible execution instruments from signal instruments; Portfolio searches instruments in recorded positions/transactions. Historical date/period is respected. Preparing a configuration with unavailable data is permitted where appropriate, but execution requires satisfied prerequisites. Multiple selection alone does not authorize simultaneous or portfolio-level execution.

**Future:** Recent searches, favourites/frequently used instruments, typo-tolerant/fuzzy and natural-language search, advanced fundamental/technical filters, advanced option-chain search, saved searches, personalized preferences and AI-assisted discovery.

**Comparative design references:** TradingView symbol search; Zerodha Kite derivative search; QuantConnect historical selection.

## 5.4 — Futures and Options Contract Selection

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** Both fixed contract selection (one specific contract identity) and rule-based selection (resolve at a configured time) are supported. Contract selection is distinct from order execution. Historical resolution uses only information and contracts available at the applicable decision time.

**MVP v1 futures:** Specific expiry contracts, near-month, next-month, far-month where listed, and expired historical contracts. **MVP v1 options:** Specific expiry, nearest available expiry, current/next weekly expiry where actually listed, current/next monthly expiry, fixed strike, Call/Put, ATM, ITM and OTM strike offsets. No assumption of universal weekly listings, expiry weekdays, strike intervals or lot sizes. Use actual applicable exchange listings, expiry calendar and contract specifications.

**Strike selection:** Underlying spot price is the reference for equity/index options. ATM means the closest listed strike; when equally close select the higher listed strike. ITM/OTM offsets are measured in steps along the applicable listed strike ladder from selected ATM: calls ITM toward lower strikes and OTM toward higher; puts ITM toward higher and OTM toward lower. Selection timing at entry or configured session time. The reference price and listed strikes must be known at the selection time. Never silently substitute an unavailable required expiry or strike.

**Historical and operational rules:** Distinguish underlying and resolved contract; validate at selection/execution time; record the rule, reference price, selection timestamp and resolved canonical ID. Today's catalogue is not a substitute for historical listings. Preserve expired contract identities and saved results. Distinguish selection failure from data failure. Changing ATM does not replace an open position; monitor its original contract until explicit strategy adjustment, exit or rollover rules apply. Selecting a contract never submits an order. No look-ahead bias.

**Future:** Continuous futures analytics (never directly executable), volume/open-interest-based selection, advanced rollover, premium/Delta/percentage-distance/implied-volatility/liquidity-based selection, futures or synthetic-futures strike references, advanced option-chain analytics, multi-leg optimization and dynamic adjustments. Detailed multi-leg strategies, expiry settlement, margin, rollover and simulation rules belong to their respective later portions.

**Comparative design references:** AlgoTest expiry and strike selection; QuantConnect contract filtering; Zerodha Kite master; NSE contract specifications.

## 5.5 — Instrument Groups and Research Universes

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** Distinguish manually selected reusable custom groups, historically applicable index-based universes, and Future rule-based dynamic universes. A group defines available instruments, not execution model or authorization to initiate execution.

**MVP v1:** Create named groups, select instruments, prevent duplicates, edit membership into a new revision, rename without changing group identity, duplicate into independent groups, delete without losing references required by saved results, reuse in supported workspaces. Each group has permanent identity; membership uses canonical IDs. Predefined NIFTY 50, NIFTY BANK and SENSEX constituent universes, subject to reliable authorized membership records. Use effective-dated historical membership and knowledge available at the applicable decision time, including changes during a historical test. Missing historical membership shall not be replaced by current constituents. Clearly distinguish present-day manually selected groups used for past research from historically reconstructed universes. Preserve group revisions, resolved membership, existing universe snapshots, provenance and research semantics. Edits do not change completed results or silently modify running activities. Membership changes do not themselves close positions or initiate orders.

**Execution models remain separate:** Independent per-instrument backtests, shared-capital portfolio tests, multi-instrument decision logic and separate signal/execution instruments are distinct concepts; detailed support is decided in Strategy Creation and Historical Backtesting. Group selection is not an approval of every execution model.

**Future:** NIFTY 100, NIFTY 500, other sectoral indices, all eligible F&O stocks, market-cap and liquidity universes, technical/fundamental screening, automated dynamic selection, universe comparison and scheduled custom rebalancing.

**Comparative design references:** QuantConnect static/dynamic and historical universes; TradingView reusable lists; NSE Indices constituent and reconstitution information. Historical membership data availability, rights and acquisition remain unverified.

## 5.6 — Signal Instruments and Execution Instruments

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** Three explicit roles: signal instrument supplies data and indicators for entry/exit signals; contract selection reference instrument supplies the reference price for rule-based derivative resolution; execution instrument is the contract/security used for simulated fills, orders, positions and P&L. Roles may coincide where appropriate. Preserve spot-based strike reference from 5.4.

**MVP v1 combinations:** Stock signal to same stock or corresponding stock futures/options; spot index signal to corresponding index futures/options; futures signal to same futures or related options; options signal to same options contract. No direct index execution. Detailed strategy and multi-leg execution models are separately designed. P&L uses execution instrument simulated fills, quantity and applicable costs, never underlying price movement as a proxy for derivative price movement.

**Data synchronization:** Validate signal, reference and execution data separately. Missing signal data does not produce unsupported new signals; missing execution data does not produce invented fills; missing reference price prevents new rule-based contract resolution. Chronologically synchronize different timestamps without look-ahead. Apply approved expiry/settlement rules. Preserve role configuration with strategy revisions; record signal instrument/timestamp, contract reference and resolved execution ID. Continue monitoring existing positions using their original contract identities. Changing a signal instrument does not silently modify an active strategy. Missing data does not automatically close positions or disable applicable protective exits; follow approved recovery and execution rules. Preserve existing single-instrument behaviour.

**Future:** Combined option premiums, synthetic futures, multiple independent signal instruments, unrelated cross-asset signals, advanced intermarket analysis/dependency networks, advanced multi-instrument processing and portfolio-level signal generation.

**Comparative design references:** AlgoTest underlying/futures/premium signals; QuantConnect derivative underlying and contract execution; TradingView cross-symbol data.

## 5.7 — Instrument Timeframe Selection

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** Common timeframe selector distinguishing visual chart timeframe, primary strategy timeframe, and execution data resolution. Chart changes never change a running strategy. Historical execution observations may be finer than strategy evaluation, provided data and alignment are compatible. Coarser or incompatible resolution must not be silently used in place of required finer data. Verified live market updates for paper trading are not unnecessarily limited by historical resolution.

**MVP v1:** Eight standard timeframes: 1, 3, 5, 10, 15, 30 minutes, 1 hour, 1 day. Single primary strategy timeframe, independently selected chart timeframe, finer compatible execution resolution, session-aware aggregation, completed-candle evaluation and timeframe validation/traceability. Aggregate compatible finer data to larger intervals with open = first open, high = maximum high, low = minimum low, close = last close, volume summed where applicable; open interest follows its own semantics. No artificial finer candles derived from coarser candles. Respect actual exchange session boundaries, trading dates, holidays and missing/incomplete data; daily is a trading-session interval, not a hardcoded count of minutes. Distinguish completed and forming candles; ordinary strategy signals use completed candles. Do not silently substitute unavailable intervals; prevent look-ahead; preserve settings with saved revisions and research results. Preserve historical, replay and walk-forward semantics. One-minute OHLC cannot determine intraminute price sequence; ambiguous fills follow the later approved execution model.

**Future:** 2-hour, 4-hour, weekly, monthly, custom, second-based, tick-based and non-time-based bars (including Renko/range), multi-timeframe strategy conditions, independently configured indicator timeframes, advanced synchronization, timeframe favourites and tick-level historical simulation.

**Comparative design references:** TradingView intervals; QuantConnect resolution/consolidation; Zerodha Kite historical candle intervals.

## 5.8 — Market Trading Sessions and Calendars

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** One authoritative historically aware calendar shared throughout the application, with exchange, segment and instrument-specific restrictions, time zones and effective-dated revisions. Do not assume weekdays are always trading days, weekends always closed, or a universal closing time.

**MVP v1:** Regular opening/closing times, exchange trading days and holidays, special and Muhurat sessions, early closures/delayed openings, historical calendars, contract-specific trading cutoffs and exchange time zones. Distinguish trading from settlement holidays. Identify pre-open, closing auction and post-market sessions separately; auction/post-market execution simulation deferred. Support regular continuous and verified special continuous sessions subject to data and execution rules. Identify interruptions and restrict affected simulated executions. Closed or unknown sessions do not authorize unsupported fills. Historical calendars reflect the historical period; strategies must not benefit from future knowledge of unexpected interruptions. Record calendar source, applicable effective dates and version used in research.

**Scheduling:** Fixed IST times, minutes after market opening or before market closing, trading-day selection and expiry-day-specific scheduling. Market-relative timing follows applicable sessions. Scheduled exits are not guaranteed fills; detailed scheduling controls are decided in Strategy Creation.

**Workspace use:** Dashboard market status; Market Data expected coverage; Charts candle boundaries; Strategies scheduling; Historical Backtesting historical dates/session boundaries; Forward Testing expected observations; Paper Trading execution eligibility; Portfolio closed-market vs missing-data valuations. Distinguish market closure from data interruption; do not treat expected non-trading periods as gaps or fabricate closed-session candles. Respect expiry/final trading cutoffs. Ending a session does not itself cancel orders or close positions; preserve positions and protective rules across sessions. Block unsupported execution if session eligibility cannot be established.

**Future:** International calendars, advanced auctions/post-market execution, cross-market scheduling/session analytics, settlement calendars, recurring event and economic-event schedules, advanced calendar automation. Calendar acquisition/update methods remain to be designed.

**Comparative design references:** NSE trading hours and calendars; Zerodha segment-specific timings; QuantConnect exchange calendars.

## 5.9 — Instrument Eligibility and Data Availability

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** Reusable activity-specific readiness checks separate configuration validity from execution readiness. Master catalogue membership is not proof of data availability. Permit preparing and saving configurations without ready execution data; required prerequisites must be satisfied before starting an activity.

**MVP v1 checks:** Canonical identity; lifecycle and applicable date; activity eligibility; historical coverage and warm-up periods; signal/reference/execution data separately; timeframe availability; contract specifications; market calendar; authorized provider access; required simulation capability. Dynamically selected contracts must be revalidated when resolved. Server-side validation before starting prevents bypass. Preserve accepted historical coverage and provider-binding semantics. Distinguish legitimate no-trade periods and holidays from missing required data. Existence of some records is not complete coverage.

**Availability presentation:** Available (verified for requested activity); Partially available (missing required information/data); Download required (not stored but verified obtainable from authorized source); Unavailable; Analysis only; Historical only; Unsupported (required functionality not implemented); Unknown (not verified). These labels describe applicable dimensions and must not conflate identity, eligibility or data access. Explain material failures and appropriate recovery: acquire authorized data in Market Data, select eligible contract, select compatible timeframe, configure authorized connection, verify specifications, modify unsupported configuration or retry unknown checks. Never silently change instrument, timeframe, contract or period. No invented prices, fills or substituted instruments. Record material failures. During execution, interruptions follow approved recovery rules, not automatic liquidation. Selection and validation never initiate trading.

**Activity scope:** Charts checks identity and chart data; Strategy Creation checks roles/configuration compatibility; Historical Backtesting checks historical eligibility, coverage, warm-up, specs and simulation; Forward Testing checks applicable eligibility and data/strategy needs; Paper Trading checks current execution eligibility, market data, specs and simulation.

**Future:** Advanced quality scoring, predictive availability, provider comparison, alternative suggestions, automated multi-provider gap recovery, readiness analytics, automated remediation and continuous quality monitoring. No new provider subscription or software dependency approved.

**Comparative design references:** QuantConnect instrument/data eligibility; Zerodha Kite historical derivative data limitations; NautilusTrader instrument/data validation.

## 5.10 — Instrument Selection Persistence and Reuse

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** Preserve instrument selection within existing strategy/research configurations and execution records; no separate instrument configuration management workspace for MVP v1. Restore saved intent without automatically initiating any activity.

**MVP v1:** Persist market/exchange, canonical instrument IDs, signal and execution instruments, contract reference, fixed/rule-based selections, expiry/strike rules, group identity/revision, strategy timeframe, execution resolution, applicable historical contract specifications and actual resolved execution identities. Save rule intent separately from actual resolved contracts. Restore fixed instruments exactly even if expired; never replace expired contracts silently. Preserve rule and resolve at applicable new selection time. Restore referenced group revision; use verified historical index membership. Reopen saved strategy, duplicate as independently editable, repeat historical run with original configuration and verified inputs, reuse compatible forward/paper selections with current readiness checks, display original completed-run instruments/specifications, reopen active session using actual server configuration/positions. Distinguish reproducing a run with original inputs from a new run with updated data/specifications.

**Revision and safety:** Material changes receive identifiable revisions via existing mechanisms where suitable. Completed results remain unchanged; edits do not silently modify active strategies. Keep historical references even when groups are deleted. Revalidate eligibility/data before new execution. Respect Save/Discard/Stay. Preserve research lineage, universe snapshots and execution records. Restoring a configuration never starts trading/testing.

**Future:** Independent templates, frequently/recently used instruments, favourites, sharing, personalized defaults, advanced configuration comparison and recommendations. Storage and revision implementation remain development decisions.

**Comparative design references:** QuantConnect saved configurations/results; NautilusTrader configuration-driven backtesting; TradingView reusable layouts/lists.

## 5.11 — Market and Instrument Selection Validation and Regression Testing

**Classification:** MVP v1 Partial. **Human approval:** 12 Dec 2026.

**Approved design:** Incorporate the following 51 minimum validation scenarios into normal development. Reuse suitable existing tests and controlled datasets; do not unnecessarily depend on live broker connections. No separate independent review, testing milestone or additional testing approval procedure introduced by this decision. These are design requirements, not completed tests.

### Minimum validation scenarios (51)

**Supported markets and asset classes (4)**

1. NSE and BSE instruments are correctly classified.
2. Approved equities, indices, futures and options are supported.
3. Future asset classes are not presented as available.
4. Indices cannot be used as directly executable instruments.

**Instrument identification and master catalogue (5)**

5. Identical symbols across exchanges have distinct identities.
6. Verified symbol changes preserve instrument identity.
7. Provider token changes do not change canonical identities.
8. Historical lot sizes and tick sizes are preserved.
9. Expired and delisted instruments remain historically identifiable.

**Instrument search and selection (5)**

10. Name, symbol and partial-text searches return correct results.
11. Exchange and asset-class filters operate correctly.
12. Derivative filters identify applicable contracts.
13. Single and multiple selection work as required.
14. Historical search and current execution eligibility remain distinct.

**Futures and options selection (6)**

15. Fixed contract selection preserves the exact contract.
16. Rule-based expiry selection uses historically applicable listings.
17. ATM, ITM and OTM strike selection operates correctly.
18. ATM tie-breaking follows the approved higher-strike rule.
19. Unavailable contracts are not silently substituted.
20. Changing ATM strikes does not modify existing positions.

**Instrument groups and research universes (5)**

21. Custom groups can be created, edited and reused.
22. Duplicate instrument membership is prevented.
23. Historical index membership uses applicable effective dates and available knowledge.
24. Missing historical membership is not replaced with current membership.
25. Group edits preserve existing research and running activities.

**Signal and execution instruments (5)**

26. Same-instrument and separate-instrument configurations work correctly.
27. Contract reference instruments are identified separately.
28. Simulated execution prices and P&L use the execution instrument.
29. Missing required data does not generate unsupported signals or fills.
30. Chronological processing prevents use of future information.

**Timeframe selection (5)**

31. All eight approved timeframe choices are supported.
32. Chart timeframe changes do not affect running strategies.
33. Compatible candle aggregation produces correct OHLCV values.
34. Incomplete candles are distinguished from completed candles.
35. Unsupported resolutions cannot generate fabricated finer-resolution candles.

**Market sessions and calendars (5)**

36. Exchange holidays and regular sessions are correctly identified.
37. Special sessions and modified trading hours are respected.
38. Historical calendars and contract cutoffs are applied correctly.
39. Market-relative strategy schedules adapt to applicable sessions.
40. Closed-market periods are distinguished from data gaps.

**Instrument eligibility and data availability (5)**

41. Required historical coverage and warm-up periods are validated.
42. Signal, reference and execution data are checked independently.
43. Unsupported instruments and execution models are blocked.
44. Dynamically selected contracts are revalidated when resolved.
45. Server-side validation prevents bypassing execution prerequisites.

**Persistence and regression (6)**

46. Saved instrument configurations restore accurately.
47. Fixed expired contracts are not automatically replaced.
48. Saved rules resolve contracts at the appropriate new selection time.
49. Completed research results preserve original configurations and inputs.
50. Existing backtesting, replay and walk-forward semantics remain intact.
51. Instrument selection never initiates an execution or submits actual orders.

**MVP v1 testing approach:** Unit tests (identity, contract resolution, timeframe calculations, calendar rules); integration tests (catalogue, provider bindings, historical coverage and eligibility); browser tests (search, filters, selection, restoration); historical reproducibility tests (identical inputs resolve consistently); negative tests (missing data, expired contracts, ambiguity, unsupported configuration); normal regression. Critical accuracy includes prevention of survivorship bias and look-ahead bias, and execution-instrument-specific P&L accounting. Use identical historical inputs for reproduction; verify authoritative results rather than only matching displayed figures.

**Future:** Comprehensive global instrument coverage tests, advanced data quality/performance benchmarking, large-scale universe stress tests, continuous instrument monitoring and advanced automated QA infrastructure. Exact test implementation/organization remains a development decision.

**Comparative design references:** QuantConnect/LEAN identity and chronological processing; Playwright user-visible test behaviour.

### Existing implementation comparison (read-only repository inspection)

Repository: `kanasu-01/kanasu-trading-system`; branch: `m9-v1-research-platform`; inspected HEAD: `7b33c7b1e618ae01b2d7c7d52d0108c44debe88a`; tree: `862601cc6954efe8a4bad0f767ed97af5e3372da`; existing canonical design blob: `8b874b943a4d8fe2132e574cedbab556151ad718`. Inspection on 12 Dec 2026. Findings are static source observations, not runtime certification.

| Decision | Observed existing foundation | Gap / development implication |
|---|---|---|
| 5.1 | `api/application_catalog.py` exposes NSE, RELIANCE, SMA crossover, 5m/15m, Asia/Kolkata. | Extend verified exchange/segment/instrument coverage; current catalogue is not proof of BSE or derivative support. |
| 5.2 | `core/entities/instrument.py` immutable canonical instrument fields include ID, symbol, exchange, segment, tick/lot sizes, effective bounds; `core/market_data/instrument_registry.py` resolves symbol/exchange at date and rejects ambiguity; `provider_instrument_binding.py` resolves effective-dated provider coverage, detects gaps/overlaps. | Reuse existing identity semantics; add required production master metadata and authoritative provenance; do not rely on defaults for unverified contract specifications. |
| 5.3 | `frontend/src/pages/BacktestPage.tsx` and `PaperTradingPage.tsx` use basic configuration-fed Select controls. | Reusable search/filter/eligibility interface and canonical ID selection required; current symbol-only API constraints need compatible extension. |
| 5.4 | Canonical registry and provider bindings support temporal resolution. Current API choices are restricted to RELIANCE. | Full fixed/rule-based derivative contract and historical strike/expiry resolver not established by inspected source. |
| 5.5 | `core/research/models/universe.py` has immutable definitions, snapshots, quality, as-of, effective ranges and provenance; `core/research/sqlite_research_catalog_store.py` has research revision/population and artifact persistence. | Reuse accepted universe semantics; custom group UI, revision management, and reliable historical constituent ingestion require development. |
| 5.6 | `api/models/backtest_models.py` uses symbol/timeframe; `api/models/paper_trading_models.py` start request uses symbol/strategy; `core/runtime/paper_candle_processor.py` uses dataset-context symbol and completed/live observations. | Explicit separate roles, chronological synchronization and execution-specific data paths require extension; preserve current single-instrument behaviour. |
| 5.7 | API catalogue exposes 5m/15m; `core/entities/timeframe.py` has daily/weekly enum; `core/market_data/live_candle_builder.py` and `completed_candle_delivery.py` provide session-scoped completed candles and duplicate/conflict/order checks. | Consolidate compatible timeframe definitions; implement approved eight choices, role separation, session-aware aggregation and validate supported data resolutions; do not infer all eight are supported end-to-end. |
| 5.8 | Session-scoped live candle processing and time-aware historical intervals. | Complete authoritative historical exchange/segment calendars and scheduling are not established by inspected source. |
| 5.9 | `core/market_data/historical_coverage.py` half-open time ranges and missing-range calculation; registry/provider binding checks; API request validators. | Extend to consolidated readiness across roles, lifecycle, warm-up, session calendar, data authorization and simulation model; preserve existing validation semantics. |
| 5.10 | `core/research/models/research_catalog.py` experiment specs/artifacts/run attempts; `sqlite_research_catalog_store.py` persists artifact, dataset reference and revision identities. | Reuse these mechanisms where suitable; saved role/rule/contract configuration integration and restoration still required. |
| 5.11 | Existing `tests/entities/test_instrument.py`, `tests/market_data/test_instrument_registry.py`, `test_provider_instrument_binding.py`, `test_historical_coverage.py`, `test_live_candle_builder.py`, `test_live_candle_delivery.py`, `tests/research/test_universe.py`, research catalogue tests, API backtest/paper tests, frontend Vitest tests. | Reuse existing coverage; implement/run approved scenarios not already satisfied. No tests were executed in this design comparison. |

No new framework, provider, paid data service or technical implementation selected. Actual authorized historical derivatives coverage, exchange calendars, constituent records and simulation support remain material prerequisites; no assertion that any provider supplies complete data. Persistent Project control documents could not be retrieved at commencement of Portion 5; the canonical design and live Global SOP registry were consulted. Global SOP registry blob: `606ebadeeb9c296662491c26a204608bfa9efb6a`. Separate explicit human approval required for staging, commit and push. No earlier portion may be rewritten as part of this append.

### Portion 5 completion status

11 approved decisions, all MVP v1 Partial; 51 minimum validation scenarios. Design approval complete; publication and implementation separate. After verified append-only publication, cumulative design will comprise 5 of 20 portions and 75 approved decisions (4 MVP v1, 66 MVP v1 Partial, 5 Future). Earlier canonical text shall be preserved byte-for-byte. Next design portion: Market Data Acquisition and Management.

# Portion 6 — Market Data Acquisition and Management

## Purpose and boundaries

Provide a common, authorized, reliable market data foundation for the single-owner Kanasu research platform. Acquisition, live distribution, storage, aggregation, validation, reference data maintenance and recovery support the approved workspaces without initiating strategy execution. Preserve earlier approved decisions, especially Portion 5 canonical identities, effective-dated provider bindings, historical universe snapshots, calendars, activity readiness, and research reproducibility. No actual market order submission. Reuse existing implementation and extend incrementally; no unnecessary paid services or separate infrastructure. All twelve decisions below are approved as MVP v1 Partial. Future does not imply a committed future version. Examples and conceptual interface previews in the design discussion were illustrative, not verified data or implemented functionality.

## 6.1 — Market Data Sources and Acquisition Architecture

**Classification: MVP v1 Partial.**

**Approved design:** Centralized, provider-independent acquisition, validation, standardization, historical storage, live distribution and common access for all workspaces. Existing Angel One integration is the initial connected provider. Reuse authorized historical API retrieval, live market data, historical CSV imports, previously stored datasets and authorized exchange reference files. No separate provider connection per workspace. The functional responsibilities do not require separate microservices or servers. Historical research using complete authorized stored data remains possible without broker authentication or connectivity. Current forward testing, paper trading, charts, monitoring and valuation require appropriate current data; historical observations must never masquerade as live observations. Historical indicator warm-up may use compatible stored data.

**MVP v1:** Keep permanent Kanasu identities independent of provider tokens; retain source and acquisition provenance; use stored verified data when suitable; keep credentials server-side and respect provider authentication, licensing, retention and request limits. Do not silently combine conflicting datasets or automatically substitute a different provider. Verify actual provider coverage, rights and field conventions. Preserve expired derivative identities, mappings and obtainable historical data while available; support authorized external historical datasets. Do not assume complete expired contract coverage. Evaluate additional providers only when a demonstrated requirement justifies them; require separate approval for new paid subscriptions or provider integrations.

**Future:** Zerodha/Dhan and other additional broker integrations, dedicated commercial historical providers unless separately approved, international providers, simultaneous multi-provider acquisition, automatic failover, advanced reconciliation and distributed data infrastructure.

**Comparative references considered:** QuantConnect data-provider and dataset model; Angel One SmartAPI historical and live APIs; Zerodha Kite Connect historical limitations; NSE Data & Analytics exchange datasets. These references establish design patterns, not verified entitlement or coverage for Kanasu.

## 6.2 — Historical Market Data Acquisition

**Classification: MVP v1 Partial.**

**Approved design:** Independent browser-based historical acquisition in Market Data. Select authorized provider, one or multiple canonical instruments or saved groups, date range and required timeframe. Historical derivative acquisition is subject to verified contract identity, provider availability and rights. Check existing coverage first, reuse valid compatible stored data, and request only missing intervals. A fully covered compatible request requires no additional download. Retain existing source-policy and binding-aware retrieval semantics.

**MVP v1:** Manual acquisition; requirement-driven acquisition offered from a research configuration; incremental extension; gap recovery; resume interrupted downloads from verified stored intervals; explicitly authorized refresh for corrections. Preserve selections and never automatically initiate a backtest after acquisition. Apply the approved two-primary-resolution policy (6.3 and 6.7); prefer derived compatible timeframes instead of redundant downloads, and retain genuine coarser data where granular data is unavailable. Check date range, applicable market sessions, lifecycle, timeframe, source, coverage, quality and storage capacity. Do not assume that some records or a successful response prove complete coverage.

Provide start, progress, pause, resume, cancel, retry failed intervals and completed acquisition history. Show real verified work units and per-instrument status, distinguish queued/running/paused/interrupted/failed/cancelled/completed as applicable, and avoid invented percentages or completion claims. Preserve successfully validated data after cancellation or interruption. Server-side acquisition continues independently of navigation, browser closure and owner logout, subject to provider access and server availability. Pause/cancel shall control further acquisition without discarding validated work; recover without duplicate requests.

Automatically segment large requests according to verified provider-specific maximum request periods, interval mapping and quotas. Use controlled retries/backoff, handle auth failures, prevent duplicate requests, validate incomplete responses and mark coverage only on evidence. Preserve source provenance and canonical identity. No silent overwrite of conflicts or fabricated data for gaps. Respect licensing and storage capacity. Historical collection is independent of execution.

**Future:** Advanced scheduled downloads beyond simple daily collection approved in 6.3, configurable parallel downloads, advanced prioritization, intelligent prefetching, distributed acquisition, multi-provider gap recovery and advanced acquisition analytics/automation.

**Comparative references considered:** QuantConnect dataset downloads and updates; NautilusTrader catalogue and missing-interval retrieval; Angel One historical request limits.

## 6.3 — Automatic Daily Market Data Collection

**Classification: MVP v1 Partial.**

**Approved design, including subsequent owner refinement:** Independently download and store **one-minute and daily** candles as the two preferred primary historical datasets. Automatic daily collection uses both resolutions wherever supported, authorized and applicable to configured instruments. The earlier one-minute-only default is refined by the later explicit approval of both datasets. The owner can select coarser collection where needed to manage coverage, storage and request limits; never manufacture finer data. A preference for both resolutions is not a claim that either is available for every instrument.

Collection is explicitly enabled/configured by the owner and can be modified, suspended or disabled. Select individual stocks, market indices (NIFTY 50, NIFTY BANK, SENSEX where available), saved custom groups, approved index-based universes, selected futures/options and bounded contract collection rules. An instrument master refresh downloads instrument metadata and does not enroll instruments in candle collection. Automatically acquire candles only for the owner's configured and authorized collection scope. Preserve applicable group revisions, historical membership and canonical identities. Rule-based derivatives collection specifies underlying, expiry selection, actual listed strike ranges around ATM and required option types. Apply historically applicable listings and strike ladders rather than hardcoded increments. Estimate and bound actual collection workload. Intraday ATM movement can require additional contracts; closing-ATM coverage alone does not establish intraday research coverage. Preserve applicable contract metadata and mappings before expiry.

**MVP v1 scheduling:** Primary server-side collection normally starts 30 minutes after applicable market close, configurable and subject to verified data publication/availability. Respect holidays, special sessions and actual session close, rather than hardcoding 15:30. Earlier or intraday acquisition may be necessary if expiry-related provider access disappears before the usual download. Manual collection is available at permitted times. Perform a pre-market catch-up check before the next applicable trading session and a first-application-opening freshness/recovery check as fallback, when collection/recovery is authorized. Do not depend on opening the application for normal collection; do not unnecessarily block the entire application during fallback recovery. On server restart or reconnection identify missed intervals and recover obtainable data. Avoid overlapping duplicate jobs or redundant requests. Disable new automatic collection when disabled; report unavailable access, capacity or unresolvable gaps. Respect authorized provider authentication, request limits, licensing and retention.

Maintain actual collection status/history, failures and unresolved gaps; preserve successfully validated intervals. Collection and recovery continue independently of browser closure/logout if server and provider are operational. No automatic backtest or simulated order. Daily source data and intraday-derived daily data remain separate (6.7).

**Future:** Advanced per-instrument schedules, exchange-wide and comprehensive option-chain collection, full tick archives, automatic discovery, intelligent prioritization, distributed workers, multi-provider recovery and advanced collection analytics.

**Comparative references considered:** QuantConnect daily updates; NautilusTrader missing-interval acquisition; Angel One historical API; Zerodha expired-derivative availability limitations. Exact schedule and primary resolution policy are Kanasu owner decisions, not universal market standards.

## 6.4 — Live Market Data Acquisition and Distribution

**Classification: MVP v1 Partial.**

**Approved design:** Common server-side live data service using existing authorized Angel One WebSocket facilities. Share compatible subscriptions across Dashboard, charts, forward tests, paper strategies and portfolio/position valuation. Manage independent consumer lifecycles; release compatible subscriptions only when no active consumer needs them. Respect verified provider capacity, heartbeat and connection limits; report capacity conflicts rather than silently drop required data. No separate server, external message broker or microservice requirement.

**MVP v1 fields:** Last traded price/index value, exchange timestamp and Kanasu receipt timestamp, available OHLC and previous-session close, trading volume, derivative OI where available, best bid/ask prices and quantities where supported/required. Mark missing values unavailable, not fabricated or zero. Validate source, identity, timestamps and market data semantics. Distinguish live observations, currently forming candles and completed candles. Completed candles may drive approved candle-based signal evaluation; intrabar observations may drive authorized valuation/protective simulated exits under the appropriate execution rules. Keep signal evaluation distinct from execution. Historical warm-up when necessary; session-aware generation and completed-candle delivery; preserve accepted reconnect and reconciliation safeguards.

Independently monitor authentication, connection, exchange status, subscription success, instrument freshness and delayed/stale data. Connection alone is not proof of current valid prices for each instrument. Display actual receiving/closed/stale/disconnected/authentication-required/recovering/unknown states as appropriate. Retain last verified values with original timestamps and clear non-current status. Controlled reconnect, authorized reauthentication, resubscription, deduplication, chronological validation, and historical gap reconciliation where obtainable. Recover strategy state without inventing retrospective simulated trades; prevent unsupported fills and preserve open simulated positions. Subscription failures should not unnecessarily disrupt unaffected consumers. No silent use of stored prices as live observations. Server activities independent of browser closure/logout.

Retain latest verified observations for active consumers, completed candles for configured collection instruments where rights permit, required execution/research evidence, and connection/interruption records. Locally generated candles retain source and must not silently replace provider historical candles. No actual market orders.

**Future:** Simultaneous multiple providers, automatic failover, complete order book/depth archives and reconstruction, high-frequency microstructure analytics, tick-based strategy configurations, distributed streaming, advanced latency analytics, comprehensive raw tick archives and advanced feed dashboards.

**Comparative references considered:** Angel One streaming API, NautilusTrader common data engine and subscription lifecycle, QuantConnect live data and warm-up.

## 6.5 — Historical Market Data Import and Export

**Classification: MVP v1 Partial.**

**Approved revised design:** CSV is the standard external exchange format, not the mandated internal storage format. Browser-based single/multiple CSV imports, standard downloadable CSV template, basic external column mapping, preview/validation, import history and errors, permitted CSV export and compatible reimport. Both primary datasets and genuine coarser-resolution data may be imported. Convert validated data to standardized internal storage per 6.6, retaining identity and provenance. JSON provider responses are an acquisition mechanism, not an additional approved user-import format.

**MVP v1 data requirements:** Complete unambiguous timestamp, open/high/low/close; volume where applicable to intended research; optional available OI; instrument identity from file or confirmed import configuration; timeframe; explicitly specified or reliably established timezone; original source; price adjustment basis; candle opening/closing timestamp convention. No ambiguous dates, fabricated missing values or guessed identities. For derivatives require exact exchange/segment, underlying, expiry and options strike/Call-Put; verify historical lot/tick specifications before execution. Imported prices alone do not establish execution readiness.

Workflow: select authorized files, resolve instrument identities (including expired contracts), map columns and configure source/timeframe/timezone/timestamp convention/adjustment basis, preview and server-validate, identify valid/duplicate/conflicting/rejected records and coverage, review summary, explicitly confirm import, store validated records with provenance, then update catalogue and revalidate eligibility. Upload alone does not make data research-eligible. Report partial imports and rejected records accurately. Enforce safe file handling and reasonable upload limits. Identical same-source duplicates may be skipped with provenance; new compatible records validated and stored; conflicting same-timestamp records require verified resolution; retain different-source identity. Reject incorrect identity, malformed price relationships and missing required fields; clarify uncertain timezone. No silent overwrite; corrections authorized and versioned as necessary; preserve completed results and lineage.

Export permitted data by instrument, source/dataset, timeframe and date range, with essential identification/provenance and coverage/adjustment metadata sufficient for interpretation and compatible reimport; optional supplementary metadata report. Disable restricted exports with explanation. Reuse existing CSV loader and exporter where suitable. Never start a strategy merely on import/export.

**Future:** Direct Excel, JSON and Parquet user-file imports/exports unless separately approved, automatic vendor recognition, advanced bulk transformation, external file synchronization and multi-provider reconciliation.

**Comparative references considered:** NautilusTrader CSV-to-Parquet catalogue, QuantConnect LEAN external data, TradingView CSV export.

## 6.6 — Historical Market Data Storage and Management

**Classification: MVP v1 Partial.**

**Approved design:** Parquet is preferred long-term historical storage **subject to successful performance and migration evaluation**. Retain SQLite for operational/transactional records; evaluate DuckDB or another suitable embedded analytical query mechanism if justified. Do not require a separate database server or new paid infrastructure. Existing SQLite candle storage remains functional until a validated transition; retain it if the benefit does not justify complexity. CSV remains external exchange format. No installation or dependency selection is mandated before evaluation.

**MVP v1:** Persist independently identified original validated one-minute and daily candles, genuine coarser data, historical derivatives, and separately identified official closing/settlement data where required. Catalogue includes instrument identities, contract history, provider mappings, data coverage, provenance, acquisition/import history and dataset revisions in appropriate operational storage. Preserve existing strategy/research records. Derived data cache is regenerable and distinct from primary data. Logical organization by permanent identity, source, resolution and historical period; choose actual partitions/file sizes by testing; avoid excessive small files. Appropriate consolidation must preserve data identity and research inputs. Long-term retention subject to rights and capacity.

Maintain common storage-independent access for all workspaces. Ensure interrupted/incomplete writes do not become eligible, catalogue and historical data remain consistent, corrections create identifiable revisions, and no silent overwriting or competing sources of truth. Each research activity retains authoritative dataset references; protect referenced data from normal deletion. Cache clearing never deletes primary data. Backup includes the matching catalogue and datasets (6.11).

Provide storage usage/capacity, instrument/timeframe breakdown where measurable, historical coverage, warnings, safe derived-cache clearing, confirmed unreferenced-data deletion, backup and restoration. Show actual server-side figures, not estimates presented as fact. Storage estimates from discussion were illustrative, not benchmarks.

Transition: preserve existing SQLite retrieval, introduce storage-independent access where needed, benchmark representative datasets against existing SQLite (storage, retrieval, aggregation and backtesting), verify equivalent precision, coverage, source identity and research results, and adopt Parquet only if evaluation succeeds. Preserve migration recovery and avoid unvalidated switching. No separate operational and historical stores with inconsistent authoritative references.

**Future:** Distributed storage/analytics, enterprise database infrastructure, comprehensive tick archives, automatic tiering/archival and advanced storage/cache analytics.

**Comparative references considered:** NautilusTrader Parquet catalogue; Apache Parquet columnar compression; DuckDB analytical Parquet queries; SQLite transactional storage.

## 6.7 — Market Data Aggregation and Timeframe Generation

**Classification: MVP v1 Partial.**

**Approved design:** Two independent primary resolutions: acquire and store one-minute and daily data. Derive 3m, 5m, 10m, 15m, 30m and 1h from verified compatible one-minute data when available. Weekly, monthly, quarterly, half-yearly and yearly generation from compatible daily data is Future, consistent with Portion 5. Preserve genuine provider-supplied coarser-resolution data when granular history is unavailable. Never generate finer data from coarser candles. One-minute OHLCV cannot reproduce intraminute trade sequence.

**MVP v1 aggregation:** Open = first applicable valid opening price; high = maximum; low = minimum; close = last applicable valid close; volume = sum of compatible interval volumes; OI = last applicable verified observation (not sum); timestamp follows consistent interval start/end convention. Missing volume/OI not treated as zero. Use one common deterministic mechanism across historical charts/backtesting and live forward/paper processing, maintaining compatible historical/live boundaries. Align intraday buckets to applicable session opening and boundaries, not arbitrary clock hours. Short final session candle is complete for its actual interval if coverage is verified; distinguish from forming or incomplete candles. For illustration, 375-minute session yields six full one-hour candles and one 15-minute final candle; actual sessions follow approved calendars. Do not cross inappropriate session breaks or fabricate candles. Distinguish legitimate no-trade periods, holidays, halts, missing observations and forming candles; incomplete underlying coverage cannot silently create apparently complete derived data. Release completed candles only at applicable completion and availability times; no look-ahead. Preserve existing replay and WFA semantics.

Generate on demand and cache frequently used derivations where beneficial. Reuse valid cached outputs for identical inputs; extend affected caches on new data; regenerate affected caches when source revision changes; new identifiable derived version when rules change; safely clear unused regenerable caches. Preserve base identity/revision, applicable calendar and aggregation rules for reproducibility. No mutation of primary data or completed research inputs. Never mix incompatible instruments, contracts or adjustment bases.

Independently acquired daily candles remain primary; compare applicable intraday-derived daily data for reconciliation but do not silently overwrite either. Final traded close and provider daily close may differ due to methodology, adjustments or data gaps. Official exchange closing/settlement records separately identifiable where required; broker daily candles not automatically authoritative exchange values. Investigate differences and maintain provenance.

**Future:** Weekly through yearly generation, custom timeframes, Renko/range/volume/tick bars, tick/second historical archives, automated multi-provider reconciliation and advanced aggregation/cache analytics.

**Comparative references considered:** QuantConnect consolidators and calendar-aware aggregation; NautilusTrader internal/external bars; Databento OHLCV and official statistics.

## 6.8 — Market Data Quality, Validation and Correction

**Classification: MVP v1 Partial.**

**Approved design:** Common deterministic validation across provider retrieval, CSV imports, live feeds and derived candles. Validate canonical instrument/provider mapping, dates/timezone/timestamp convention and candle boundaries, finite valid prices and OHLC relationships, non-negative applicable volume and available OI, duplicates, historical coverage, historical trading sessions, applicable contract specifications, adjustment basis, source and dataset revision. Structural validity alone does not establish activity readiness. Verify provider conventions before interpreting absent candles; distinguish verified no-trade intervals, market closures/halts and genuinely missing data. No fabricated prices or volume; a previous price carried forward for display is not evidence of an executable trade.

**MVP v1:** Preserve raw traded-price data and separately identify adjusted datasets. Preserve essential verified split/bonus/dividend information where authorized and applicable historically adjusted derivative specifications. Flag unknown adjustment basis and restrict incompatible use; do not mix raw and adjusted data or treat adjusted prices as actual executable prices. Large price movements may be genuine or due to corporate actions; flag for verification rather than automatically deleting. Comprehensive automatic corporate-action adjustment and portfolio accounting are not approved by this decision.

Deterministic operations: skip identical duplicates; recover missing obtainable intervals when authorized; standardize known timezone conventions; reject malformed records and report reasons. Conflicting records require verified resolution; keep source distinctions, preserve original and corrected values, source, reason, correction timestamp and identifiable dataset revision. No silent overwrite. Completed backtests retain original input references and results; new runs may use validated corrected revisions. Preserve prior versions needed for reproducibility subject to data rights. Unrecoverable gaps remain explicit. Revalidate affected derived data and readiness after correction.

Status semantics: validated means eligible for further activity-specific checks; partially validated permits only verified compatible portions; incomplete blocks activities requiring missing intervals; unresolved conflicts restrict affected data; invalid is ineligible; unverified requires validation; superseded versions preserved for historical reproducibility where applicable. Do not silently skip material gaps or pretend a partial dataset is complete. Data quality interface shows actual identity, timestamp/OHLC checks, coverage, duplicate/conflict findings, corporate action checks and provenance with specific failure reasons and recovery guidance.

**Future:** Advanced statistical/ML anomaly detection, automated multi-provider reconciliation, quality scoring/prediction, comprehensive corporate action adjustment engine, advanced automated corrections and institutional quality dashboards.

**Comparative references considered:** QuantConnect raw/adjusted data and corporate actions; Databento trade/no-trade conventions and corrections; NautilusTrader catalogue integrity and timestamp precision.

## 6.9 — Market Data Catalogue and Management Workspace

**Classification: MVP v1 Partial.**

**Approved design:** One protected browser-based Market Data workspace, with six integrated sections (not six additional primary navigation destinations): Indian Markets, Historical Data, Acquisition, Automatic Collection, Live Data and Storage. Indian Markets monitors supported indices/instruments; Historical Data inspects datasets and coverage; Acquisition manages downloads, imports, exports and recovery; Automatic Collection configures daily collection and history; Live Data displays connection/subscription/freshness status; Storage manages capacity, backups and cache. No terminal commands or direct storage-file manipulation required for ordinary supported activities.

Market Data presents instrument catalogue status, current and dated browsing, and a link to Control Panel → Instrument Master for Angel One maintenance. The verified historical reference and legacy workflow remains available in Historical Data.

**MVP v1:** Single authoritative catalogue shared by all workspaces. Display instrument name/exchange, permanent ID, lifecycle, source, stored resolution, earliest/latest available dates, missing coverage, record count, last successful acquisition, validation status, dataset revision, adjustment basis and storage consumed where reliably measurable. Distinguish primary independent, derived and genuine coarser datasets; distinguish stored coverage from verified provider-downloadable coverage. Search/sort/filter by instrument, exchange, asset class, timeframe, source, validation/coverage status; expired instruments discoverable. Actual authoritative server-side information only, with unknown where unverifiable.

Provide coverage visualization with period summaries (e.g. monthly) and inspectable specific missing dates/intervals. Complete/partial/missing/not-assessed labels based on required trading intervals, not simply record existence. Holidays, pre-listing/post-expiry periods and verified non-trading intervals are not gaps. Dataset detail, candle preview, historical chart where available, missing-data download, selected refresh, validation, acquisition and correction history, automatic collection configuration, permitted exports and explicitly confirmed deletion of unreferenced data. Protect datasets referenced by research; respect rights. No bulk/manual arbitrary price editing; corrections follow 6.8.

Integrate activity readiness with Market Data: when a backtest or other configuration identifies missing requirements, offer navigation with relevant contracts, dates and timeframes prepopulated; acquire after authorization; return to preserved configuration and revalidate without starting execution. Preserve unsaved-change safeguards, do not lose existing configuration, and keep server acquisitions independent of browser navigation. No backtest or simulated order triggered by browsing/managing data. Reuse existing mechanisms and common interface requirements from earlier portions.

**Future:** Customizable layouts, advanced discovery/comparison, quality analytics, intelligent acquisition recommendations, advanced scheduling dashboards, institutional feed analytics, bulk manual candle editing and distributed storage management.

**Comparative references considered:** NinjaTrader Historical Data Manager; NautilusTrader catalogue queries; QuantConnect datasets and licensing.

## 6.10 — Instrument Master and Market Reference Data Maintenance

**Classification: MVP v1 Partial.**

**Approved design:** Maintain one historically versioned reference catalogue extending the Portion 5 canonical instrument registry; no competing identities. Prefer authorized exchange records for listings, names/symbols, lifecycle, derivative listings/expiry/strikes, lot/tick specifications, calendars and official closing/settlement values; Angel One master for provider mappings; official index providers or verified authorized historical datasets for membership; official exchange/issuer announcements for essential corporate actions. Respect availability and usage rights.

**MVP v1 recommended update frequencies:** Angel One master before each trading session; newly listed derivatives daily and when necessary; contract specifications daily checks and notified changes; corporate actions daily where authorized sources support; calendars at initial acquisition and published revisions; index membership on published changes and periodic verification; official closing/settlement records after publication. Server-side updates independent of browser opening/closing. First application opening checks stale/missing reference records and initiates authorized recovery where configured. Support authorized manual imports if automation unavailable. Show source status, actual last update, verification and missing coverage, failure reasons and items requiring attention.

Control Panel → Instrument Master hosts Angel One reference maintenance. For its initial delivery, download the Angel One master before each applicable NSE session when the owner enables automation. Validate and apply incremental changes for current NSE cash equities, preserve canonical Kanasu identities and dated provider mappings, and retain earlier verified revisions. Market Data displays status and links to the controls. Current snapshots do not establish historical listings, prior specifications or delistings.

Retain historical revisions, effective intervals, publication dates/knowledge timing where available, acquisition timestamps and provenance. Verify units/scaling for provider strike and tick sizes. Detect ambiguous/conflicting identities and bindings; do not replace valid catalogue with incomplete master downloads. Distinguish failed updates from confirmed no changes. Never infer historical specifications from current values. Apply historically applicable lot/tick size; preserve old values rather than overwrite. An expired contract retains identity, historical token binding, underlying/expiry/strike/type, specifications and authorized one-minute/daily datasets; mark current ineligibility and assess historical eligibility independently. Disappearance from latest master alone is not evidence of expiry/delisting and never triggers deletion. Preserve existing effective-dated provider-binding semantics.

Maintain approved NIFTY 50, NIFTY BANK and SENSEX membership history and universe snapshots. Resolve effective-dated membership using information available at historical decision time. Collecting today's constituents prospectively does not reconstruct earlier history; acquire earlier authorized verified records separately. Do not substitute current membership or claim unsupported point-in-time accuracy. Restrict affected executions when required reference data cannot be verified; preserve other available functionality.

**Future:** Comprehensive global security master and universe coverage, multi-provider reconciliation, corporate relationship mapping, cross-market calendars, comprehensive corporate-action automation and institutional reference infrastructure/analytics.

**Comparative references considered:** QuantConnect security master datasets; Angel One instrument master; NSE reference and market records.

## 6.11 — Market Data Retention, Backup and Recovery

**Classification: MVP v1 Partial.**

**Approved design with explicit simplified backup refinement:** Maintain one primary historical archive and one independent, incrementally updated complete logical backup archive. Initial backup copies the complete authorized dataset; subsequent daily updates copy only newly acquired or legitimately changed data. **Do not create a new duplicate copy of the entire historical archive every day.** Preserve necessary recoverable older versions to protect against accidental deletion and corruption; a simple destructive mirror is not sufficient. Small consistent operational database snapshots may be retained separately. Independent destination and correction-history retention period remain to be decided. No paid backup service or extra infrastructure authorized by this decision. Protect data according to licensing, authorized retention, capacity and approved retention policies; if independent backup is not configured/authorized, clearly report that limitation rather than claim full protection.

**MVP v1 retention:** Long-term one-minute/daily historical and expired derivative data, historical instrument specifications/mappings, membership, calendars and research-referenced revisions, subject to rights. No automatic deletion of primary data solely due to age or inactivity. Derived caches regenerable; safely remove temporary files after successful processing; retain essential failure evidence for rejected data. No permanent raw tick archive in MVP v1. Backup includes consistent matching historical data, operational catalogue, revision/provenance records and necessary research references. Daily backup after successful collection and daily consistent operational catalogue backup; manual backup, pre-upgrade and pre-migration backup where storage affected. Update independent archive daily when configured/available (superseding the earlier suggested weekly independent copy cadence); report failed/overdue updates. Monthly restoration verification recommended, configurable. Avoid duplicating unchanged historical files in backups; preserve required older revisions and recovery consistency. Same-server recovery aids/snapshots, if used, do not substitute for independent copy and do not require a second full historical backup archive. Use database-native consistent backup where suitable, checksums/manifests and protected access/encryption where appropriate. Do not store licensed datasets or broker credentials in source GitHub as backups. Never mark unsuccessful or unverified backups as successful.

**MVP v1 controls:** Show actual backup status, last successful update, protected scope, independent backup availability, integrity verification, restoration-test timestamp and backup history/failures; manual backup and authorized restore, storage warnings. Clear unused derived cache safely; automatically remove safe temporary files; explicit confirmation before deleting unreferenced historical or expired contract data; block normal deletion of research-referenced or running-activity inputs; identify affected instruments/periods/dependencies before deletion. Apply approved backup retention, not blind propagation of deletions/corruption. Bulk deletion requires explicit confirmation and recovery safeguards, and must not bypass protected dependencies. Mandatory licensing-related deletion handled explicitly and disclose loss of reproducibility. No unspecified retention period is approved.

Recovery: detect corruption/missing files/catalogue inconsistency, prevent affected use, preserve recoverable information, select verified recovery point, restore matching files/catalogue/revisions and validate coverage/integrity, retrieve subsequent missing intervals where authorized, and revalidate affected readiness. Replacing operational data requires explicit user authorization. Test restoration without overwriting active production data. Restoration never automatically starts simulated trading. One logical backup can contain retained versions and metadata, so physical space need not equal precisely one current archive; no exact backup cost/capacity guarantee.

**Future:** Automated cold-storage tiering, continuous disaster recovery, geographic replication, automated infrastructure failover, enterprise orchestration, advanced retention automation and disaster recovery analytics.

**Comparative references considered:** NautilusTrader persistent catalogues; SQLite Online Backup API; Render persistent disk recovery guidance; CISA independent backup/restoration guidance. Backup frequency and single incremental archive are owner-approved Kanasu choices rather than universal standards.

## 6.12 — Market Data Validation and Regression Testing

**Classification: MVP v1 Partial.**

**Approved design:** Incorporate the following 66 minimum validation scenarios (11 categories, six each) into ordinary development. Reuse existing tests where they satisfy the approved requirements. No additional independent review, separate testing milestone or extra approval procedure. The scenarios are requirements, not executed test results.

### 6.12.1 Data sources and historical acquisition

1. Authorized provider data is acquired correctly.
2. Existing verified data is reused.
3. Only missing intervals are downloaded.
4. Provider request limits are respected.
5. Interrupted acquisition resumes without duplication.
6. One-minute and daily datasets are acquired independently.

### 6.12.2 Automatic daily collection

1. Collection begins according to the applicable market calendar.
2. Both primary resolutions are collected.
3. Pre-market and first-opening recovery identify missed intervals.
4. Collection continues independently of browser closure.
5. Expiry-related collection preserves obtainable derivative data.
6. Disabled collection does not initiate new requests.

### 6.12.3 Live market data

1. Compatible subscriptions are shared across consumers.
2. Stopping one consumer does not interrupt others.
3. Duplicate and out-of-order events are handled correctly.
4. Stale data and disconnected feeds are identified separately.
5. Completed candles are delivered correctly.
6. Connection recovery does not fabricate simulated trades.

### 6.12.4 CSV import and export

1. Valid CSV files are imported into standardized internal storage.
2. Invalid prices and timestamps are rejected.
3. Identical duplicate records are skipped.
4. Conflicting records cannot silently overwrite existing data.
5. Expired derivative contracts are identified correctly.
6. Permitted exported datasets can be reimported with their provenance.

### 6.12.5 Historical storage

1. Stored candles can be retrieved without loss of precision.
2. One-minute and daily datasets remain independently identifiable.
3. Interrupted storage writes do not expose incomplete datasets.
4. Data catalogue and historical files remain consistent.
5. Any SQLite-to-Parquet migration preserves existing research inputs.
6. Referenced historical datasets are protected from deletion.

### 6.12.6 Timeframe generation

1. OHLCV aggregation produces correct values.
2. Open interest follows its approved aggregation semantics.
3. Candle boundaries follow applicable market sessions.
4. Short final session candles are handled correctly.
5. Missing intervals do not produce falsely complete candles.
6. Derived caches are regenerated when source revisions change.

### 6.12.7 Data quality and corrections

1. Invalid OHLC relationships are rejected.
2. No-trade intervals are distinguished from missing data.
3. Raw and adjusted price datasets remain distinct.
4. Historical corrections preserve earlier dataset revisions.
5. Daily and intraday discrepancies are identified.
6. Completed research results remain unchanged after corrections.

### 6.12.8 Market Data workspace

1. Search, sorting and filtering return correct datasets.
2. Coverage visualization matches authoritative records.
3. Expired instruments remain discoverable.
4. Acquisition progress reflects actual server records.
5. Missing-data navigation preserves research configuration.
6. Unauthorized data operations are blocked server-side.

### 6.12.9 Reference data maintenance

1. Provider instrument mappings preserve historical identities.
2. Applicable historical lot sizes and tick sizes are used.
3. Incomplete master-file updates do not overwrite valid records.
4. Historical index membership uses verified effective dates.
5. Market calendar revisions preserve historical applicability.
6. Expired contracts remain identifiable.

### 6.12.10 Backup and recovery

1. Initial backup creates a recoverable complete archive.
2. Daily backup copies only new or changed data.
3. Unchanged historical data is not unnecessarily duplicated.
4. Accidental deletion and corruption do not destroy recoverable versions.
5. Restoration preserves catalogue and dataset consistency.
6. Failed backups and restorations are accurately reported.

### 6.12.11 Existing functionality and regression

1. Existing historical backtesting behaviour remains intact.
2. Existing market replay behaviour remains intact.
3. Existing walk-forward analysis semantics remain intact.
4. Paper trading data reconciliation remains intact.
5. Stored historical research works without broker authentication.
6. Market data operations never submit actual market orders.

**MVP v1 testing approach:** Unit tests for aggregation, timestamps, coverage and validation; integration for provider acquisition, storage and reference data; browser tests for workspace controls; representative SQLite/Parquet storage, retrieval and aggregation performance tests; interruption, backup and restoration tests; reproducibility tests for identical inputs; normal regression. Routine automated tests use controlled datasets and simulated provider responses where suitable; verify actual provider integration when necessary without making all tests dependent on live markets. Critical independently calculated expected results include correct price/volume/timestamp aggregation (e.g. 375 verified one-minute candles to 25 fifteen-minute candles in an illustrative uninterrupted session), preserved original research references on correction, and complete recovery from incremental backup without daily duplication of unchanged historical data. Preserve all earlier approved semantics.

**Future:** Distributed-data testing at scale, advanced feed latency and comprehensive tick-level benchmarks, advanced statistical quality tests, enterprise disaster recovery tests and continuous quality monitoring infrastructure.

**Comparative references considered:** NautilusTrader controlled data/catalogue processing, QuantConnect chronological aggregation, SQLite consistent recovery and Playwright user-visible browser testing.

## Existing implementation comparison — Portion 6

Repository: `kanasu-01/kanasu-trading-system`; branch `m9-v1-research-platform`; verified baseline commit `b63d13880986e3266ed036e441183460880a29b3`; tree `017a95f052f743078c0586f060b2e25e99fdc145`; prior canonical blob `5bcb1a562e9f8999f4d8b5d6f871ba2f0c66379f`.

| Decision | Existing repository evidence | Reuse and outstanding design implementation |
|---|---|---|
| 6.1 | `core/broker/angelone.py`, `core/market_data/historical_source.py`, `historical_source_factory.py`, CSV and live feed modules | Existing historical and live integration foundation; extend common access, source rights and coverage checks. |
| 6.2 | `core/market_data/historical_retrieval.py`, `historical_coverage.py`, `core/research/successor_historical_retrieval.py`, `binding_aware_historical_feed_provider.py` | Local-first retrieval, explicit coverage evidence, acquisition stream isolation and binding-aware provenance; retain semantics; extend job management and browser controls. |
| 6.3 | `download_historical_data.py`, `core/utils/historical_to_csv.py`, `core/broker/angelone.py` | Existing manual script exports RELIANCE 15m data; not evidence of automatic scheduled collection. Add approved two-resolution collection and catch-up. |
| 6.4 | `angelone_live_market_data.py`, `angelone_verified_websocket.py`, `live_candle_pipeline.py`, `completed_candle_delivery.py`, `core/runtime/paper_candle_processor.py` | Reuse verified TLS, accepted live data and reconciliation boundaries; extend shared compatible subscriptions and independent monitoring. |
| 6.5 | `core/market_data/csv_candle_loader.py`, `core/utils/historical_to_csv.py`, `core/backtest/exporters/csv_exporter.py` | Existing CSV loader/export facilities; extend browser upload, column mapping, provenance and safe conflict management. |
| 6.6 | `core/market_data/sqlite_candle_store.py`, `historical_source_factory.py`, `requirements.txt` | Current SQLite candles and explicit coverage keyed by dataset; M9.3 isolated acquisition streams; Parquet/DuckDB not in inspected requirements. Benchmark before any migration; preserve identities and reproducibility. |
| 6.7 | `core/market_data/live_candle_builder.py`, `live_candle_pipeline.py`, `completed_candle_delivery.py` | Existing session-anchored live bucket and completed delivery logic, no synthetic empty candle; extend consistent historical aggregation, truncated sessions and revision-aware caching without changing accepted live recovery semantics. |
| 6.8 | `historical_retrieval.py`, `historical_coverage.py`, `instrument_registry.py`, `provider_instrument_binding.py`, `core/research/successor_historical_retrieval.py` | Explicit half-open range/evidence and identity validation foundations; extend common quality, adjustment-basis, correction and version handling. Do not equate retrieval success with full calendar-aware data quality. |
| 6.9 | `frontend/src/App.tsx`, `api/routes/backtest_routes.py`, `paper_trading_routes.py`, `research_routes.py` | Existing app routes home/backtest/replay/paper/portfolio; no dedicated Market Data route in inspected App; develop unified workspace using common components. |
| 6.10 | `core/market_data/instrument_registry.py`, `provider_instrument_binding.py`, `core/research/models/universe.py` | Immutable effective-dated canonical registry and bindings; explicit provenance, point-in-time universe models; extend authorized source ingestion and historical updates. Registry does not itself establish source availability. |
| 6.11 | `core/market_data/sqlite_candle_store.py`, existing persistent data facilities | SQLite transactional foundation; approved independent incremental archive backup/restore capability not established by inspected code. Verify deployment capacity and rights before implementing. |
| 6.12 | `tests/market_data/`, `tests/broker/test_angelone_historical.py`, `tests/research/test_successor_historical_retrieval.py`, `tests/research/test_universe.py`, `tests/runtime/test_historical_runtime_wiring.py`, `tests/runtime/test_historical_source_policy_integration.py`, frontend tests | Reuse existing coverage, identity, storage, historical retrieval and live pipeline tests. Implement and run missing approved scenarios through normal development. |

Comparison is a repository inspection, not a comprehensive implementation audit or evidence of successful runtime tests. No application code changed, no new dependencies installed, no additional paid services selected. Actual historical derivatives coverage, Angel One field/adjustment/retention/export conventions, exchange/index data rights, scheduling capacity, storage/query/migration benchmarks, independent backup destination and correction-history retention remain prerequisites or unresolved implementation choices. Persistent Project control files `KANASU_PROJECT_CONTEXT.md`, `KANASU_AUTOMATION_RUNNER_PROTOCOL.md` and `M9_4_INDEPENDENT_REVIEW_PROMPT.md` could not be retrieved via Project file search; live canonical specification and Global SOP registry consulted. SOP registry blob `606ebadeeb9c296662491c26a204608bfa9efb6a`. This is design documentation only; no M9.5 implementation undertaken. Preserve separate explicit human approval for stage, commit and push. No earlier portion may be rewritten as part of this append.

### Portion 6 completion status

12 approved decisions, all MVP v1 Partial; 66 minimum validation scenarios. Design approval complete; publication and implementation separate. After verified append-only publication, cumulative design will comprise 6 of 20 portions and 87 approved decisions (4 MVP v1, 78 MVP v1 Partial, 5 Future). Earlier canonical text shall be preserved byte-for-byte. Next design portion: Charts, Indicators and Analytics.


---

# Portion 7 — Charts, Indicators and Analytics

**Objective:** Provide a consistent, reliable market charting and technical analysis experience across Kanasu's approved workspaces, using the existing TradingView Lightweight Charts foundation and the common market data facilities approved in Portion 6. Preserve the accepted instrument identities, data provenance, strategy execution, replay, historical research and walk-forward semantics. Live market data visualization does not authorize actual trading. Detailed strategy creation, execution and performance reporting remain subject to their respective portions.

## 7.1 — Chart Purpose and Placement

**Classification: MVP v1 Partial.**

**Approved design:** One common reusable charting facility, not separate charting systems for each workspace. Integrate charts where applicable, using the common instrument selector and common market data facilities. Retain TradingView Lightweight Charts as the existing foundation, subject to implementation assessment; no commercial charting library or paid subscription is required. Chart usage must be possible independently of creating or running a strategy.

**MVP v1:** Common appearance, application theme, instrument/timeframe controls and interaction behaviour wherever applicable; ability to expand the chart within the application; historical, live-market and replay modes. Identify the instrument, timeframe, mode, source and freshness. Use charts in relevant workspaces as follows, subject to their respective approved functional scope:

| Workspace | Purpose |
|---|---|
| Market Data | Historical and current instrument analysis, independently of strategy execution |
| Strategy Creation | Visual reference for indicators and conditions |
| Historical Backtesting | Historical prices, signals and simulated trades |
| Market Replay | Progressive market observations |
| Forward Testing | Subsequent market data and strategy behaviour |
| Paper Trading | Simulated entries, exits and positions |
| Dashboard | Previously approved compact market charts |
| Portfolio and Reports | Performance visualization only within their respective approved scope |

Chart preferences and viewing actions shall not modify strategy parameters or execution. Preserve original historical dataset references and replay observation boundaries. No actual order submission from charts. No new main navigation destination for advanced charts in MVP v1.

**Future:** Dedicated advanced charting workspace, multiple simultaneous synchronized instrument charts, custom multi-chart layouts, advanced drawings and annotations, chart-based scanners and advanced analytics.

## 7.2 — Chart Types and Timeframes

**Classification: MVP v1 Partial.**

**MVP v1:** Candlestick (default), OHLC bar, line (closing price) and area (closing price with shaded area). All four use the same applicable authorized underlying market observations. Eight previously approved timeframes: 1m, 3m, 5m, 10m, 15m, 30m, 1h and 1d. Independently acquire and store one-minute and daily data; derive supported intermediate intraday timeframes using the common session-aware aggregation rules of 6.7. Do not manufacture finer data from coarser observations.

Switch chart types and timeframes without application reload, preserving the selected instrument and applicable viewing period. Remember preferred chart type and timeframe where appropriate. Distinguish forming, completed and incomplete candles; identify unavailable resolutions without silently substituting another. Chart type and timeframe remain independent of strategy timeframe and execution resolution; viewing changes do not restart, modify or interrupt backtesting, forward testing, paper trading or other running strategies. Retain original historical references and never reveal the future high, low or close of a higher-timeframe replay candle before availability.

**Future:** Hollow candlesticks, Heikin Ashi, Renko, range bars, Point and Figure, Kagi, footprint and other advanced chart types; seconds, ticks, custom intervals, weekly, monthly, quarterly, half-yearly and yearly chart resolutions. Synthetic or transformed prices shall never be treated as actual executable market prices. No expansion of approved strategy timeframes or strategy types is implied.

## 7.3 — Chart Interaction and Viewing Controls

**Classification: MVP v1 Partial.**

**Approved simplified design (supersedes the earlier unapproved detailed 7.3 proposal):** Retain the existing TradingView Lightweight Charts library and maximize reuse of its native interaction capabilities. Do not independently recreate the TradingView toolbar, interaction engine or other functionality already available through the library. Advanced Charts is not selected; no reliance on eligibility for its free licensing for a private personal application.

**MVP v1:** Reuse the library's native chart interactions rather than duplicate functionality. Add only necessary Kanasu-specific controls and market data integration. Preserve previously approved common chart behaviour (2.11), independent chart viewing, strategy execution and replay restrictions. Load historical data efficiently as required. Retain applicable native zoom, pan, crosshair, scale adjustment, mouse/touch and responsive sizing capabilities, using existing APIs wherever appropriate. The simplified decision does not reinstate every separately proposed custom navigation control from the earlier unapproved proposal.

**Future:** Additional interaction capabilities beyond the existing library only where justified by actual user requirements. No attempt to reproduce the complete TradingView experience.

## 7.4 — Technical Indicators

**Classification: MVP v1 Partial.**

**Approved design:** A common indicator calculation facility with one authoritative calculation definition per indicator, reusable across charting and applicable strategy execution. Identical data, parameters, initialization and observation boundaries must produce consistent values. Preserve recorded strategy decision values when visualizing historical research. Avoid independently implemented inconsistent formulas in separate workspaces. Lightweight Charts provides rendering, not a complete built-in calculation catalogue.

**MVP v1 initial indicator catalogue:** Defaults are editable starting settings, not trading recommendations.

| Category | Indicator | Default parameters |
|---|---|---|
| Trend | Simple Moving Average (SMA) | 20 periods |
| Trend | Exponential Moving Average (EMA) | 20 periods |
| Trend | Supertrend | 10, 3 |
| Trend strength | ADX / DMI | 14 periods |
| Momentum | RSI | 14 periods |
| Momentum | MACD | 12, 26, 9 |
| Momentum | Stochastic Oscillator | 14, 3, 3 |
| Volatility | Bollinger Bands | 20, 2 |
| Volatility | ATR | 14 periods |
| Volume | Session VWAP | Session-based |
| Volume | On-Balance Volume (OBV) | Cumulative |
| Volume | Volume Moving Average | 20 periods |

Ordinary traded volume and open interest are additional data series, not additional indicators in the count of 12. Display them only where valid observations exist. Search and add indicators, configure applicable parameters, input source where supported, colour, visibility, and remove indicators. Permit multiple instances of the same indicator (e.g. EMA 9/21/50/200). Chart indicator changes do not change a saved or running strategy. The specific strategy builder capabilities remain subject to later portions.

Use adequate warm-up data, consistent formulas, initialization and smoothing, and no future observations. Do not fabricate values when input data is missing or inadequate. Distinguish provisional forming-candle values from completed-candle values; preserve calculation versions and parameters associated with recorded research. Volume-dependent indicators require appropriate volume data. Evaluate reusable open-source indicator libraries if appropriate during implementation; no new dependency selected.

**Future:** Additional indicators, Ichimoku Cloud, Fibonacci-based analysis, Volume Profile, anchored VWAP, user-created indicators, indicator-on-indicator calculations and multi-timeframe indicators.

## 7.5 — Indicator Panels, Overlays and Chart Organization

**Classification: MVP v1 Partial.**

**MVP v1:** Use existing Lightweight Charts panel and series capabilities. Automatically place price-compatible overlays on the price chart and other series in appropriate panels with correct scales and units. Multiple indicators on the main chart; separate indicator panels with common synchronized time axis and candle inspection; show, hide, configure and remove individual indicators; basic panel resizing using the library; responsive desktop/tablet/mobile display; clear indicator names, parameters and applicable values.

| Series | Default placement |
|---|---|
| SMA, EMA, Supertrend, Bollinger Bands, Session VWAP | Price overlay |
| ADX / DMI, RSI, MACD, Stochastic Oscillator, ATR, OBV | Separate appropriate indicator panels |
| Volume Moving Average | Within volume panel |
| Traded volume | Separate panel |
| Open interest | Separate panel where applicable |

Indicators of incompatible units shall not distort the price scale. Showing, hiding or removing indicators must not change strategy calculations or execution.

**Future:** Arbitrary panel rearrangement, merging unrelated indicators, advanced scale customization, independent panel maximization and sophisticated custom layouts. Avoid unnecessary custom panel management.

## 7.6 — Trade Markers, Signals and Chart Annotations

**Classification: MVP v1 Partial.**

**MVP v1:** Retain and extend the existing chart marker and trade zone foundation. Use distinguishable labels and symbols as well as colour. Render actual recorded signal, simulated execution and protective-level information, not inferred fills. A buy/sell signal is not necessarily an executed trade. Use respective recorded timestamps and prices; if an index generates a signal and an option is executed, place execution prices against the actual execution instrument, not the index.

| Event | Visual representation |
|---|---|
| Buy signal | Labelled upward marker |
| Sell signal | Labelled downward marker |
| Long entry | Distinguishable entry marker |
| Short entry | Distinguishable entry marker |
| Position exit | Exit marker |
| Stop-loss | Applicable price line and exit marker |
| Take-profit | Applicable price line and exit marker |
| Trailing stop-loss | Applicable recorded price levels |
| Open position | Entry price and applicable protective levels |

Protective levels only where supported by the strategy and recorded data; no new order type, fill timing or execution rule is approved here. Selecting a marker provides access to applicable recorded instrument, strategy, signal/entry/exit timestamps, direction, execution price, quantity, reason, protective levels, and realized/unrealized profit or loss as appropriate. Show/hide markers and trade zones without altering results. During replay, show only signals, executions and protective levels known at the current position; do not reveal later exits, results or future levels.

**Future:** Manual trendlines, support/resistance lines, Fibonacci retracement, rectangles, text annotations and advanced measurement/drawing tools. Do not reproduce the full TradingView drawing toolkit in MVP v1.

## 7.7 — Historical, Live and Replay Chart Modes

**Classification: MVP v1 Partial.**

**MVP v1:** Common chart types, timeframes, indicators, historical navigation and applicable recorded markers across all three modes, subject to data availability and replay limits.

- **Historical:** Display authorized stored observations independently of broker connectivity when complete usable data exists. Saved backtests retain their original data references and recorded results even after archive corrections.
- **Live market:** Historical context followed by incoming authorized current market observations using the shared market data service. Distinguish forming and completed candles, last received timestamp and interruptions. After session close, retain the latest valid observations without representing them as actively updating. Requires an appropriate current-data provider connection; initially Angel One. This is live market data, not actual trading.
- **Replay:** Preserve existing accepted replay semantics. Progressively reveal historical observations at the current replay position. All chart series, indicators, markers, tooltips and numerical tables respect the observation boundary. Higher-timeframe candles contain only observations available at that point; do not expose future completed values. Where adequate stored authorized data exists, broker connectivity is unnecessary.

| Workspace | Default chart mode |
|---|---|
| Market Data | Historical or live according to selected data context |
| Strategy Creation | Historical |
| Completed Backtest Results | Historical |
| Market Replay | Replay |
| Active Forward Testing | Live market |
| Active Paper Trading | Live market |

Where appropriate inspect historical data while ongoing activities continue independently. Opening, closing or switching a chart shall not automatically start, stop or modify any strategy or simulated trading activity. Preserve approved replay, walk-forward and paper reconciliation rules.

**Future:** Tick-by-tick replay subject to genuine tick availability, synchronized multi-chart replay and advanced replay scenario management.

## 7.8 — Chart Data Quality, Freshness and Source Information

**Classification: MVP v1 Partial.**

**MVP v1:** Obtain quality and provenance information from the common market data facility approved in Portion 6, not an independent chart validation system. Concise chart status and accessible detailed data information, including instrument/timeframe, provider, acquisition source (historical API, live feed, CSV as applicable), original resolution, independently acquired/aggregated origin, last observation in IST, coverage, price adjustment basis (adjusted, unadjusted or unknown), dataset revision, completed/forming/incomplete candle condition. Provider-specific freshness thresholds depend on verified source and session semantics.

| Status | Meaning |
|---|---|
| Live | Current observations with verified freshness |
| Delayed | Known provider delay |
| Stale | Expected updates stopped or exceeded applicable freshness limits |
| Market closed | Applicable session ended |
| Historical | Stored observations |
| Replay | Observations limited to replay position |
| Incomplete | Missing required observations |
| Unavailable | No usable data for selection |
| Unknown | Condition cannot be reliably established |

Conditions may coexist; e.g. historical plus incomplete. Do not manufacture candles or indicators to conceal gaps. Distinguish missing observations from verified closures, holidays and no-trade periods. Avoid misleading line connections across unresolved gaps; validate rendering for each supported chart type. Provide access to the relevant Market Data workspace for recovery. Preserve original saved research datasets; later corrections must not silently change old results.

**Future:** Advanced quality visualizations, side-by-side provider comparisons, graphical correction comparisons and detailed quality reports.

## 7.9 — Chart Preferences, Saving and Restoration

**Classification: MVP v1 Partial.**

**MVP v1:** Reuse common application preference management and previously approved startup/restore behaviour. Remember applicable chart type, timeframe, selected instrument, added indicators, parameters, colours and visibility, marker visibility, volume/OI visibility and basic panel sizes. Application Light/Dark/System theme applies to charts. Save preferred configuration as default for a new chart without an applicable saved configuration. Restore applicable saved preferences when reopening according to approved startup settings.

Named reusable indicator templates contain indicator selections and settings, not duplicated market data. Allow save, apply, update, rename and delete (with confirmation), and reset chart preferences to standard settings. Applying a template changes only applicable indicator settings, not the instrument, timeframe or running strategy. Identify unavailable instruments/unsupported indicators on restoration. Keep strategy settings and saved research results separate; do not start execution on restoration or template application. Apply previously approved Save/Discard/Stay safeguards where applicable.

**Future:** Advanced chart layouts, exact zoom/scroll viewport restoration, independent chart themes, template sharing, multi-chart configurations and advanced synchronization.

## 7.10 — Chart-Based Analytics and Instrument Comparison

**Classification: MVP v1 Partial.**

**MVP v1:** Basic single-instrument analysis for the selected candle and applicable selected historical period: OHLC, absolute and percentage price change, period high, low and price range, traded volume where available, open interest and OI change where applicable, technical indicator values, and underlying numerical data table. Use valid corresponding observations, consistent period/price basis, units and applicable availability boundaries. Identify incomplete coverage and do not treat missing observations as zero. During replay, use only available observations. Price appreciation is not necessarily investment return or strategy profitability (which can involve dividends, quantities, transaction costs and other factors). No separate multi-instrument analytics system required.

**Future:** Multi-instrument chart comparison, normalized relative performance, correlation, market breadth, sector heatmaps, Volume Profile, advanced scanners, options chain analytics and implied-volatility charts. Strategy equity curves, drawdown, benchmark comparisons and risk-adjusted performance metrics remain for respective later portions; this decision does not approve additional performance metrics.

## 7.11 — Chart Performance, Reliability and Testing

**Classification: MVP v1 Partial.**

**MVP v1:** Initially load suitable data amounts and retrieve additional stored history as needed. Update affected candles incrementally when appropriate instead of unnecessary whole-dataset reloads. Avoid unnecessary repeated indicator calculations; release unused chart resources. Remain usable on supported desktop and mobile devices. Retain valid observations during interruption, identify failures and recover without duplicates/conflicts. Chart activity must not interrupt ongoing strategies. Establish realistic performance targets during implementation using representative datasets and actual deployment environment. No new infrastructure or paid monitoring service required.

Normal development unit, integration, browser, performance and regression testing shall cover at least 60 scenarios across ten categories (six each), as detailed below. Use controlled datasets and mocked inputs as appropriate; verify actual provider integration separately where required. Critical acceptance conditions: correct reproducible values of all 12 indicators; all eight timeframes follow common rules; chart values match underlying observations; no replay future leakage; chart settings independent of strategy execution; no fabricated missing data; unchanged saved research results; existing backtest, replay and paper trading semantics preserved. This is normal implementation testing, not a separate independent review gate.

**Future:** Advanced performance diagnostics, extensive cross-device benchmarking, specialized rendering optimizations and advanced resource monitoring where justified.

### Minimum validation scenarios (60)

The following scenarios elaborate the approved ten categories and six scenarios each; they test approved scope without adding new functional requirements.

#### A. Common chart facility and workspace integration (6)
1. Reusable chart displays correctly in Market Data without starting a strategy.
2. Applicable workspace uses the correct chart context and shared instrument identity.
3. Dashboard compact charts respect earlier Dashboard scope and data availability.
4. Expanded chart preserves context and does not modify any active activity.
5. Common theme and responsive layout work consistently across applicable workspaces.
6. Authentication and navigation safeguards hold; opening or closing charts does not execute actual or simulated orders.

#### B. Chart types and timeframes (6)
7. Candlestick default and all four chart types represent correct underlying prices.
8. All eight approved intervals are supported subject to data, using approved independent 1m/1d and derived intraday rules.
9. Type/timeframe switching preserves instrument and applicable viewing period without reload.
10. Chart timeframe changes do not alter running strategy timeframe or execution resolution.
11. Unavailable interval is identified without silent substitution or fabricated finer candles.
12. Session boundaries, shortened final intervals and forming/completed/incomplete conditions are correct, including higher-timeframe replay restrictions.

#### C. Native chart interaction and performance (6)
13. Native zoom, pan and crosshair inspect correct values without altering data/results.
14. Native scale and applicable reset/fit behaviour respect common chart requirements.
15. Mouse/touch and responsive sizing work on representative supported screens.
16. Large stored datasets load suitable subsets and retrieve additional history as required.
17. Incremental updates and repeated interaction avoid unnecessary reloads and repeated calculations.
18. Closing/reopening releases unused resources and does not interrupt running activities.

#### D. Indicator calculation accuracy (6)
19. SMA and EMA match declared reference calculations with appropriate initialization.
20. Supertrend and ADX/DMI match declared formulas and smoothing references.
21. RSI, MACD and Stochastic match reference values and parameter combinations.
22. Bollinger Bands and ATR match reference values, including warm-up and volatility inputs.
23. Session VWAP, OBV and Volume Moving Average match their declared basis; missing/invalid volume does not fabricate values.
24. Chart and strategy values match for identical inputs/version/boundaries; multiple instances, warm-up, gaps, provisional candles and replay limits behave correctly.

#### E. Indicator panels and overlays (6)
25. Price overlays use appropriate main chart scale and default placement.
26. Non-price indicators use appropriate separate panels and scales.
27. Volume moving average shares volume panel; OI uses its applicable separate scale.
28. Panel time axis and candle inspection agree for corresponding observations.
29. Show/hide/configure/remove and basic panel resizing work without affecting strategy calculations.
30. Names, parameters, values and units remain readable on supported devices with multiple indicators.

#### F. Trade markers and signal visualization (6)
31. Recorded buy/sell signals are visually distinguishable from simulated fills.
32. Long/short entry and exit markers match recorded timestamps, actual execution instrument and prices.
33. Stop, target, trailing and open-position levels appear only when supported and recorded.
34. Selecting a marker accesses correct recorded details and applicable P&L without inventing a fill or reason.
35. Marker/zone visibility changes do not modify underlying strategy or recorded results.
36. Replay hides future markers, exits, protective levels and outcome-dependent trade zones until available.

#### G. Historical, live and replay modes (6)
37. Authorized complete stored history displays without broker connectivity.
38. Live chart receives authorized updates and distinguishes completed/forming candles.
39. Market closure and interruptions retain latest valid data without mislabelling freshness.
40. Replay bars, indicators, tooltips, tables and timeframes respect current observation boundary.
41. Applicable default mode follows workspace; historical inspection does not interrupt active tests/trading simulation.
42. Recovery and mode switching preserve accepted replay and gap-reconciliation rules; no retrospective invented executions.

#### H. Data quality and source information (6)
43. Live, delayed, stale, market-closed, historical, replay and unknown states reflect actual conditions.
44. Incomplete/unavailable data is labelled without treating missing values as zero or fabricating candles.
45. Missing intervals are distinguished from verified closures/no-trade periods; line/area and OHLC charts do not conceal gaps.
46. Provider, acquisition source, original resolution, origin, adjustment basis and revision match authoritative records.
47. Data gap recovery access opens relevant Market Data context without unintended activity initiation.
48. Later data corrections do not change original saved research charts or recorded indicator results.

#### I. Preferences, templates and restoration (6)
49. Save and restore applicable default chart preferences under approved startup rules.
50. Named template create, apply and update preserve indicator parameters and appearance.
51. Rename and confirmed deletion/reset behave as intended without affecting unrelated settings.
52. Applying a template does not alter instrument, timeframe, strategy or start execution.
53. Restoration identifies unavailable instruments/unsupported indicators and respects applicable Save/Discard/Stay rules.
54. Theme, indicator/marker/volume/OI visibility and basic panel sizes restore appropriately without modifying historical results.

#### J. Analytics and existing functionality regression (6)
55. OHLC, price change, percentage change, high/low and range match the defined selected period and data basis.
56. Volume, OI/OI change, indicator values and numerical table match available data with correct units and missing-data treatment.
57. Analytics obey replay boundary and identify incomplete coverage; price changes are not misrepresented as strategy returns.
58. Representative large datasets, incremental updates and recovery remain usable without duplicates/conflicts or unnecessary reloads.
59. Existing historical backtest, replay, walk-forward and paper trading behaviour remains unchanged within accepted semantics.
60. Saved research references, reproducibility and historical results survive chart preference, mode, indicator and data archive changes.

### Repository implementation comparison — Portion 7

Read-only inspection of `kanasu-01/kanasu-trading-system`, branch `m9-v1-research-platform`, verified HEAD `e5b459d3b18e4a22d503bdfea80373e311ac77d0`, canonical blob `f6c65bc3ddb4563b2160e2459505f8d03bedccbd`. The existing repository is the starting point for incremental implementation. Observations below are static, not a complete audit or runtime validation.

| Decision | Inspected repository foundation and remaining work |
|---|---|
| 7.1 | `frontend/package.json` declares `lightweight-charts` `^5.1.0`; `frontend/src/App.tsx` routes home/backtest/replay/paper/portfolio. `frontend/src/components/CandleChart.tsx` and `frontend/src/pages/ReplayPage.tsx` provide replay chart foundation. Extend reusable chart placement; no dedicated Market Data route in inspected App. Backtest equity is tabular; paper view has snapshot metrics; Portfolio is a placeholder. Do not claim other chart integrations already exist. |
| 7.2 | `frontend/src/chart/core/createChart.ts` creates candlestick and two line series; `api/application_catalog.py` exposes only 5m/15m and RELIANCE/NSE in inspected catalogue. Implement chart choices and common eight-resolution data support under prior specifications. |
| 7.3 | Existing library is the foundation. Chart creation uses container width/height at initialization; component removes the chart on cleanup. Native controls, resizing and common chart behaviour need verification; avoid duplicate interaction engine. |
| 7.4 | `frontend/src/chart/indicators/sma.ts` projects recorded `decision_snapshot.fast_sma` and `slow_sma` for cursor-limited records. Existing catalogue exposes SMA crossover only. Preserve recorded values and implement/verify approved broader shared calculations, without assuming a complete indicator engine exists. |
| 7.5 | Chart creation has two fixed SMA overlay line series; `frontend/src/chart/core/chartTheme.ts` is empty and chart creator has fixed dark colours. Extend theme, indicator configuration, panels, scales and visibility using existing library. |
| 7.6 | `frontend/src/chart/markers/tradeMarkers.ts` renders BUY/SELL signals within cursor. `frontend/src/chart/overlays/tradeZones.ts` currently pairs BUY/SELL signals and compares bar close values to colour completed zones. This is not evidence of actual simulated fills or P&L. Extend or correct display to use recorded execution events, prices and protective levels; distinguish signal and execution and preserve replay bounds. |
| 7.7 | `ReplayPage.tsx` uses replay controller controls, current decision snapshot and cursor-limited chart; candle and SMA projection explicitly slice to cursor. Retain semantics and verify all display paths, higher-timeframe boundaries and common historical/live modes. Full no-look-ahead assurance not established by static inspection. |
| 7.8 | Existing chart projection maps records to OHLC; source/quality status, gap-aware rendering and revision details are not established in inspected chart code. Use approved common data facilities rather than separate validation. |
| 7.9 | Inspected chart has fixed series settings and no template management in the component. Extend common preference facility and verify restoration independence. |
| 7.10 | Existing replay chart and decision/performance panels provide foundation; selected-period analytics are not established by inspected chart component. Keep strategy performance requirements in later portions. |
| 7.11 | `CandleChart.tsx` calls `setData` on visible bars and SMA series on record/cursor changes and creates marker updates; trade zones remove and recreate series. Assess incremental update, lifecycle and performance improvements while preserving correctness; implement and run the approved normal test scenarios. |

Source paths above are relative to the verified repository branch; `frontend/src/pages/BacktestPage.tsx`, `PaperTradingPage.tsx` and `PortfolioPage.tsx` were also inspected. Prior canonical constraints remain authoritative. No code changed, no dependencies installed, no runtime tests or performance benchmarks performed, and no paid service selected. Actual data availability/rights, indicator numerical conventions and representative performance targets still require implementation verification. The proposed trade visualization must not equate signals or candle closes with executions. The three persistent Project control files `KANASU_PROJECT_CONTEXT.md`, `KANASU_AUTOMATION_RUNNER_PROTOCOL.md` and `M9_4_INDEPENDENT_REVIEW_PROMPT.md` remain unavailable through file search; live canonical specification and Global SOP (blob `606ebadeeb9c296662491c26a204608bfa9efb6a`) consulted. This is product design documentation only, not M9.5 implementation or evidence of the independent M9.4 audit. Stage, commit and push require separate explicit human approvals. Earlier portions must remain byte-for-byte unchanged.

### Portion 7 completion status

11 approved decisions, all MVP v1 Partial; 60 minimum validation scenarios. Functional design approved; publication and implementation are separate. After verified append-only publication, cumulative product design will comprise 7 of 20 portions and 98 approved decisions (4 MVP v1, 89 MVP v1 Partial, 5 Future). Earlier canonical text shall remain unchanged. Next design portion: Strategy Creation.

# Portion 8 — Strategy Creation

**Objective:** Provide one common no-code strategy builder, one authoritative saved strategy definition format and a common strategy execution framework across historical backtesting, forward testing and paper trading. Users construct their own strategies from conditional statements, market data, indicators and configurable rules. No strategy template system, user-facing dummy strategies or parallel legacy strategy execution path is required. Preserve the applicable instrument selection, data provenance, indicator, execution, research lineage, replay and walk-forward safeguards approved earlier. No actual market order submission in MVP v1. Detailed activity-specific execution models remain subject to the corresponding portions. All numerical examples and interface previews discussed during design are illustrative, not mandatory defaults or evidence of profitability.

**Consolidation rule:** Decision 8.11 explicitly supersedes the template-related provisions initially approved in 8.1 and the requirement to preserve existing dummy strategies as separate executable strategies in 8.4, 8.5 and other Portion 8 discussion. The final approved meaning is incorporated below; superseded provisions are not operative. Retiring dummy strategies and their dummy results does not remove requirements to retain genuine future research and simulated trading results or previously accepted execution and research safeguards. No deletion of repository files or stored results is authorized by this design document itself.

## 8.1 — Strategy Creation Approach

**Classification: MVP v1 Partial.**

**Approved design:** Create new strategies from an empty configuration in the common no-code builder. Use the same builder to edit saved strategies and independently edit copies of existing user-created strategies. Duplication is an ordinary strategy management operation, not a separate template facility or execution system. Do not provide predefined or personal strategy templates, a template catalogue or alternative hardcoded user-facing strategies (8.11 supersedes the earlier template proposal).

**MVP v1:** A section-based creation workspace covering basic information; market and instruments; entry and exit conditions; conditional position sizing; protective exits and strategy-level risk management; trading schedule; named parameters where required; review, validation and saving. Use the approved market/instrument selection and common indicator facilities rather than duplicating them. No programming knowledge is required for supported rules. Use the same authoritative strategy definition and common rule-evaluation framework for historical backtesting, forward testing and paper trading. Each activity references its applicable saved strategy revision, effective parameter values, data and execution settings and independent runtime state. Saving or editing does not start an activity or alter an activity already running. Retain suitable existing infrastructure rather than build a separate engine for each environment.

**Future:** User-written strategy code, Pine Script compatibility/import, advanced visual programming and AI-assisted strategy configuration, subject to later explicit design. No strategy templates or template marketplace in the planned scope (including Future). No parallel execution path is authorized by these future considerations.

## 8.2 — Strategy Information and Creation Workflow

**Classification: MVP v1 Partial.**

**Approved design:** One workspace with independently accessible sections, not a compulsory sequential wizard. Users can navigate between sections in any order without losing entered information; identify incomplete sections and validation errors. Keep strategy definition separate from activity-specific configuration.

**MVP v1:** Mandatory strategy name and trading style (intraday or positional); optional description and category; automatically generated permanent strategy identity, creation and last-modified timestamps and maintained strategy revision. Categories such as Trend Following, Momentum, Mean Reversion, Breakout, Options, Other and Unclassified organize and filter strategies; category selection does not insert trading rules. Intraday strategies intend to open and close within the same applicable trading session, with mandatory session exit rules and entry cutoffs. Positional strategies may hold across sessions where eligible, subject to expiry, protective and strategy exit rules. A scheduled exit request is not a guaranteed fill.

Workspace sections include basic information, market/instruments, entry conditions, exit conditions, position sizing, risk management/protective exits, schedule, named parameters and review/save. Save Draft permits incomplete work to be resumed. Validate checks configuration; Review generates the actual rule summary; Save Strategy saves a valid revision for later use; Cancel follows the previously approved Save/Discard/Stay behaviour. Validation and review are ordinary application features, not additional manual development review gates. A valid saved strategy is not necessarily profitable or immediately executable.

The strategy definition contains rules, indicator parameters, primary strategy timeframe, sizing rules, protective and risk rules and schedule. Activity-specific settings include historical test dates, initial simulation capital and activity allocation, applicable transaction costs, execution resolution, dataset references and simulation execution settings. Preserve both strategy revision and activity-specific effective configuration. Do not duplicate strategies merely to change test periods or simulation settings. Do not allow activity-level settings to silently override mandatory strategy constraints.

**Future:** Advanced tagging and classification, customizable forms, advanced draft recovery beyond approved restoration facilities, graphical flowchart construction and AI-assisted configuration.

## 8.3 — Strategy Instrument Selection and Trading Direction

**Classification: MVP v1 Partial.**

**Approved design:** Reuse Portion 5 selection, identities, eligibility, groups, contract rules, calendars and data checks. Use the shared catalogue search in §5.3 for signal, execution and reference instruments. Signal instruments and execution instruments may differ within approved combinations. A spot index is observation-only and cannot be directly traded. Trade direction refers to the actual execution instrument, not the anticipated direction of the underlying market.

| Signal instrument | Eligible execution instrument (subject to approved support) |
|---|---|
| Stock | Same stock; corresponding stock futures or options |
| Spot index | Corresponding index futures or options |
| Futures | Same futures contract or related options |
| Options | Same options contract |

**MVP v1:** Long only (buy to open, sell to close), short only (sell to open, buy to close), or both directions with independent rules, only where instrument, style and simulation model permit. Buying a put is a long position in the option despite a potentially bearish underlying view. Selecting both directions does not authorize simultaneous opposing positions or automatic reversal. Use fixed or rule-based futures/options contracts, applicable underlying, actual expiry listings, fixed strike or approved ATM/ITM/OTM offsets and Call/Put selection. Apply all previously approved Portion 5 contract-selection and historical eligibility rules, not just the illustrative dropdown options.

Support single-instrument strategy execution, independent testing of the same strategy against multiple eligible instruments or a historically applicable group/universe, and separate signal/execution instruments within the above combinations. Independent tests are not shared-capital portfolio tests. Use historically applicable membership and instrument specifications without survivorship bias. Resolve dynamic contracts from observations available at the applicable decision time and keep the actual contract identity throughout the open position; do not substitute a different ATM contract. Record both signal and execution identities and relevant reference prices. Use execution-instrument prices, fills, quantity and applicable costs for P&L. Use one primary timeframe selected from 1m, 3m, 5m, 10m, 15m, 30m, 1h and 1d, with independently selected chart timeframe and compatible finer execution resolution under Portion 5. Chart changes do not alter strategy rules or execution.

**Future:** Simultaneous multi-leg options strategies, shared-capital portfolio strategies, multiple independent signal instruments, multi-timeframe conditions and advanced multi-instrument decision logic.

## 8.4 — Chartink-Style Strategy Condition Builder

**Classification: MVP v1 Partial.**

**Approved design:** A compact, inline, visual condition builder inspired by Chartink's selectable operands and logical groups, combined with a human-readable rule presentation inspired by Screener.in. The user chooses operands, configurable parameters, candle references and comparison operators without writing code. The generated readable summary must reflect actual configured logic. This is a design reference, not a dependency on either service. Indicators are operands, not predefined strategies.

**MVP v1 inputs:** OHLC; volume and open interest where valid; all 12 indicators approved in Portion 7 (SMA, EMA, Supertrend, ADX/DMI, RSI, MACD, Stochastic, Bollinger Bands, ATR, session VWAP, OBV and Volume MA); numerical constants; previous completed candle values; highest/lowest values over a specified lookback; basic arithmetic (addition, subtraction, multiplication, division). Allow configurable indicator parameters, multiple instances, supported input sources and selection of applicable outputs (e.g. MACD line/signal/histogram, Bollinger bands, DMI components). Use the common approved indicator definitions and warm-up rules.

**Comparisons:** Greater than, less than, greater/less than or equal, equal, not equal, crosses above and crosses below. A comparison such as A > B is true at each eligible candle satisfying it. A strict crosses-above event requires the previous comparable observation at or below B and the current observation above B; crosses-below is the converse. Do not conflate continuous state comparisons with crossover events. Existing dummy strategies need not remain as product strategies; distinguish and test both comparison semantics in the common builder.

**Logical groups:** Explicit AND, OR and nested groups; grouping is visually apparent, without requiring users to infer programming precedence. For example: Close > EMA(50) AND [RSI(14) crosses above 50 OR MACD line crosses above its signal line]. Generate a corresponding readable expression. Reuse this condition-building method for sizing, protection, scheduling and risk restrictions wherever applicable, including supported contextual values introduced by those decisions.

**Candle references:** Offset 0 means latest completed candle; 1 means previous completed candle; N means N completed candles ago. No future references. A highest-high breakout may use previous 20 completed candles excluding the current evaluation candle. Make the lookback/offset explicit. Ordinary strategy evaluation uses completed candles, not an unfinished candle. Protective monitoring remains separately eligible on finer observations under the execution model. Validate operands, units, arithmetic, indicator parameters, lookbacks and groups. Insufficient warm-up, missing required observations, division by zero or invalid calculations shall not manufacture a valid value or unsupported signal. Distinguish true, false and unavailable, and do not treat unavailable as ordinary false where that would authorize an unsupported entry. Record evaluated values and signal reasons. Apply identical rule semantics across supported environments and prevent future information leakage.

**Future:** User-written expressions/code, advanced mathematical functions, advanced patterns, independent indicator timeframes, multiple signal instruments and custom runtime variables beyond the approved named parameters/contextual inputs.

## 8.5 — Entry and Exit Rules

**Classification: MVP v1 Partial.**

**Approved design:** Provide independent Long Entry, Long Exit, Short Entry and Short Exit condition groups as applicable to the selected direction. Long and short rules need not mirror one another. Use the common condition builder. Maintain authoritative position state based on confirmed simulated execution feedback, not signals alone.

**MVP v1:** One open position per strategy instance. When flat and otherwise eligible, a satisfied entry rule generates an entry request. Repeated true entry conditions while open do not add positions. Applicable ordinary exit generates a full-position exit request. Both long and short entry conditions simultaneously true while flat cause no entry and a recorded conflict. Opposite entry while open does not automatically reverse. Rejected entry does not create a position; unsuccessful exit does not erase the open position. Prevent duplicate requests/positions and unsupported signals from unavailable data. Position becomes closed only through the applicable confirmed outcome. Wait for the next eligible opportunity after closure.

**Re-entry:** For new no-code strategies, default to requiring a fresh signal (entry condition becomes false and subsequently true again); optionally allow re-entry while condition remains true at the next eligible completed candle. Apply cooldown, schedule, risk, data and execution restrictions in either case. Do not count an unavailable result as a verified false reset. The prior requirement to retain a separate legacy SMA re-entry behaviour is superseded by 8.11; preserve underlying feedback and execution safeguards.

**Protective exits:** Stop-loss, take-profit, trailing stop, break-even/profit-locking and scheduled exits may trigger independently of ordinary exit conditions. Ordinary signals use completed candles; protective monitoring may use compatible finer observations. Exit requests do not guarantee fills. Detailed priority, execution timing and intrabar ambiguity rules are specified later without weakening accepted semantics.

**Future:** Pyramiding, scaling into positions, partial exits, automatic reversal, simultaneous opposing positions and advanced multi-leg position adjustments. No legacy compatibility requirement for dummy strategies.

## 8.6 — Position Sizing and Conditional Capital Allocation

**Classification: MVP v1 Partial.**

**Approved design:** Independently configure quantity and allocation rather than embedding fixed quantity in entry logic. Multiple conditions can determine different allocations (for example 4% of available capital when reward-to-risk and other conditions qualify, otherwise 2%). Conditions are explicit, not an implicit assessment of favourable markets. Capital allocated is distinct from capital at risk.

| Sizing method | Meaning |
|---|---|
| Fixed quantity | Specified whole shares or derivative lots |
| Fixed capital | Specified monetary allocation per trade |
| Percentage allocation | Percentage of current equity or explicitly selected available-capital basis |
| Risk-based quantity | Configured loss budget relative to valid estimated stop distance, contract specifications and costs |

**MVP v1:** Separate allocated capital for each activity; initial capital is activity-specific. Calculate current equity and available capital distinctly, supporting compounding. Use current authoritative values before entry, not future P&L. Fixed quantity is rejected if unaffordable rather than silently reduced; dynamically calculated quantities may be reduced to satisfy applicable allocation, quantity, margin and risk limits. Round down to valid shares/lots, skip if less than minimum tradable quantity and record reason. Validate available capital, applicable margin, estimated costs and instrument specifications before entry. Cash purchase uses price times quantity plus costs; long options require applicable premium times quantity and costs; futures and short options require a defensible margin model, not merely premium or quoted price. Block unsupported margin/short execution; no unlimited leverage. Apply effective-dated lot sizes, multipliers and tick specifications from Portion 5.

**Conditional sizing:** Add, edit, remove and prioritize multiple rules using the common condition builder. Each rule selects a supported sizing method and its configuration. Separate long/short rule sets are permitted. First satisfied rule in explicit priority order determines requested size; do not sum allocations. Require an explicit fallback sizing rule or skip. Conditions may refer to supported prices, indicators, volume, estimated reward-to-risk and available strategy capital. Example: first if estimated reward-to-risk >= 3 and trend condition qualifies allocate 4% of available capital; else if ratio >= 2 and momentum condition qualifies allocate 3%; else if ratio >= 1.5 allocate 2%; otherwise skip. A simple two-rule 4%/2% configuration is also supported. All numbers are examples only.

Risk-based sizing uses the loss budget divided by estimated risk per unit, adjusted for effective contract specifications, estimated costs and lot rules; enforce capital, margin and independent risk limits. Valid estimated entry and initial stop on the execution instrument are prerequisites for risk-based sizing; a reward-to-risk condition also requires valid estimated reward/target and risk/stop values before entry. Do not infer reward-to-risk or profitability from missing values; a higher ratio is not evidence of higher win probability. Required unavailable or invalid sizing inputs must not silently lead to an ordinary false-condition fallback that authorizes an entry. Skip affected entry when required inputs cannot be verified. Calculate protective configuration before sizing that depends on it; reject circular dependencies. Record evaluated conditions, matched rule, available capital/equity basis, requested amount or risk budget, final quantity and restrictions. Conditional sizing does not authorize adding to an open position. Limits do not guarantee maximum realized losses due to gaps, slippage and costs.

**Future:** Advanced volatility-targeted sizing, Kelly criterion, portfolio risk allocation, dynamic leverage management, pyramiding, multi-leg margin offsets and advanced optimization.

## 8.7 — Stop-Loss, Take-Profit and Trailing Stop-Loss

**Classification: MVP v1 Partial.**

**Approved design:** Fixed and calculated protective levels; configurable independently by direction; initial protective rules may be conditional. Protective exits operate independently of ordinary completed-candle entry/exit conditions. Enable or disable individual mechanisms explicitly, subject to applicable mandatory restrictions. Risk sizing requires valid initial stop distance.

| Mechanism | Supported methods (where valid) |
|---|---|
| Stop-loss | Fixed price, points, percentage, ATR multiple, indicator output, previous candle, lookback structure, supported calculated expression |
| Take-profit | Fixed price, points, percentage, reward-to-risk multiple, ATR multiple, indicator output, lookback structure, supported calculated expression |
| Trailing stop | Points, percentage, ATR, indicator output, recent candle structure and step-based trailing |

**MVP v1:** Define multiple prioritized initial stop/target configurations using the common condition builder. First satisfied rule selects the applicable configuration; explicit fallback or no eligible entry when necessary. Example: ADX >= 30 AND favourable trend uses 2 ATR stop and 4R target; else ADX >= 20 uses 1.5 ATR stop and 3R target; else 1 ATR and 2R. R is initial price-risk distance per unit. Compute valid initial levels before reward-to-risk-dependent sizing, prohibit circular dependencies, validate on correct side of entry and applicable tick/specification rules.

Trailing may activate immediately, after a favourable price move or when a supported condition is met. A trailing stop tightens in the favourable direction, never loosens due to subsequent calculations. Support multiple break-even and profit-locking adjustments; if several applicable valid adjustments compete, use the most protective stop. Example long entry 500, initial stop 490; at 510 move stop to 500, at 520 move stop to 510, at 530 move stop to 520. Nominal break-even/profit protection is not guaranteed realized break-even/profit after gaps, slippage and costs.

Use actual execution-instrument observations for price-based protection. Distinguish pre-entry estimate from actual confirmed simulated fill; reconcile levels according to configured fixed-price or distance basis after fill, without invalidating required risk controls silently. Monitor during applicable execution periods, including outside entry windows. Do not invent missing prices, equate trigger with fill, or use future candle information to activate/adjust a stop retrospectively. If stop and target are both reached within one historical candle, apply separately approved historical execution ambiguity rules (do not infer an unobserved intrabar price sequence). Record initial levels, changes, activation and trigger observations, requests and confirmed outcomes. Full-position exits only for the new builder; actual execution sequencing and recovery remain subject to later execution portions and accepted safeguards.

**Future:** Partial profit booking, multiple partial targets, multi-leg protective adjustments and advanced portfolio hedging.

## 8.8 — Trading Schedule and Time-Based Conditions

**Classification: MVP v1 Partial.**

**Approved design:** Flexible fixed-time and exchange-session-relative scheduling, using the verified calendar and instrument restrictions approved in Portion 5. Scheduling controls entry eligibility and independently scheduled exit requests, not guaranteed fills.

**MVP v1:** Select weekdays, all eligible days, expiry days only or exclude expiry days using actual applicable contract expiry records, not assumed weekdays. Multiple valid non-overlapping entry windows; fixed IST times, minutes after actual opening or before actual closing, entry cutoff, scheduled exit, holding duration in time, completed candles or trading sessions, expiry/contract-specific cutoff. Validate windows against actual applicable regular/special/shortened sessions. Intraday requires a mandatory session-exit rule; positional may hold overnight where eligible, with optional scheduled exits and applicable mandatory contract restrictions. Entry restrictions shall never disable protective exits. Monitor existing positions when entry windows are closed. If scheduled exit is not executed, retain actual position state, report failure and apply approved recovery rules.

Use the common condition builder for multiple prioritized conditional schedules, with first satisfied rule selecting the entry windows, subject to stricter session and instrument restrictions. Example: favourable trend and ADX >= 25 allow 09:30–14:45; else ADX >= 20 allow 10:00–12:00; otherwise block new entries. Times and thresholds illustrative. Changing eligibility does not automatically close positions. Required unavailable conditions must not create unsupported entry eligibility.

Support maximum holding duration, cooldown after exit or stop-loss, daily trade count, consecutive-loss restrictions and expiry-day-specific schedules. Cooldowns work with approved re-entry rules. Count confirmed simulated entries, not signals or rejected requests. Use applicable session boundaries for daily counts. Coordinate loss restrictions with 8.9. Use historical simulated time for historical tests; not wall-clock time. Scheduled exits may be independent of primary candle timeframe, subject to available chronological execution observations. Never use subsequent observations to satisfy an earlier event retrospectively. Record requested scheduled event times, actual trigger times and execution outcomes. Server-side scheduling continues independently of browser navigation/closure.

**Future:** Economic/earnings-event scheduling, news-driven restrictions, multi-timezone strategies and external event triggers.

## 8.9 — Strategy-Level Risk Management

**Classification: MVP v1 Partial.**

**Approved design:** Independent strategy-level risk restrictions in addition to position-level protective exits. Configure individual limits and conditional restrictions. The most restrictive applicable limit prevails; conditional position sizing cannot override a risk restriction. Do not assume any loss limit guarantees the maximum possible realized loss.

**MVP v1 controls:** Maximum daily loss (amount or percentage); maximum overall loss relative to initial capital; maximum drawdown from peak equity; daily profit target (amount or percentage); maximum daily trades; maximum consecutive losing trades and losing days; maximum risk per trade; maximum capital allocation per trade; minimum estimated reward-to-risk ratio; maximum daily profit retracement. Controls are individually configurable subject to mandatory safety requirements, with explicit units, measurement bases, thresholds and applicable response. Use actual realized/unrealized P&L and applicable costs for equity-based controls. Distinguish initial capital, current equity, available capital, daily/session reference and peak equity. Measure daily controls by applicable exchange session and count confirmed entries. Overall loss and drawdown are distinct: an activity with initial 100,000, peak 120,000 and current 108,000 has +8% overall return but 10% peak-to-current drawdown. Preserve peaks, counters and restrictions on pause/resume and browser closure; do not reset drawdown on resume.

**Responses:** Block new entries while continuing protective monitoring; request closure and suspend entries; suspend until next eligible session subject to all restrictions; suspend until explicitly manually resumed and revalidated; terminate activity after addressing open positions. Requests do not guarantee closure. Historical activity recovery/termination policies are set before execution; no discretionary decisions with later historical knowledge. Do not allow resume to bypass applicable risk limits. Record breaches, matched restrictions, requested action and actual outcome.

**Conditional restrictions:** Use supported market and risk-state conditions with the common builder. Multiple applicable risk limits may overlap; most restrictive applicable restriction prevails rather than first-match allocation semantics. Example normal maximum allocation 4%; two consecutive losses cap 2%; 5% drawdown cap 1%; 10% drawdown blocks entry. Values illustrative. Daily profit protection supports configured activation profit, peak daily profit, maximum retracement and applicable action. Example peak daily profit 5,000 and permitted 30% retracement gives threshold 3,500 once active; trigger at/below threshold, not a promise of realized profit retained. Do not treat unavailable required risk state as permission to enter.

Logical precedence of restrictions: system safety (data validity, eligibility, execution availability), strategy-level risk, position-level protection, ordinary strategy conditions, sizing/entry authorization. This is not a final detailed event sequencing algorithm; never let entry restrictions disable legitimate exits. Detailed execution sequencing and ambiguous observations remain for later portions.

**Future:** Shared-capital portfolio risk, cross-strategy exposure, correlation analysis, VaR, advanced stress testing and portfolio hedging.

## 8.10 — Strategy Parameters and Optimization Readiness

**Classification: MVP v1 Partial.**

**Approved design:** Separate reusable named parameters from strategy logic; optional for simple rules (direct values still allowed). A parameter may be referenced wherever a compatible configurable value is required, including multiple conditions, indicator instances, entry/exit, sizing, protection, schedule and risk. Changing a parameter affects its references in the applicable new configuration, not unrelated indicators, saved results or active sessions.

**MVP v1:** Named parameter, optional description, data type, default, valid range/choices, increment where meaningful, optimization eligibility. Types: whole number, decimal, percentage, Boolean, predefined choice and time. Validate compatible types, ranges and cross-parameter constraints; e.g. fast EMA period < slow EMA period where required by that particular strategy, positive stop distance, applicable allocation caps. Save reusable named parameter sets for the same strategy logic; parameter sets are not strategy templates. Permit overrides for a new activity, validate the resulting effective values before start and record exact strategy revision, resolved values and data references. Changes do not mutate existing activities or historical results. Named sets and overrides cannot bypass mandatory safety constraints.

Allow eligible parameters to specify optimization search ranges/increments or candidate choices. Identify invalid combinations and exclude them from eligible candidate sets; recognize that candidate count grows with the product of possible values. Preserve approved M9.8 walk-forward and research boundaries, chronological training/validation/testing separation as applicable, reproducibility and prevention of future leakage/overfitting. Highest historical profit alone does not establish a robust strategy. Optimization results do not overwrite an original strategy or automatically deploy a new configuration. This is optimization readiness in the builder, not approval of a new optimization engine; detailed optimization/strategy comparison belongs to Portion 13 and accepted existing methodology remains authoritative.

**Future:** Advanced Bayesian/genetic optimization, AI-assisted selection and automatic regime-dependent parameter adaptation. No template system.

## 8.11 — Unified Strategy Builder Without Templates

**Classification: MVP v1.**

**Approved design:** One common no-code strategy builder, one authoritative definition format and one common strategy execution framework. Users create strategies directly through conditional statements with indicators as operands, not through predefined strategies. The existing SMA and PivotBoss strategies are dummy development/validation strategies; retire them from the user-facing product and do not retain or migrate their dummy results as a product requirement. Newly created strategies replace them. No legacy compatibility mode, duplicate strategy catalogue, parallel legacy execution option or separate template implementation. Do not build strategy templates in MVP v1 or Future unless a later explicit design decision changes this scope. No built-in/personal templates, catalogue, import, sharing or marketplace.

All user-created strategies are saved and editable through the common builder. Existing approved duplication of a user-created saved strategy remains an ordinary management operation using the same builder; it is not a template system. Retain named parameter sets (values for one strategy logic) and chart/indicator preference facilities where previously approved; these are not strategy templates. Indicator building blocks remain available regardless of whether a strategy named for that indicator ever exists.

Retain suitable existing candle processing, strategy lifecycle/feedback, execution, risk, backtesting, replay and walk-forward infrastructure. Adapt or replace dummy-dependent tests with equivalent coverage of the common framework, without weakening accepted research and execution safeguards. Existing dummy implementations may be removed once their dependencies are addressed under approved implementation scope; no separate legacy path is required. Preserve genuinely required future user strategy and activity results. This decision expressly supersedes template requirements in 8.1 and legacy dummy-strategy preservation requirements discussed in 8.4/8.5 and elsewhere in Portion 8; the final consolidated text reflects this. No current file/result deletion or protected Git operation is authorized by this specification.

## 8.12 — Strategy Validation and Human-Readable Review

**Classification: MVP v1 Partial.**

**Approved design:** Automatic configuration validation and an automatically generated, complete, understandable summary of actual configured rules. No additional manual approval or independent review procedure is introduced. Distinguish valid strategies from currently executable strategies and strategies that produce no trades.

**MVP v1:** Validate automatically during editing and on the server before saving as usable. Check mandatory fields, applicable instruments/roles/directions, supported operands/operators and groups, indicator inputs/outputs and warm-up requirements, complete enabled entry/exit rules, sizing and conditional branches, protective calculations, time windows and mandatory schedule constraints, risk restrictions, named parameter types/references/dependencies and execution compatibility. Detect invalid arithmetic, incompatible units, missing references, circular dependencies and unsupported capabilities. Explain contradictory/unreachable conditions where reliably detectable; do not claim complete logical verification. Distinguish errors (prevent valid save/start; draft save allowed), warnings (inform without blocking unless mandatory restriction violated) and information (e.g. warm-up requirement). Selecting a message navigates to the relevant field. A zero-trade result is not proof of invalidity.

Generate a summary directly from the actual strategy definition and relevant effective values: identity, instrument roles/timeframe/style/direction, all enabled entry/exit groups and grouping, sizing methods/conditional order/fallback, protective rules, schedules, risk limits and named parameters. No separate manually maintained interpretation that can drift from the real rules. Illustrative descriptions are not user-facing template configurations.

Three automatic validation levels: (1) strategy configuration completeness/internal consistency, (2) activity readiness for applicable instruments, data coverage/warm-up, capital, margin and simulation capabilities, and (3) runtime validity of data, conditions, risk and execution prerequisites at the actual decision time. A valid saved strategy may be ineligible for an activity. Server validation prevents UI bypass. A failed runtime input must not manufacture a signal or execution. Retain accurate state and actionable diagnostic reasons.

**Future:** Advanced logical analysis, automatic correction, AI diagnostics and formal verification.

## 8.13 — Strategy Creation Testing and Reliability

**Classification: MVP v1 Partial.**

**Approved design:** Normal development testing of the shared strategy framework: functional and numerical unit testing, integration, browser, negative, reproducibility and regression testing. At least six distinct scenarios per category across twelve categories (72 minimum). The examples below specify coverage of approved behaviours; implementation may organize tests differently and add necessary cases. No extra independent review or manual development gate. Do not use dummy strategy retention as a requirement; internal test fixtures are allowed, not user-facing templates or separate executable product strategies.

| Category | Minimum scenarios | Coverage examples |
|---|---:|---|
| Strategy creation/edit/save | 6 | Empty builder; navigation preserves edits; incomplete draft; valid save; independent copy; edit while running preserves original revision |
| Instrument selection/direction | 6 | Same-stock signal/execution; index-to-option; index direct execution rejected; dynamic expiry/strike selection; fixed open-contract identity; short eligibility |
| Condition evaluation/grouping | 6 | Greater-than state; strict crossover; crossunder; AND; nested OR/AND; arithmetic and unavailable data |
| Indicator/candle reference | 6 | Known indicator calculation; configurable output; multiple instances; warm-up; previous candle offset; highest/lowest excluding current |
| Entry/exit/re-entry | 6 | Long entry; short entry; simultaneous conflict; no additional position; fresh versus repeated re-entry; rejected entry/failed exit preserves actual state |
| Conditional sizing | 6 | Fixed quantity; fixed capital; equity/available-capital distinction; risk budget; prioritized 4%/2% rule; margin/lot/quantity and invalid inputs |
| Protective exits/trailing | 6 | Initial fixed/derived levels; target; conditional initial protection; trailing activation/no loosening; competing break-even adjustments; ambiguous historical triggers |
| Schedule/cooldown | 6 | Multiple windows; holiday/special session; actual expiry day; market-relative cutoff; duration/cooldown; missed scheduled exit retains position |
| Strategy risk | 6 | Daily loss; overall versus peak drawdown; consecutive losses; daily profit retracement; most restrictive conditional cap; suspension/resume counters |
| Named parameters/sets | 6 | Reference reuse; independent unrelated values; valid override; type/range constraints; invalid candidate exclusion; reproducible resolved values |
| Validation/invalid configurations | 6 | Missing mandatory field; unsupported output; incompatible units; circular dependency; configuration vs readiness failure; valid no-trade result |
| Consistency/reproducibility | 6 | Same-input rule parity; actual fills distinguished from signals; deterministic repeat; future candle changes do not alter prior decisions; accepted replay/WFA safeguards; no user-facing dummy/template/parallel path |
| **Total** | **72** | Minimum distinct scenario coverage; not a test-count ceiling |

Identical strategy definition, parameter values, observations and initial state across supported environments must yield identical rule evaluations and strategy signals. Simulated fills and P&L may differ under different execution observations, costs and conditions; differences must be explainable and not hidden. Verify no future information leakage, valid warm-up, authoritative execution state, numeric calculations, missing-data behaviour, protective monitoring and risk restrictions. In particular, conditional allocation must apply the selected rule rather than add multiple allocations; simultaneous long/short signals block entry; a trailing stop cannot loosen; daily loss restrictions block new entries without disabling protective exits; a strategy edit cannot change a running activity. Adapt existing tests for the retirement of dummy strategies; preserve equivalent accepted execution, replay, research lineage, walk-forward and paper trading coverage. Use internal controlled fixtures as needed; no requirement to retain dummy user results.

**Future:** Large-scale performance benchmarking, advanced randomized strategy testing and formal logical verification.

### Portion 8 — Repository comparison and implementation boundaries

Repository `kanasu-01/kanasu-trading-system`, branch `m9-v1-research-platform`, verified HEAD `7651eff7971b244c7459ec4e4894c1c4736ea0ba` and canonical predecessor blob `557cd74de4ad4d829e87177360aa79978a091720`. The following is static inspection, not evidence of runtime readiness.

| Existing source / test area | Design implication |
|---|---|
| `core/strategies/base_strategy.py` | Parameterized base lifecycle, warm-up, execution feedback and diagnostics are useful common foundations. |
| `core/strategies/strategy_factory.py` | Hardcoded SMA/PivotBoss mapping and registered research procedure constraints need dependency-aware adaptation to the common builder; preserve accepted research authority and lineage semantics, not separate dummy execution. |
| `core/strategies/sma_crossover_strategy.py` | Dummy SMA uses greater-than/less-than with position state, not strict crosses-above/below. Retire dummy strategy per 8.11; verify both condition semantics and authoritative feedback with new fixtures. |
| `core/strategies/pivotboss_swing_strategy.py` | Existing dummy state-machine code; not a validated user-facing strategy. Retire per 8.11 after dependencies addressed. |
| `core/strategies/strategy_runner.py` | Candle processing, warm-up and ordered feedback useful for common runtime; no general condition builder established. |
| `api/application_catalog.py` | Current catalogue exposes only SMA, RELIANCE/NSE, 5m/15m. Replace dummy strategy catalogue and extend supported selections according to approved portions, not via parallel catalogue. |
| `core/config/backtest_config.py` | Existing initial capital, timeframe, strategy parameters and date range; broader declarative configuration and revision/effective values need development. |
| `core/risk/risk_manager.py` | Existing fixed-fractional risk sizing, current-equity path and maximum allocation limit; conditional sizing, short/derivative margin and broader requirements not established. |
| `core/risk/stop_loss_manager.py` | Existing long structure stop and tick rounding; common conditional protection, targets/trailing and short support need implementation verification. |
| `tests/backtest/`, `tests/execution/`, `tests/risk/`, `tests/research/`, `tests/runtime/`, `tests/walk_forward/`, `frontend/tests/` | Relevant existing test files for execution, risk, lineage, parity, WFA and application state identified. Extend/adapt with equivalent coverage and run normal tests; file existence does not establish pass status. |

Public design references discussed: Chartink visual scanner condition builder (primary interface reference), Screener.in readable queries, TradingView strategy conditions and inputs, Tradetron visual condition logic and QuantConnect research/execution separation. These are conceptual references only, not mandatory libraries, paid services or commitments to match every external feature. No additional market research was performed during consolidation; exact external claims are not acceptance requirements. The new strategy builder, conditional calculations, historical margin model and runtime compatibility remain unimplemented/unverified by this work. No application code changed, no dependency installed, no runtime tests executed, no stored results deleted. The three persistent Project control documents `KANASU_PROJECT_CONTEXT.md`, `KANASU_AUTOMATION_RUNNER_PROTOCOL.md` and `M9_4_INDEPENDENT_REVIEW_PROMPT.md` remain unavailable through earlier retrieval attempts; verified live canonical design and Global SOP registry blob `606ebadeeb9c296662491c26a204608bfa9efb6a` used as available controls. This is product design only, not M9.5 implementation or evidence of independent M9.4 audit completion. Separate human approvals for staging, commit and push; prior canonical bytes unchanged. No protected Git operation authorized by this append itself.

### Portion 8 completion status

13 approved decisions: 1 MVP v1 (8.11), 12 MVP v1 Partial; 72 minimum functional validation scenarios. Functional design approved; publication and implementation remain separate. Following verified append-only publication, cumulative product design comprises 8 of 20 portions (40%) and 111 approved decisions (5 MVP v1, 101 MVP v1 Partial, 5 Future). Next design portion: Strategy Management.

# Portion 9 — Strategy Management

**Scope and objective:** Provide one centralized Strategies workspace for user-created strategies, their revisions, parameter sets, qualification and associated research/simulated trading activities. Reuse the common no-code strategy builder and authoritative strategy definition approved in Portion 8. Preserve the instrument selection, data provenance, research lineage, activity isolation and security requirements approved in Portions 1–8. Do not introduce a strategy template system, separate strategy execution engine, user-facing legacy dummy-strategy management or actual market orders in MVP v1. Live trading and its performance presentation remain Future. Examples discussed during design are illustrative, not required default trading strategies, qualification thresholds or evidence of profitability.

## 9.1 — Strategy Management Workspace with Eligibility and Performance Summaries

**Classification: MVP v1 Partial.**

**Approved design:** A single Strategies workspace shall allow the user to create, view, edit and manage saved user-created strategies, inspect paper trading eligibility and view separate performance summaries for historical backtesting, forward testing, paper trading and, when separately introduced, live trading. Use the same builder for new strategies, edits and independently editable copies. No strategy templates, public strategy catalogue, marketplace or separate legacy dummy-strategy management facility. The workspace is a management list with concise performance information, not a second detailed results system.

**MVP v1:** Display each strategy's name, category, market and instruments, primary timeframe, intraday/positional trading style, long/short/both direction, configuration validity, current revision, creation and last-modified dates, associated running activities, paper trading eligibility and reason, and separate historical backtest, forward test and paper trading performance summaries. Provide total, valid and draft summaries, search, filters (including paper eligibility), sorting and responsive access to management actions. Create Strategy opens the common empty builder; View opens saved configuration and human-readable rules; Edit uses the same builder; Rename changes its display name; Duplicate makes an independent copy; Delete follows approved safeguards; Revision History, Parameter Sets and Activity History open their corresponding details. Detailed behavior follows 9.2–9.7. Distinguish saved strategy configuration status from the status of individual running activities; a saved revision 3 may coexist with an activity using revision 2. A strategy definition is not a running activity.

**Performance summaries and navigation:** Display net P&L, net return, maximum drawdown, completed trade count and win rate where valid and available. Separate summaries are directly clickable and open the selected strategy's corresponding backtest results, forward test results or paper trading performance page with the applicable result context. By default show the latest completed result for the current strategy revision in each environment, identifying its period and configuration; access earlier runs/revisions through the relevant detailed results. Ongoing forward or paper performance may be shown separately with a clearly identified as-of time and provisional status. Distinguish no results, unavailable data and actual zero returns. Do not represent earlier-revision results as current-revision performance, aggregate unrelated runs misleadingly or combine simulated and actual trading profits. Detailed metrics, including profit factor and risk-adjusted returns, remain subject to the corresponding results portions. Do not duplicate financial calculations or the authoritative results store.

**Paper trading eligibility:** Display Eligible (applicable qualification requirements satisfied for the identified revision/configuration), Not eligible (requirements not satisfied, with reason), Not assessed (no applicable assessment established), Reassessment required (previous assessment no longer applicable, e.g. relevant revision/parameter change) or Unknown (authoritative eligibility cannot presently be verified). These are presentation states mapped to authoritative qualification records, not a new qualification policy or replacement outcome model. Clicking eligibility explains applicable assessment, evidence and outstanding requirements. Never infer eligibility from positive returns or manually assign eligibility. Qualification is distinct from immediate operational readiness; data, instruments, capital/margin and other mandatory readiness checks still apply. Preserve accepted qualification and qualified-paper-campaign semantics. Eligibility, viewing results and navigation do not initiate execution. Detailed qualification criteria remain governed by previously approved requirements and the relevant later portions.

**Future:** Separate live trading performance summaries with direct navigation to actual trading results once separately approved and implemented; advanced folders, custom tags, collaborative strategy management and customizable workspace layouts. No live trading column, menu or inactive placeholder in MVP v1. Strategy templates and marketplaces are not required, including in Future unless explicitly superseded under 8.11.

## 9.2 — Strategy Editing and Revision Management

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Maintain one permanent strategy identity with identifiable immutable saved execution-affecting revisions. Saving a material change automatically creates a new revision, without requiring user-managed version control. All revisions belong to the same strategy, not separate main-list entries. Preserve earlier revisions and their results. Edit through the common builder with draft editing and approved Save/Discard/Stay behavior. Saving an unchanged configuration does not create a duplicate revision.

**Revision boundaries:** Strategy name, description and category are metadata changes, not new execution-affecting revisions. Entry/exit conditions, indicator parameters in strategy rules, signal/execution instrument rules, primary strategy timeframe, position sizing, stop-loss/target/trailing rules, trading schedule, risk-management rules and default strategy parameter values require a new revision when changed. Activity-specific settings such as historical test dates and initial simulation capital are recorded with the particular activity instead of creating unnecessary strategy revisions. Named parameter-set changes follow 9.5. Preserve exact effective execution configuration independently of mutable display metadata.

**History, comparison and restoration:** Inspect any saved revision, its human-readable conditions/settings and associated results. Compare selected revisions and identify differences in their configuration; distinguish associated qualification state from the trading logic itself. Restore an earlier configuration by saving a new revision with the restored rules (e.g. restore revision 2 after revision 4 as revision 5), never by deleting or overwriting later history. Assess applicability of earlier qualification evidence under authoritative rules; restoration does not automatically confer paper trading eligibility.

**Activity isolation and concurrency:** Permit editing while an earlier revision is in use. Historical backtesting, forward testing and paper trading continue with the exact original revision, effective parameters and activity configuration. Saving a new revision cannot silently change existing positions, protective levels, trading rules or risk restrictions. Detect concurrent changes across browser tabs/devices; do not silently overwrite unsaved modifications, following previously approved conflict and Save/Discard/Stay safeguards. Display current-revision eligibility and identify any activity using an older revision. Changed execution logic cannot automatically inherit an earlier revision's qualification. Preserve qualification evidence, original result context and authoritative research lineage.

**Future:** Advanced branching/merging, collaborative editing, sophisticated revision comparison and live trading deployment rules when separately approved. No separate template or manual version-control workflow.

## 9.3 — Strategy Duplication, Archiving and Deletion

**Classification: MVP v1 Partial.**

**Approved design and MVP v1 — Duplicate:** Duplicate the current or a selected earlier user-created strategy revision into a new independent strategy identity, with independent revision history. Copy the selected trading conditions, instrument rules, indicator parameters, conditional sizing, protective rules, schedule, risk rules, named parameters and applicable parameter sets. Open the copied configuration in the same builder for independent editing. Do not copy previous revision history, backtest/forward/paper results, running activities, orders or positions; no automatic inheritance of qualification or paper eligibility. Duplication is ordinary strategy management, not a template or alternate strategy system.

**Archive:** Hide archived strategies from the ordinary list and make them accessible through the Archived filter. Preserve saved definition, revisions, parameter sets and associated research/activity results. Do not permit new activities from archived strategies. Allow restoration. If an activity is running, warn before archiving and retain visibility of that activity in its respective workspace. Archiving does not stop or otherwise modify running activities.

**Delete and recover:** Confirm recoverable deletion and move the strategy to Deleted Strategies rather than immediately erasing required records. Deleted strategies are excluded from ordinary selection and cannot start new activities; allow recovery. Block deletion when running activities, unresolved simulated orders or open positions exist. Resolve such activities explicitly in their appropriate workspaces, not by silently stopping or closing them through strategy deletion. Permanent deletion is irreversible and requires explicit confirmation and dependency/retention validation. Permit only removal that safely preserves required research and execution records. Do not automatically permanently delete after an arbitrary retention period in MVP v1.

**Retention:** Strategy deletion must not automatically delete genuine associated research results. Result deletion is managed separately in the relevant result workspace, respecting lineage and qualification dependencies. Retain immutable definitions/revisions and other references required to reproduce historical results. Preserve applicable execution and activity history. The retirement of existing dummy strategies and dummy results under 8.11 is a separate implementation requirement; this decision is not authorization to delete repository files or stored results now.

**Future:** Bulk management operations, configurable automatic retention policies and advanced storage management.

## 9.4 — Strategy Organization, Search and Filtering

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Integrate search, organization, filtering, sorting and favourites into the Strategies workspace rather than provide a separate strategy discovery system. Search by full or partial strategy name. Allow multiple simultaneous filters by market/exchange (NSE/BSE where supported), instrument type, instrument, trading style, trading direction, primary timeframe (approved eight timeframes), strategy category, valid/draft configuration status, paper qualification presentation status (9.1), activity running/not running, testing history (backtested, forward tested, paper traded, not tested) and management status (ordinary, archived, deleted). Reflect supported instruments and actual records, not unsupported options. Archived/deleted records appear through respective filters rather than the default list.

**Performance filtering:** Select historical backtesting, forward testing or paper trading as the explicit performance source. Allow user-configurable minimum net return, maximum drawdown, minimum completed trade count and minimum win rate, together with eligibility and configuration filters. Apply only to the identified result selection, revision and effective configuration. Do not silently mix environments or use missing results as zeros; missing/unavailable metrics cannot satisfy a numerical threshold. All threshold examples are illustrative and are not qualification criteria or strategy recommendations.

**Sorting and favourites:** Sort by name (ascending/descending), creation date, last modification date, net profit/loss, net return, maximum drawdown, win rate and completed trade count (appropriate ascending/descending order). Default sort: most recently modified. Performance sorting identifies source environment, revision and result period; missing results are not zero. Mark/unmark favourites and filter favourites; persist the preference without changing strategy revision, rules or qualification. Search, filtering and sorting never change strategy configuration or initiate execution. Keep result period, parameters and environment identifiable; no automatic recommendation based on a profitability sort.

**Future:** Advanced folders, custom tags, saved filter configurations, natural-language search and automated strategy ranking.

## 9.5 — Strategy Parameter Set Management

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Apply 8.10 named typed parameter definitions, validation, ranges/choices/increments and cross-parameter constraints. Manage multiple user-created named parameter sets within one parent strategy logic, rather than duplicating strategies for each parameter combination. No predefined parameter sets or strategy templates. Provide Create, View, Edit, Rename, Duplicate, Compare, Delete and Select as default. A default set is the preferred configuration for new activities, not a change to already-running activity parameters. Expose editable values and actual validation errors. Parameter sets remain linked to their parent strategy.

**Revisions and compatibility:** Editing parameter values creates a new identifiable parameter-set revision; renaming is metadata-only. Changing underlying execution-affecting strategy rules/default parameter definitions follows 9.2. Deletion removes the set from future selection but retains immutable values and references required by existing activities/results. Selecting a different set affects only the selected new activity. Changes to optimization search ranges must not rewrite previously executed research configurations. Revalidate existing sets against new strategy revisions before reuse; identify missing/incompatible values rather than silently substituting defaults. Validate all effective values and mandatory constraints at activity start; no parameter set or override can bypass mandatory safety requirements.

**Performance and qualification:** Link individual parameter configurations to their exact strategy revision, actual effective values, testing environment and original results. Allow parameter-specific performance summaries and direct links to detailed historical, forward and paper results where available. Preserve result context and 9.1 separation/missing-data requirements. Eligibility is associated with applicable revision and effective configuration under existing qualification rules. Higher historical return does not establish eligibility; a modified set does not automatically inherit qualification. Running activities retain original values.

**Future:** Automatic parameter adaptation, AI-assisted parameter recommendations and advanced parameter sensitivity visualization. Detailed optimization and performance comparison are addressed in Portion 13; this does not introduce a second optimization engine or supersede prior walk-forward safeguards.

## 9.6 — Strategy Activity History and Qualification Tracking

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Provide a strategy-specific history of associated historical backtests, forward tests and paper trading activities as an extension of 9.1 summaries. Show activity counts and individual records with filters by environment, strategy revision, parameter set, period and activity status. Navigate directly to the authoritative detailed activity and original result records. Include unique activity identity, strategy identity/revision, effective parameter values, instruments, primary timeframe, testing period, initial capital and applicable costs, activity status, performance summary, data/configuration references and failure/interruption reason where applicable. Identify failed/interrupted/incomplete activities and distinguish their available evidence from valid completed results. Do not duplicate the results store or combine distinct environments.

**Qualification evidence and history:** Expose applicable historical qualification requirements, walk-forward qualification requirements and required evidence/configuration verification using existing authoritative qualification and qualified paper campaign infrastructure where compatible. Explain actual reasons for rejection, insufficient or invalid evidence, absence of assessment or relevant configuration changes. Present the applicable revision and effective parameter configuration; preserve prior qualification assessments when new assessments are performed. A strategy can have both eligible and ineligible configurations. Keep evidence and policy/revision associations intact; eligibility cannot be incorrectly transferred. Qualification is distinct from current operational readiness. Do not introduce thresholds, change qualification policy or weaken existing accepted admission semantics through this display. The exact binding between the common future strategy definition and existing research candidate identity must preserve existing lineage and qualification safeguards.

**Future:** Actual live trading history, advanced research lineage visualization and automated research recommendations.

## 9.7 — Starting Activities from the Strategies Workspace

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Provide shortcuts to historical backtesting, forward testing and paper trading configuration from the strategy list and individual strategy details. Select the saved strategy, revision and compatible parameter configuration and carry that selection to the appropriate existing activity workspace. The destination obtains the authoritative saved configuration, not merely values displayed by the strategy list. Automatically carry strategy identity/revision, selected parameter set/effective values, signal instrument, execution instrument rules, primary timeframe, trading conditions, sizing, protective/risk rules and schedule. Keep activity-specific dates, capital, costs, execution data resolution and other settings in the corresponding configuration workspace. Respect all mandatory strategy constraints and earlier activity-specific requirements.

**Availability and initiation:** Valid saved configurations may configure backtesting and forward testing subject to applicable prerequisites; paper trading additionally requires applicable qualification. Draft, archived and deleted strategies cannot initiate new activities. Explain outstanding qualification requirements and prevent ineligible paper execution. Validate authoritative revision, effective parameters, data, instruments, qualification and operational readiness before starting. Navigation or opening a configuration page never starts an activity. Start only by the user's ordinary explicit Run/Start action in the relevant activity workspace after applicable validation; no separate additional manual approval screen. Prevent bypass by alternate navigation or direct requests. Preserve existing running activities and applicable duplicate-submission protection.

**Future:** Actual live trading shortcuts only when live trading is separately approved and implemented.

## 9.8 — Strategy Management Validation and Safety

**Classification: MVP v1.**

**Approved design:** Minimum 48 functional validation scenarios, in eight groups of six, for the implemented Strategy Management functionality. These are application acceptance requirements, not an extra independent review or procedural approval gate. Reuse or appropriately adapt existing relevant tests and research safeguards rather than duplicate equivalent coverage. Server-side authority for saved configurations, revisions, results and eligibility; genuine results retain original execution context; management operations do not start activities or change running configurations; paper qualification cannot be bypassed; no real market orders in MVP v1.

1. Strategy Management Workspace (6): Newly saved strategies appear correctly; configuration and activity statuses remain separate; paper trading eligibility is accurately displayed; performance summaries match authoritative results; clicking summaries opens the correct results; missing performance data is distinguished from zero.
2. Editing and Revision Management (6): Execution-affecting changes create new revisions; metadata changes do not unnecessarily create revisions; unchanged saves do not create duplicate revisions; previous revisions remain accessible; restoring earlier configuration creates a new revision; concurrent edits do not silently overwrite changes.
3. Duplication, Archiving and Deletion (6): Duplicated strategies have independent identities; previous results and eligibility are not automatically inherited; archived strategies can be restored; deleted strategies can be recovered; deletion blocked for unresolved activities/orders/positions; permanent deletion preserves required historical references.
4. Search, Filtering and Sorting (6): Name search returns correct matches; multiple filters work together; performance filters use selected environment; sorting handles missing values correctly; favourites remain saved after reopening; archived/deleted records correctly separated.
5. Parameter Set Management (6): Named parameter sets can be created/edited; values satisfy constraints; changes create identifiable parameter-set revisions; incompatible sets identified; historical results preserve original values; default selection does not alter existing activities.
6. Activity History and Qualification (6): Activities associated with correct strategy revision; effective parameters accurately recorded; historical, forward and paper results separate; qualification evidence correctly associated; configuration changes cannot improperly inherit qualification; earlier assessments accessible.
7. Activity Shortcuts (6): Selected strategy transfers correctly to configuration page; revision/parameters preserved; draft/archived/deleted strategies cannot initiate new activities; paper qualification cannot be bypassed; operational readiness independently validated; opening configuration pages does not initiate execution.
8. Persistence and Safety (6): Saved records survive logout/restart; running activities unchanged by strategy edits; duplicate requests do not create duplicate records/activities; interrupted saving does not corrupt saved configurations; unauthorized access prevented; no actual market orders in MVP v1.

**Future:** Additional validation for live trading, collaboration and other deferred functionality when introduced.

### Portion 9 — Repository comparison and implementation boundaries

Comparison pinned to development branch `m9-v1-research-platform`, HEAD `e5aa03250f6e506e41d89830822afaba64167517`, canonical predecessor blob `9f3ab3b05046be66b35eb12f0fd354ac8801ced6`; active Global SOP registry blob `606ebadeeb9c296662491c26a204608bfa9efb6a`. Existing source was inspected, not executed. No changes to Portions 1–8 are required by this append.

| Existing evidence | Implication for Portion 9 |
|---|---|
| `frontend/src/App.tsx`, `frontend/src/app/AppNavbar.tsx`: Home, Backtest, Replay, Paper Trading and Portfolio routes/navigation; no dedicated Strategies route. | Implement integrated Strategies workspace and direct activity/result navigation, preserving existing relevant capabilities. |
| `api/application_catalog.py`: static SMA Crossover, NSE/RELIANCE and 5m/15m choices; config projections for Backtest and Paper Trading. | Replace static user-facing dummy catalogue with authoritative user-created strategy selection as approved in 8.11. Do not claim that saved strategies or revision management already exist. |
| `core/strategies/strategy_factory.py`: hardcoded SMA/PivotBoss creation and registered SMA procedure identity checks. | Adapt common strategy framework for approved user-created logic and revision binding without bypassing registered research authority; no parallel legacy user-facing strategy system. |
| `core/research/models/research_catalog.py`: ResearchArtifact, ExperimentSpec and RunAttempt identities, fingerprints, result/evidence references and failure information. | Reuse appropriate research lineage mechanisms when associating strategy revisions and activities. Do not overwrite original result context. |
| `core/research/models/qualification.py`, `core/research/models/qualification_policy.py`, `core/research/qualification_service.py`, `core/research/sqlite_qualification_store.py`: fixed candidate identities, historical qualification decisions, immutable policies, evidence/reason references and persistence components. | Present authoritative qualification information. Existing research candidate identity is not automatically equivalent to a user-facing strategy revision. Preserve applicable policy and evidence binding. |
| `core/research/models/wfa_qualification.py`, `core/research/candidate_wfa_service.py`, `core/research/sqlite_candidate_wfa_store.py`: candidate-bound WFA records, service and store components. | Preserve WFA evidence and qualification safeguards; WFA is not interchangeable with forward testing. No new thresholds under Portion 9. |
| `core/research/qualified_paper_campaign_service.py`, `api/qualified_paper_campaign_application.py`, `core/research/sqlite_paper_campaign_store.py`: qualified campaign/session admission, candidate/configuration authority, history/recovery and persistence components. | Reuse compatible admission and lifecycle facilities; strategy list eligibility is not authorization to bypass authoritative start checks. |
| `core/backtest/performance_metrics.py`: backtest/trade summary and drawdown calculation functions. | Reuse appropriate authoritative calculations; establish compatibility of presentation and environment-specific result semantics in implementation. |
| Existing frontend Backtest/Paper tests, research qualification/policy/catalog/campaign tests and backtest metrics tests identified in repository tree. | Retain or adapt applicable regression coverage; add missing acceptance coverage from 9.8. Test existence is not evidence of runtime success. |

Design references discussed during approval included TradingView saved scripts/inputs and QuantConnect project/backtest management and parameters. These were conceptual comparisons, not mandatory integrations or new dependencies; external claims were not independently reverified during this consolidation. The approved Kanasu requirements govern. Updated Project instructions identify the live Global SOP and canonical product design as authoritative; superseded control-document retrieval requirements are not carried forward. The unified user-created strategy management workspace, persistence, revision handling, result projections and qualification integration remain to be implemented/verified. No code, tests, dependencies, stored results or GitHub branch have been modified by this preparation. No protected Git operation is authorized by this append itself.

### Portion 9 completion status

8 approved decisions: 1 MVP v1 (9.8), 7 MVP v1 Partial; 48 minimum functional validation scenarios. Functional design approved; publication and implementation remain separate. Following verified append-only publication, cumulative product design comprises 9 of 20 portions (45%) and 119 approved decisions (6 MVP v1, 108 MVP v1 Partial, 5 Future). Next design portion: Historical Backtesting Configuration.

# Portion 10 — Historical Backtesting Configuration

**Scope and objective:** Extend the existing Historical Backtesting workspace to configure individual and multiple independent historical simulations using the common saved user-created strategies approved in Portions 8–9. Reuse the common market/instrument, historical data, indicator and research facilities approved in preceding portions. Preserve existing research registration, reproducibility, execution, evidence reuse, qualification, walk-forward and qualified paper campaign safeguards. No second independent backtesting engine, user-facing legacy dummy strategy path, strategy templates or actual market orders in MVP v1. Detailed runtime execution, results and optimization are addressed in Portions 11–13 respectively. Examples and interactive previews discussed during design are illustrative, not required defaults, tariff schedules or evidence of profitability.

## 10.1 — Historical Backtesting Workspace and Configuration Approach

**Classification: MVP v1 Partial.**

**Approved design:** One integrated Historical Backtesting workspace with Configuration, Activities and Results destinations. Extend the existing backtesting application rather than construct another independent engine. The Configuration workspace uses the common strategy definitions, instrument selector and data facilities. Provide seven logical configuration sections: (1) saved strategy, revision and parameters; (2) market and instruments; (3) historical testing period; (4) capital and financial settings; (5) trading costs; (6) execution settings; (7) data availability and validation. Detailed Activities and Results design remains subject to Portions 11 and 12. The workflow is to select the strategy, configure applicable instruments and historical period, configure financial and execution assumptions, automatically validate and then save the configuration or explicitly Run Backtest. No additional manual approval screen or separate strategy creation facility.

**MVP v1:** Keep saved strategy logic (entry/exit conditions, indicator definitions, primary strategy timeframe, instrument selection rules, position sizing, protective exits, schedule and strategy-level risk rules) distinct from activity settings (test dates, initial capital, applicable historical instrument selections, execution resolution, fees, slippage, execution assumptions and dataset references). Retrieve authoritative selected strategy revision and its parameters. Permit only approved configurable parameter overrides; do not silently override mandatory strategy constraints. Activity-specific configuration changes do not create strategy revisions. Allow configuration persistence, automatic validation and explicit execution initiation; saving, loading and navigating do not start execution. Preserve exact effective configuration, revision, parameter values and data references for each submitted backtest. Integrate the Strategies workspace shortcuts approved in 9.7.

**Future:** Advanced shared-capital portfolio simulation, distributed computation and sophisticated experiment configuration facilities beyond approved research infrastructure.

## 10.2 — Strategy Revision and Parameter Selection

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Select a valid saved strategy revision, with earlier revisions available subject to the applicable management and readiness rules. Choose its saved default values, a compatible named parameter set or permitted per-backtest overrides. Display the selected parameter source, effective values and any differences from the saved source; permit reset to that source. Only parameters explicitly defined as configurable by the strategy creator may be overridden. Use the common builder to change non-configurable trading rules; do not modify the saved strategy merely to conduct a historical experiment. Validate parameter types, required values, ranges, increments and relationships according to the selected revision and approved strategy constraints. Missing, invalid or incompatible values prevent execution. After completing a backtest, allow the user explicitly to save its effective parameter values as a new named parameter set; never do so automatically. Respect 8.10 and 9.5.

Every submitted backtest records exact strategy identity/revision, parameter-set identity/revision where applicable, effective values, overrides and original configuration references. Later strategy or parameter-set changes do not modify queued/running activities or earlier results. Historical backtesting does not require prior paper trading qualification; qualification is assessed under the applicable existing requirements using eligible evidence. Preserve existing research lineage and prevent implicit transfer of eligibility between configurations.

**Future:** Advanced automatic parameter recommendations and adaptive parameter selection. Multiple explicitly selected parameter combinations are covered by 10.10; optimization and walk-forward analysis remain subject to Portion 13 and accepted existing research safeguards.

## 10.3 — Historical Instrument and Universe Selection

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Use the common instrument selection facility (Portion 5) to select one instrument, multiple compatible instruments, a saved group, verified historical index constituents or an entire supported eligible segment. Preserve market/exchange/segment and canonical instrument identities, group and membership references, listing/delisting/expiry eligibility and applicable historical contract specifications. Allow actual historical membership as the preferred basis for historical index research, and explicitly selected fixed-list snapshots. Warn that using present-day constituents over older periods may introduce survivorship bias. Use verified historical membership episodes, including inclusion/removal dates, and disclose unavailable or insufficient membership evidence; never invent membership records or claim a current list is historically accurate. Preserve existing registered-study universe semantics.

**Independent testing:** MVP v1 tests each compatible instrument independently using the selected strategy. Each test has its own initial simulated capital, positions, orders, risk counters and results. For example, three independently tested stocks at ₹1 lakh initial capital each do not constitute a ₹3 lakh shared-capital portfolio. Compare separate results without representing combined profits as shared-portfolio performance. Segment-wide and group testing are conditional on verified historical eligibility, membership and data coverage. Display actual eligible population and exclusions rather than assume that every listed symbol can be tested.

**Signal and execution roles:** Preserve approved distinct signal/execution instruments, fixed or rule-based execution contract selection, and applicable strategy constraints. Examples include equity signals with corresponding equity, futures or options execution, and index signals with eligible futures/options execution. An index is not directly tradable. Use contract expiry, strike, lot size, multiplier and tick specifications applicable at the historical decision time; resolve dynamic contracts without future information and retain actual resolved execution identity throughout any open position. Use execution-instrument prices, quantity and costs for P&L. Selecting an instrument must not silently change a saved strategy's execution rules.

**Future:** Shared-capital portfolio backtesting, simultaneous multi-instrument strategies, dynamic fundamental screening and cross-instrument capital allocation.

## 10.4 — Historical Testing Period and Warm-up Data

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Select custom start/end dates, last month/3 months/6 months/1 year, last 3/5/10 years, current calendar year or all available historical data. Resolve relative selections to exact dates at submission and preserve those dates with the effective configuration. Interpret selected start/end as inclusive trading-date boundaries using the applicable exchange timezone and trading calendar. Reject invalid dates and future end dates. Do not silently shorten the requested period. Identify actual listing and contract eligibility, exchange closures/holidays and data availability; distinguish each instrument's applicable historical period in multiple-instrument research.

**Warm-up:** Determine necessary earlier observations automatically from the selected strategy timeframe, effective indicator parameters and initialization/smoothing rules, nested conditions, prior-candle references and lookbacks. A maximum indicator period alone need not be sufficient, especially for recursive indicator initialization. Obtain compatible preceding data through the common market data facility; identify unavailable/insufficient warm-up and attempt approved retrieval. Do not manufacture candles or initialize with future data. Warm-up initializes calculations/state but does not generate simulated trades or trading profits; measure performance only within the actual test period. Show required history and readiness information to the user. Do not allow unverified execution with missing required testing/warm-up data. No new execution may use observations beyond the selected end boundary; open positions at the boundary follow the later approved execution rules in Portion 11. Actual warm-up requirements must be verified against the common indicator implementation, not a fixed illustrative session-count formula.

**Future:** Advanced regime-based historical period selection and automated market-cycle identification.

## 10.5 — Initial Capital, Capital Allocation and Margin

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Require valid positive initial simulation capital for each independent backtest. Retrieve and apply the strategy's approved sizing and conditional allocation rules rather than introduce a conflicting backtest-level sizing system. Distinguish current equity, available capital, fixed allocation amounts and applicable sizing references; support compounding when allocation is based on current equity or available capital as approved in 8.6. Use authoritative current simulated values and not future P&L. Respect strategy limits, minimum lots, quantity increments, tick sizes, costs and instrument-specific buying power. Fixed quantity that cannot be afforded is not silently reduced; dynamically calculated quantity may be reduced only within approved sizing, margin and risk rules. Skip unaffordable minimum quantity and record reason. Existing positions remain subject to protective and margin requirements; detailed margin shortfall and forced liquidation behavior remains for Portion 11.

**Instrument-specific capital:** Equity delivery purchase requires full purchase value and applicable costs; intraday equity requires applicable margin and costs; futures require applicable contract margin and costs; long options require premium times applicable quantity plus costs and additional settlement requirements where applicable; short options require applicable risk-based margin and costs. Respect historical lot sizes, multipliers and settlement requirements. No arbitrary uniform leverage multiplier, unsupported short execution or unlimited buying power. Use verified historically applicable exchange and relevant broker margin requirements where available. If unavailable, permit an explicitly selected, documented, defensible estimated margin model for exploratory research. Clearly identify estimated results; do not represent them as historically verified or automatically treat them as qualification evidence. If neither verified margin nor an approved valid estimation model is available, prevent affected execution. Actual historical margin data coverage remains an implementation prerequisite, not an assertion of availability.

**Accounting:** Maintain independent initial capital, current equity (including applicable realized/unrealized P&L), available capital, used/reserved margin for positions and applicable orders, realized P&L, unrealized P&L, transaction costs and margin utilization. Margin reservations are not expenses or trading losses. Preserve effective financial assumptions and distinguish verified from estimated inputs. Do not count profits from independent backtests as a single shared account.

**Future:** Shared-capital portfolio margin, multi-leg margin benefits, collateral management, advanced financing models and comprehensive broker-specific historical margin reconstruction.

## 10.6 — Brokerage, Taxes and Transaction Costs

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Calculate realistic net trading performance using separate applicable Indian-market brokerage, securities transaction tax (STT), exchange transaction charges, SEBI turnover charges, GST, stamp duty, depository participant charges where applicable, applicable clearing/settlement charges and other applicable transaction levies. Personal income tax and capital gains tax calculations are outside this transaction cost model. Support centrally managed reusable brokerage and charges profiles through Settings, selectable in a backtest. Maintain effective-date-based schedules for individual components; choose applicable schedule based on historical simulated transaction date, exchange, segment, product type and transaction side. Do not apply current rates retroactively as historically verified rates. The applicable rates, bases, effective dates and source coverage must be verified at implementation; example rates or simplified calculator assumptions from design are not tariffs.

**Modes:** Prefer verified historical charges by default; support a selected specified charge profile for what-if research, custom documented estimated charges and explicit zero transaction costs for theoretical gross-performance research. Disclose unavailable historical charge information; do not silently assume zero. Clearly identify estimated/zero-cost assumptions and do not automatically qualify such results as verified paper trading evidence. Preserve exact effective schedules and financial identity with every submitted run rather than allowing later tariff changes to alter past results.

**Calculation and accounting:** Apply each cost to its applicable charging basis (per executed order, turnover, transaction side, quantity, premium or settlement value as applicable), caps and statutory rounding. Partial executions must not duplicate per-order brokerage charges. Report gross P&L, brokerage, statutory charges, total transaction costs and net P&L separately. Slippage is a distinct execution-price adjustment, not a second deduction when already incorporated in fill prices. Extend the existing economic policy and research identity facilities rather than create redundant cost systems.

**Future:** Automatic tariff synchronization, comprehensive international fee models and advanced broker-specific financing charges.

## 10.7 — Slippage and Historical Execution Price Assumptions

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Support user-selected deterministic fixed percentage, fixed points per unit, fixed number of ticks and explicit zero-slippage research modes, with separate entry and exit settings. Apply adverse adjustment by default (higher buy price/lower sell price), using applicable historical tick size and price restrictions. Respect order types and limits; a limit order must not fill at a worse price than its limit. If a modelled price is incompatible with available execution evidence, follow the approved fill model rather than silently invent an observed market price. Detailed gap, partial fill, order type and intrabar ambiguity rules remain subject to Portion 11. Distinguish theoretical/estimated assumptions and do not represent modelled fills as actual executions.

**Signal versus execution:** Ordinary signals arise from completed strategy candles. The next eligible execution observation may differ from the signal price; apply the selected slippage assumption to the applicable execution reference price, not automatically to the earlier signal price. Distinguish price movement before execution from the additional modelled slippage. Do not use a future observation to produce an earlier signal. Preserve signal price/time, execution reference price/time, applicable model and values, simulated fill price, estimated slippage impact and separate fees. Do not deduct slippage twice when already reflected in execution price.

**Future:** Volume-dependent slippage, historical bid/ask spread modelling, advanced liquidity and market-impact calculations and automatic calibration from actual executions.

## 10.8 — Execution Data Resolution

**Classification: MVP v1 Partial.**

**Approved design with clarification:** The same saved strategy timeframe, indicator definitions, ordinary signal evaluation and trading rules apply in historical backtesting, forward testing, paper trading and future live trading. Finer execution data does not introduce a different strategy timeframe or ordinary trading logic. Historical execution and protective monitoring use compatible finer observations; current forward/paper activities (and separately approved future live trading) may use eligible incoming market observations for execution/protection. Differences in available observations, liquidity, simulated fills and costs may produce different results, not different strategy definitions. Preserve 5.7, 6.4, 8.4 and 8.13. Chart viewing timeframe remains independent.

**MVP v1:** Prefer one-minute historical execution resolution for each of the eight approved primary strategy timeframes (1m, 3m, 5m, 10m, 15m, 30m, 1h, 1d) where verified compatible data exists. Ordinary conditions remain evaluated only on completed candles of the selected strategy timeframe. Applicable protective exits and execution monitoring can use finer observations without waiting for the next primary candle closure. Offer explicit compatible alternative resolutions no coarser than the primary timeframe, respecting session/calendar alignment and aggregation rules. Explain increased ambiguity with coarser execution data. If selected one-minute data is missing, attempt approved historical retrieval; never silently substitute coarser data. A user-selected alternative requires applicable readiness and qualification checks. Process observations chronologically without future leakage, preserve actual strategy timeframe, execution resolution, datasets and assumptions. One-minute OHLC does not establish price sequence within the minute; unresolved ambiguity rules remain for Portion 11. Do not use finer-resolution data to change the ordinary signal timeframe between environments.

**Future:** Second-level/tick-level historical execution data and historical order-book reconstruction.

## 10.9 — Historical Data Validation and Backtest Readiness

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Automatically verify the selected strategy revision, effective parameters, historical instrument eligibility and contract specifications, testing period/calendar, required strategy and execution data, indicator warm-up, data integrity, applicable corporate actions/adjustment basis and execution prices, historical membership evidence, financial configuration (capital, margin, costs, slippage) and compatible supported execution rules/order types before execution. Show actionable readiness status and reasons; mandatory failures block execution. Preserve approved configuration, readiness and runtime validation distinctions (8.12). Stored complete authorized data can support historical research without an active broker connection.

**Integrated local-first recovery:** Check existing verified stored data, identify required missing instruments and date/range/resolution requirements (including warm-up), attempt retrieval through the configured authorized common data provider, download only missing required data where practical, validate and persist recovered data using Portion 6 facilities and revalidate readiness. Do not introduce a separate market-data store or require separate workspace navigation for routine recovery. Successful recovery does not initiate a backtest. Distinguish missing observations from verified legitimate non-trading/no-trade periods, closures/holidays and ineligible instrument periods. Do not fabricate candles, substitute instruments/resolutions silently, conceal gaps or use future information. Preserve verified dataset and effective configuration references so later corrections cannot silently alter earlier research results.

**Multiple-instrument readiness:** Assess each proposed instrument independently, showing ready, recoverable missing data, unavailable/ineligible and applicable reasons. The user may explicitly proceed with only the ready subset subject to existing registered-study requirements and lineage preservation; record excluded instruments and reasons, preserve the intended population and never report a partial study as complete testing of the original universe. No silently dropped trials or unverified required data authorizing execution.

**Future:** Automated secondary-provider reconciliation, advanced anomaly detection and sophisticated data quality scoring.

## 10.10 — Single and Multiple Backtest Configurations

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Provide one common backtest configuration facility for a single instrument/period/parameter configuration, multiple independent instruments, multiple historical periods, multiple compatible saved parameter sets and combinations of these dimensions. Show the proposed configuration count and preview individual combinations before submission; for example three instruments × two periods × two parameter sets gives twelve proposed independent tests. Actual eligible trial population depends on historical eligibility, membership episodes, data coverage and existing registered-study semantics. Preserve the complete planned set of configurations, validated eligibility and exclusion reasons. Reuse existing registered research studies, trials, research jobs, evidence reuse and reproducibility facilities where compatible; retain failed, excluded and interrupted trials rather than remove them from research history. No second backtesting engine or alternative unregistered bypass of applicable research requirements.

Each independent test maintains separate capital, positions, orders, risk counters, parameters and results; simulated capital is not actual funding and multiple runs are not a shared-capital portfolio. Display number of proposed tests and identify excessive workloads before submission; respect available server resources. Queuing, concurrency and resource management remain for Portion 11. Multiple testing of explicitly selected configurations is distinct from optimization, which searches configurations according to specified objectives. Do not automatically select a winner or treat the best historical return as evidence of future suitability. Preserve accepted walk-forward and overfitting safeguards; detailed optimization is for Portion 13.

**Future:** Distributed computing, adaptive experiment scheduling and advanced optimization algorithms beyond existing approved functionality.

## 10.11 — Saving and Reusing Backtest Configurations

**Classification: MVP v1 Partial.**

**Approved design and MVP v1:** Save named reusable backtest configurations with optional description, strategy identity/revision, parameter set and effective overrides, instruments/universe, historical periods, initial capital, margin assumptions, charge profiles, slippage, execution resolution, simulation settings, multiple-test combinations and creation/modification timestamps. Provide save, load, edit, rename, independently duplicate, delete and load-from-result actions; saved settings populate the existing configuration workspace. Reusable backtest configurations define research circumstances, not trading logic; no strategy templates or second strategy creation system. Deleting/editing reusable settings must not alter immutable effective configurations, required references, queued/running activities or earlier genuine results.

**Two distinct reuse modes:** Reproduce original backtest using the original strategy revision, effective parameters, exact dataset, date boundaries, financial assumptions and compatible execution software; if exact reproduction is unavailable, explain why without claiming equivalence. Alternatively run a new backtest using saved settings with explicitly selected changes or updated data. Do not silently replace original data with later corrections during reproduction. Preserve exact resolved configurations and references per activity; revalidate data, strategy/parameter compatibility and other prerequisites before execution. Loading, duplicating, editing or saving never automatically runs a backtest.

**Future:** Configuration import/export, collaborative configuration sharing and advanced experiment scheduling.

## 10.12 — Backtest Configuration Validation and Safety

**Classification: MVP v1.**

**Approved design:** At least 72 functional validation scenarios across the following 12 categories (six per category). Validate the full path from user interface through authoritative server validation to the effective engine configuration. Reuse or extend applicable existing tests instead of duplicating them. These are application acceptance requirements, not a separate independent review or development approval procedure. Preserve previously approved execution, research, data integrity and qualification safeguards, including the real-order prohibition.

| Category | Six minimum scenarios |
|---|---|
| Configuration workspace | Required sections available; saved strategies retrieved correctly; strategy/activity settings separate; mandatory input validation; invalid configurations cannot execute; saving does not initiate execution. |
| Strategy revision and parameters | Correct revision retrieved; compatible sets offered; permitted overrides applied accurately; parameter constraints enforced; overrides leave original strategy unchanged; exact effective values preserved. |
| Instrument and universe selection | Single selection correct; multiple selections generate independent configurations; historical membership correctly applied; fixed membership limitations disclosed; signal/execution identities distinct; historical derivative contract eligibility validated. |
| Testing period and warm-up | Custom/relative ranges resolve correctly; exchange timezone/calendar respected; required warm-up correct; no warm-up simulated trades; unavailable historical periods identified; no execution uses observations beyond test boundary. |
| Capital allocation and margin | Positive initial capital required; separate capital per test; strategy sizing preserved; correct historical margin selection; estimated margin disclosed; insufficient capital/minimum lot constraints enforced. |
| Transaction costs | Correct brokerage; correct statutory charging bases; historical effective-date schedules; segment/side differences; custom/zero-cost assumptions identified; gross/net P&L reconcile with costs. |
| Slippage | Percentage calculation; point calculation; tick model respects historical ticks; independent entry/exit settings; order price constraints respected; no double deduction. |
| Execution resolution | One-minute preferred where available; strategy timeframe unchanged; incompatible resolution rejected; finer observations do not change ordinary signal timing; no silent resolution substitution; actual execution resolution preserved. |
| Historical data readiness | Required datasets/warm-up verified; missing data identified; recovered data validated; closures distinguished from missing data; partial-universe exclusions recorded; unverified required data cannot authorize execution. |
| Multiple backtest configurations | Accurate combination counts; correct individual configurations; independent capital/configuration isolation; excessive workloads identified; registered lineage preserved; excluded/failed/interrupted trials identifiable. |
| Saving and reusing configurations | Save/restore; independent duplicates; edits do not modify results; deletion preserves required history; retrieve original settings from results; exact reproduction distinct from new research. |
| Security, integrity and reliability | Server-side validation cannot be bypassed; duplicate submissions do not create unintended backtests; queued configurations immutable; saved settings survive restart; existing qualification safeguards effective; no actual market orders. |

### Portion 10 — Repository comparison and implementation boundaries

Read-only comparison at branch `m9-v1-research-platform`, HEAD `e0f884ac8807db4f6d56a86c9bfea4af8a12aa6d`, tree `5347f8fb35971a20dbb2a379d8cf2c3f620e15ff`, canonical predecessor blob `767da9cb854602c4ff7a7ab6645f1aadeaec8b2f`. Global SOP registry blob `606ebadeeb9c296662491c26a204608bfa9efb6a` verified. No existing Portion 10 section at this baseline. Existing code inspection establishes component presence and observed configuration constraints, not completed implementation or passing tests for the approved new functionality.

| Existing component | Observed state and approved extension |
|---|---|
| `frontend/src/pages/BacktestPage.tsx`, `api/models/backtest_models.py`, `core/config/backtest_config.py`, `api/application_catalog.py` | Existing instrument/timeframe/strategy selectors, dates, initial capital, timezone, SMA-specific parameter inputs and limited catalogue. Extend for user-created revision/parameter selection, seven configuration sections, independent universe configurations and validated reusable settings. Retire the dummy-specific product path under 8.11 rather than maintain parallel execution. |
| `core/config/backtest_economic_policy.py`, `core/research/backtest_financial_configuration.py`, `core/execution/brokerage_model.py` | Versioned economic identity, fixed brokerage rate/cap and simplified turnover tax/rounding exist. Extend for strategy-controlled sizing, defensible historical/estimated margin, detailed applicable Indian-market charges and effective-dated profiles; maintain complete research financial identity. |
| `core/config/execution_config.py`, `core/execution/slippage_model.py` | Existing percentage-based adverse buy/sell model and enable flags. Extend for points/ticks, entry/exit settings and validated execution-resolution configuration. Detailed fill semantics remain for Portion 11. |
| `core/market_data/historical_coverage.py`, `core/market_data/historical_retrieval.py`, `core/research/successor_historical_retrieval.py` | Historical coverage/missing-range detection, local-first retrieval and validation foundations exist. Integrate approved common data infrastructure, session/contract eligibility, warm-up, multiple-instrument readiness and explicit recovery/exclusions. |
| `core/research/models/registered_study.py`, `core/research/registered_study_registration.py` | Existing study revisions, trials, jobs, parameter variants and membership episodes. Reuse approved lineage, eligibility and evidence reuse semantics for combined configurations; actual membership episode counts need not equal simple illustrative Cartesian count. |
| `core/research/models/backtest_run_manifest.py`, `core/runtime/backtest_runtime.py`, `core/research/backtest_research_orchestrator.py` | Existing dataset/configuration fingerprints, effective parameters, financial/execution settings and backtest runtime foundations. Extend for complete saved strategy/revision, effective configurations and exact reproduction versus new research; preserve accepted execution and research protections. |
| Existing backtest, API, execution, market-data and research tests | Relevant test suites exist; reuse/adapt with equivalent coverage as needed, especially for dummy strategy retirement. No test execution or new test results established during design consolidation. |

Public design references discussed: AmiBroker independent instrument backtests, configurable ranges and analysis projects; TradingView strategy properties, slippage and Bar Magnifier; QuantConnect parameters, historical warm-up, universe management, buying power and fee models; AlgoTest and Indian broker/exchange charge/margin practices. Conceptual references only; external claims and specific historical tariff/margin coverage have not been independently reverified during consolidation and are not acceptance requirements. Actual applicable rates, historical coverage, instrument eligibility and execution-model compatibility require verification during implementation. The approved current GitHub SOP and canonical design are the authoritative controls; no superseded procedure or additional approval gate is introduced. No application code, tests, dependencies, stored results or GitHub branch have been modified by this preparation. No protected Git operation is authorized by this append itself.

### Portion 10 completion status

12 approved decisions: 1 MVP v1 (10.12), 11 MVP v1 Partial; 72 minimum functional validation scenarios. Functional design approved; publication and implementation remain separate. Following verified append-only publication, cumulative product design comprises 10 of 20 portions (50%) and 131 approved decisions (7 MVP v1, 119 MVP v1 Partial, 5 Future). Next design portion: Historical Backtesting Execution.

---

# Portion 11 — Historical Backtesting Execution

**Scope and objective:** Extend the existing Kanasu historical backtesting and common strategy/execution facilities to execute the configurations approved in Portion 10. Preserve the approved strategy revision, effective parameters, primary timeframe, instrument roles, risk rules, market data and research lineage. Use historically applicable instrument, exchange, session, financial and settlement information. Preserve existing research registration, evidence reuse, reproducibility, walk-forward and qualified paper campaign safeguards. No independent legacy/dummy strategy execution path, strategy templates, unnecessary second backtesting engine or actual market orders in MVP v1. Examples and interactive demonstrations discussed during design are illustrative, not mandatory prices, quantities, trading schedules, tariff schedules, margin percentages or concurrency defaults. Detailed result presentation and optimization belong to Portions 12 and 13.

## 11.1 — Common Chronological Execution Engine

**Classification: MVP v1 Partial.**

**MVP v1:** Extend the existing common strategy and risk engine, strategy runner, trade execution engine, historical runtime and research orchestration facilities. Use the same strategy definition/revision, effective parameters, primary timeframe, ordinary signal and risk semantics in historical backtesting, forward testing and paper trading, subject to approved activity-specific execution settings and eligibility requirements. Historical backtesting uses historical observations and simulated execution; forward testing uses current observations and simulated execution; paper trading uses current observations and a simulated account. Do not rewrite the strategy for another activity. Different observation availability, execution conditions, simulated fills and costs may produce different financial results; do not conceal those differences. No requirement to introduce separate servers or four independent engines.

Initialize the independent activity from its immutable configuration, historical datasets and initial simulation capital. Process required pre-period warm-up without generating trades. Advance simulated market time in chronological order; process eligible outstanding orders, positions, protective monitoring and risk requirements; evaluate ordinary strategy conditions on completed primary-timeframe candles; generate and validate new order requests, process eligible simulated executions under the approved timing, fill, slippage and cost models, update account/position/order state and deliver execution feedback. Preserve research evidence and apply approved end-of-period handling. The detailed timing and priority safeguards in 11.2–11.11 govern this sequence; no observation can authorize an earlier event. Identical inputs, applicable software/model versions and initial state shall produce identical strategy evaluations and deterministic historical outcomes. Each independent simulation maintains isolated state. Run computations as quickly as safely available resources permit; simulated market time is independent of elapsed real time and visual replay speed. Viewing or changing replay speed must not change trades or financial results.

**Future:** Actual broker execution through the common architecture, subject to separate future approval and applicable safeguards.

## 11.2 — Signal Timing and Order Execution Eligibility

**Classification: MVP v1 Partial.**

**MVP v1:** Distinguish signal generation, order submission, order eligibility and simulated execution. Ordinary entry and exit conditions use completed candles of the primary strategy timeframe. Market orders execute at the next eligible tradable observation, not retrospectively at the price that generated the signal. Where the closing observation and next opening observation share a timestamp, distinguish their event order: a signal generated by the completed candle may be eligible on the subsequent opening observation, not on the already-consumed closing observation. For example, a signal produced at 10:00 by a completed 15-minute candle may use the opening of the subsequent one-minute execution candle if eligible, without using its later high, low or close in the signal. Record signal reference and actual execution reference separately. Apply approved slippage and costs.

Monitor already-active stop-losses, targets, trailing stops and scheduled exits at the approved execution resolution, without waiting for another ordinary strategy candle. Before execution, recheck relevant instrument eligibility, session/schedule, order validity, capital, margin, risk and applicable restrictions. Reject, cancel or otherwise handle ineligible requests according to their actual order rules. No execution before order creation/activation, on stale or unsupported prices, or outside the authorized historical period. An intraday entry signal at the final market closure does not authorize a retrospective fill or automatic carry into a prohibited later session. Positional pending orders may survive sessions only under applicable validity and strategy rules. Protective orders already active before a movement are distinct from newly created orders. Apply 11.3–11.5 and 11.7 for detailed order behaviour.

**Future:** Advanced exchange/network latency modelling and configurable order transmission delays.

## 11.3 — Supported Order Types and Simulated Fills

**Classification: MVP v1 Partial.**

**MVP v1:** Support market (MKT), limit (L), stop-loss market (SL-M) and stop-loss limit (SL) orders, where supported by historically applicable exchange/instrument/product restrictions. Market orders use the next eligible execution reference. Buy limits cannot execute above their limit; sell limits cannot execute below their limit. Stop-market orders activate a market order when the trigger is reached; gaps may cause worse execution than the trigger. Stop-limit orders activate a limit order after the trigger and may remain unfilled, including when the market gaps beyond the executable limit. Triggering is not execution. Preserve triggered state and applicable validity; do not require a previously triggered stop-limit order to trigger again. Validate appropriate trigger/limit relationships and supported order types. Do not silently replace unsupported types. Respect historical tick sizes, price constraints, eligible market observations and approved slippage without violating limit prices. A stop price is not a guaranteed fill price; do not fabricate prices incompatible with the available evidence and approved fill policy.

**Limit confirmation:** Offer configurable price penetration and price touch assumptions. Recommended default: require trading at least one applicable tick beyond the limit (below a buy limit or above a sell limit); price touch is an explicitly selected alternative. Reaching the confirmation threshold makes the order eligible under the model, not evidence of actual queue position or actual market execution. Retain the effective confirmation assumption. Use available chronological evidence, gap-aware references and the conservative ambiguity policy in 11.4; no hindsight price improvement or worse-than-limit execution. The approved sufficient-liquidity quantity assumption in revised 11.6 applies; price confirmation is not a percentage-based volume restriction.

**Order defaults:** Market for ordinary entries and exits; stop-market for protective stop-loss; limit for profit target; dynamically updated effective protective stop for trailing stop. Defaults remain subject to historical restrictions and applicable approved strategy settings. Record actual order type, trigger/limit values, fill evidence and execution assumptions.

**Future:** Exchange queue-position reconstruction, iceberg orders, advanced multi-leg orders and order-book-based fill simulation.

## 11.4 — Intrabar Price Ambiguity and Execution Priority

**Classification: MVP v1 Partial.**

**MVP v1:** Historical OHLC does not determine the exact sequence of intrabar prices, even at one-minute resolution. Use established chronological evidence first; do not override it with an assumed price path. Where both already-active stop-loss and profit target are eligible within the same candle and their ordering cannot be established, prioritize the stop-loss conservatively. Where only one is eligible, process that order under its approved fill rules; where neither is eligible, retain the position. Handle gaps under the applicable order rules. Stop-loss priority is a conservative simulation convention, not proof of actual historical sequence, and cannot manufacture a fill or override a limit restriction. A triggered but unfilled stop-limit order does not itself close the position. Where execution cannot be defensibly established, record uncertainty rather than inventing an execution.

For entry and exit within the same candle, protective orders become effective only after confirmed entry and activation. Do not assume the candle's earlier high/low occurred after entry. Apply a documented conservative assumption only where defensible; otherwise identify unresolved execution uncertainty. For trailing stops, do not use a candle's high to tighten protection and then retrospectively use its low to trigger that revised stop (or the corresponding short-side sequence) without established sequence or a defensible conservative policy. Never apply a stop update retrospectively. Record applicable ambiguity events, affected trades, policy, evidence and assumptions; report counts and affected trade proportions where meaningful. Distinguish resolved conservative assumptions from unresolved execution uncertainty. Preserve applicable research reliability and paper eligibility requirements. Conservative treatment reduces optimistic bias but does not establish exact execution.

**Future:** Tick-level reconstruction, alternative intrabar paths and best-case/worst-case sensitivity analysis.

## 11.5 — Order Lifecycle, Validity and Cancellation

**Classification: MVP v1 Partial.**

**MVP v1:** Maintain a traceable order lifecycle from signal/request and validation through acceptance or rejection, pending/triggered state, confirmed fill, partial execution feedback where applicable, cancellation or expiry. Preserve original order identity, quantity, filled and outstanding quantities, timestamps, relevant prices, status transitions, reasons and associated execution feedback. Positions/trade quantities change only through confirmed simulated fills or applicable authoritative settlement/accounting events, not submission or triggering. A partially filled order retains its outstanding quantity until a further eligible fill, cancellation or expiry. Revised 11.6 governs simulated fill quantity; the lifecycle supports partial-fill accounting but does not require artificial partial-fill generation.

**Validity:** DAY is the default; unfilled quantity expires at applicable session end. Support Immediate or Cancel (IOC) subject to defensible execution evidence: execute the immediately eligible quantity under the approved sufficient-liquidity model and cancel any unfilled remainder after that attempt. Disclose the assumption; do not claim knowledge of actual immediately executable liquidity from historical candles. Support Good Till Cancelled (GTC) as a Kanasu-managed simulated instruction for eligible positional strategies until filled or cancelled, subject to entry windows, contract eligibility and mandatory restrictions. This does not assert native broker/exchange overnight order support. No unauthorized overnight intraday entry orders. Session boundaries, expiry and end-of-test handling remain applicable.

Cancel pending entries when required by validity expiry, permitted entry window closure, contract expiry/ineligibility, mandatory capital or risk restrictions, incompatible/conflicting position or historical test end. Preserve rejected, expired and cancelled orders and reasons in order history even if no trade occurred. Do not automatically cancel necessary protective exits merely because new entries are prohibited. Reserve required capital/margin for accepted pending entries; adjust or release reservations upon execution, cancellation or expiry, preventing double commitment. Revalidate eligibility at execution. See 11.7 for linked exit handling.

**Future:** Good Till Date (GTD), broker-managed persistent orders and advanced order modification instructions.

## 11.6 — Simulated Fill Quantity (Revised and Approved)

**Classification: MVP v1 Partial.**

**MVP v1:** Simulate the entire requested order quantity when applicable execution conditions are satisfied, assuming sufficient liquidity for that quantity. No percentage-based volume participation restrictions and no artificial partial fills based on historical candle volume. The earlier proposed mandatory 5% limit, optional volume-restriction mode and associated volume-based partial-fill simulations are withdrawn and are not MVP v1 requirements. Do not introduce them indirectly through an execution model, a hidden default or order validity. The standard full-quantity model does not imply guaranteed real market fills or known market depth. Explicitly disclose the sufficient-liquidity assumption in results.

Do not manufacture executions where valid tradable market observations are absent. Enforce approved order type, price/trigger/limit, capital, margin, historical lot/tick specifications, instrument eligibility, risk, validity and schedule rules. Preserve the strategy sizing rule: fixed quantity is not silently reduced to make an entry affordable; dynamic sizing can follow the previously approved caps and lot rounding before submission. Retain partial-fill accounting capability for future use and applicable execution feedback: original/confirmed/remaining quantity, individual fill details, weighted average execution price, actual open position quantity, reservations, proportional protection and charges without duplicate per-order brokerage. Protective monitoring begins after confirmed entry quantity is established. Accounting support is not a requirement to generate synthetic partial fills in MVP v1.

**Future:** Volume-constrained execution, liquidity and market-impact modelling, advanced partial-fill simulation, historical order-book and queue-position reconstruction, if subsequently required. No percentage participation default approved.

## 11.7 — Linked Protective Orders

**Classification: MVP v1 Partial.**

**MVP v1:** Automatically manage position-linked stop-loss, profit target and applicable trailing protection using the One Cancels Other (OCO) principle internally. No manual OCO configuration required. Activate configured protective orders following confirmed entry, for the actual open quantity; no activation for unfilled/rejected/cancelled entry with no confirmed quantity. On confirmed full stop-loss execution cancel remaining target; on confirmed full target execution cancel remaining stop; on confirmed ordinary, scheduled or other full exit cancel remaining associated exit orders. Where position quantity is reduced through valid feedback, reconcile protection to the remaining quantity. Associated exit instructions protect the same open position and do not create separate independent sell/buy commitments. Apply equivalent long/short semantics. Updating a trailing stop replaces/updates the existing effective protective stop without loosening it or creating unintended independent exit exposure.

Never execute an exit beyond remaining open quantity or unintentionally reverse a position. Triggered exits are not confirmed executions; appropriately manage protection while exposure remains, including triggered but unfilled stop-limit orders. New-entry restrictions do not disable necessary exits. Competing eligible exits follow chronological evidence and the conservative ambiguity policy in 11.4. Preserve order linkage, activation, updates, cancellations and feedback. No reintroduction of artificial volume restrictions or partial-fill generation.

**Future:** Advanced multi-target exit arrangements and broker-native linked order integration beyond approved strategy functionality.

## 11.8 — Capital, Margin and Financial Accounting During Execution

**Classification: MVP v1 Partial.**

**MVP v1:** Continuously maintain an independent simulated account for each backtest, with initial capital, cash, available funds, reserved funds, utilized margin, position value/exposure, realized and unrealized P&L, incurred transaction charges and current equity. Reconcile these under the applicable instrument, margin and settlement rules; distinguish account equity from available buying power. Use authoritative current simulated state for approved sizing, risk and entry eligibility. Cash delivery equities use funded purchases, holdings and applicable settlement; intraday equities use applicable margin/exposure/P&L; futures use applicable margin, contract notional separately and daily mark-to-market settlement; long options use paid premium and current valuation; short options use received premium, margin and liabilities. Do not treat futures notional as invested cash or assume all short option premium is immediately available to trade. Use historical effective-dated specifications, margin, charges and settlement models from Portions 5 and 10, including disclosed estimated models only under their approved restrictions. Do not double count settlements, realized/unrealized P&L, margin, proceeds, costs or slippage already incorporated into fill prices.

Detect margin shortfalls, block new entries and apply the applicable liquidation rules. When mandatory liquidation is required, close the affected position completely at the next eligible execution opportunity in MVP v1, rather than implementing advanced partial liquidation calculations. If no eligible execution exists, retain outstanding exposure and record the unresolved situation. No automatic capital injection, unlimited leverage, reuse of reserved capital or artificial clamping of negative equity to zero. Do not use entry margin or capital restrictions to prevent necessary protective exits. Continue to enforce approved strategy sizing and risk rules. Preserve accounting events and values sufficient to reconcile results.

**Future:** Advanced partial liquidation, collateral management, cross-position margin benefits and sophisticated financing models. Reliable historical margin and settlement information remains an implementation prerequisite; unsupported models must not authorize unverified execution.

## 11.9 — Trading Schedule, Session Boundaries and Overnight Positions

**Classification: MVP v1 Partial.**

**MVP v1:** Use historically applicable exchange/segment/instrument calendars and trading sessions, including holidays, weekends, verified special continuous sessions (e.g. Muhurat), shortened/extended sessions, changed opening/closing times, interruptions and contract-specific cutoffs. Do not permanently hardcode market times. Apply approved calendar and session scope in Portion 5 (advanced auction/post-market execution remains deferred). Enforce configured entry windows, cutoffs, scheduled exits and risk restrictions using simulated historical time. Distinguish ordinary session closure from unavailable data. Do not use future knowledge of unexpected interruptions to improve strategy outcomes.

Intraday strategies require a mandatory session exit; cancel incompatible pending entries after their permitted window. Initiate square-off at the configured eligible time and execute on the next eligible observation without waiting for another primary strategy candle. If closure fails, retain actual simulated exposure, record failed square-off and attempt closure at the next eligible opportunity; never pretend the position closed at an unavailable price. Positional strategies may hold overnight, over weekends and holidays where permitted, preserving open contract identity, active protection and applicable risk state. Process overnight gaps at the next eligible observation under approved stop/limit and gap rules rather than inventing trades during closure. Neither schedule events nor protective triggers guarantee fills. Preserve requested and actual event times and outcomes. Derivative expiry restrictions apply to both styles.

**Future:** Advanced auction-session execution modelling and detailed broker-specific automatic square-off policies.

## 11.10 — Derivative Contract Expiry and Settlement

**Classification: MVP v1 Partial.**

**MVP v1:** Distinguish contract selection, tradable position exit and final settlement. Respect historically applicable expiry dates, last tradable times, listing/lot/multiplier specifications, settlement obligations and order restrictions for each actual contract. Never continue ordinary trading in an expired contract; expire/cancel incompatible outstanding orders at applicable cutoffs. Reuse approved strategy expiry-related scheduling for mandatory exits before expiry, on expiry day or a configured earlier eligible trading day/time. Where supported and configured, allow applicable cash settlement. Scheduled exit is not a guaranteed fill. Equity shares have no ordinary derivative contract expiry.

For cash-settled futures and options, apply the historically applicable official final settlement values, contract quantities/multipliers, applicable exercise/expiry treatment and charges. Do not use an arbitrary last traded option price as final exercise value. For supported ordinary cash-settled index options, calculate applicable intrinsic value (call: positive difference of final underlying settlement value over strike; put: positive difference of strike over final underlying settlement value; otherwise zero), reconcile paid/received premium and applicable settlement costs without double counting. Respect the applicable historical exercise and settlement rules, including zero-value expiries. Preserve exact contract, settlement reference, obligation and accounting event separately from ordinary market fills. If required data or applicable settlement semantics cannot be established, identify the unsupported/unresolved situation rather than manufacture settlement.

For physically settled derivatives, require an applicable pre-expiry exit rule in MVP v1. If the exit fails, record the actual physical delivery/receipt or other applicable settlement obligation and unresolved exposure; do not convert it into fictional cash settlement or claim successful ordinary closure. Prevent affected unresolved results from automatically qualifying for paper trading. Apply the historically applicable settlement type rather than assuming all contracts use the same rules. Full physical delivery accounting is deferred. No silent transfer of positions between contracts: close original contract through eligible execution, retain its P&L and charges, evaluate a new entry under strategy rules, resolve the eligible new contract at that time and open only if authorized. Changing ATM or expiry selection never replaces an existing position. Advanced automated rollover remains Future.

**Future:** Complete physical delivery accounting, automated contract rollover and advanced exercise/assignment management. Historical settlement prices and contract rules require verification during implementation.

## 11.11 — Open Positions at the End of a Backtest

**Classification: MVP v1.**

**MVP v1:** Default to retaining ordinary open positions in the final recorded backtest state and valuing them using the applicable eligible observations within the selected period. Ending a research period does not itself generate a strategy exit. Provide an explicit activity configuration option to close all positions by a scheduled liquidation instruction within the testing period, subject to eligible execution; identify such fills as end-of-backtest exits rather than strategy exits. No retrospective fill at an unavailable closing price, or execution using observations beyond the authorized period. If liquidation fails, retain the remaining position and disclose the outcome. Existing mandatory intraday square-off, margin liquidation and derivative settlement obligations take precedence; distinguish ordinary retained positions from failed mandatory exits and unresolved settlement obligations.

Cancel outstanding simulated order quantities at the testing boundary and preserve final order states/reasons. Preserve remaining positions, valuation basis and time, realized/unrealized P&L and final equity. Include open-position valuation in final account equity, total account return and equity-based drawdown. Unfinished trades do not enter completed-trade count, win rate or completed-trade profit factor; realized P&L follows applicable accounting rules. Do not silently omit open exposures from account performance, count prospective closing charges as already incurred, or count unrealized amounts twice. Exact result presentation belongs to Portion 12. Retained final state is a historical record, not an ongoing current trading activity.

## 11.12 — Backtest Execution Management and Progress Monitoring

**Classification: MVP v1 Partial.**

**MVP v1:** Run server-side historical activities independently of the browser. Navigation, refresh, closing browser, logout or client disconnection must not cancel backtests; restore authoritative activity status on reopening. Explicit cancellation is a distinct action. Show queued, preparing, running, finalizing, completed, stopping, cancelled, failed and interrupted activity states as applicable; these are understandable user-facing statuses, not replacements for existing authoritative job/evidence semantics or strategy qualification states. Report progress based on actual processed work and relevant stages; do not mark completed before successful execution and result preservation. Monitor independent runs and batches. Keep queued/running configuration immutable and preserve job/attempt lineage.

Reuse/extend the existing durable research queue, claimed job execution, registered-study and evidence reuse facilities. Manage bounded concurrency based on server capacity/configuration, queue excess work and protect active market data, forward testing and paper trading from resource starvation. No mandatory numerical worker count approved. Permit individual/batch cancellation, preserve completed independent results, distinguish incomplete work and safely record cancellation requests and actual outcomes. Preserve diagnostic reasons. Retry transient operational failures safely within existing/applicable bounded retry rules, without duplicate jobs or unintended duplicate results. Reuse exactly matching verified evidence only under existing approved conditions. Recover interrupted activities by restarting from original immutable configuration where appropriate; no requirement for checkpoint-based continuation. Unexpected server/service interruption is not successful completion; restore actual durable state and follow recovery procedures. No promise of execution while the server is unavailable.

**Future:** Distributed processing, advanced job scheduling, checkpoint-based resumption and automatic computing resource scaling.

## 11.13 — Execution Failures and Research Result Integrity

**Classification: MVP v1 Partial.**

**MVP v1:** Distinguish normal trading outcomes from simulation failures. Profitable, loss-making and zero-trade simulations can be valid if applicable validation succeeds. Rejected unaffordable entries, unfilled limits and normal cancellation/expiry are ordinary recorded trading outcomes, not automatically application failures. Missing required historical data, unexpected indicator calculation errors, financial reconciliation failure or other invalidating conditions must not create reliable-looking results. Block invalid execution or stop affected simulations safely. Do not mark completed if required results cannot be preserved. Preserve existing approved distinctions between normal outcomes, deterministic invalidity, transient operational failure, persistence/integrity failure, cancellation and interruption.

**Diagnostic severity:** Information for normal events; warning for disclosed limitations or assumptions (e.g. conservatively resolved intrabar ambiguity) that do not themselves invalidate reliable execution; critical error for failures preventing reliable continuation or result validation. Warnings alone need not stop otherwise valid work; do not downgrade mandatory validation errors to warnings. Preserve affected strategy revision, instrument, activity/order/position identity, historical event time, reason, relevant financial state, last successfully processed observation, recovery attempts and outcome as applicable. Show understandable explanations and technical troubleshooting records without secrets.

Independent batch failures need not terminate unrelated valid simulations; shared failures affecting authoritative integrity or reliability must stop affected work under existing safeguards. Preserve completed results, failures, exclusions, cancellations and interruptions accurately; never represent incomplete batches as complete planned studies. Retain incomplete/invalid results for diagnosis where appropriate, clearly labelled, and do not use them as complete performance evidence or to bypass qualification. Retry with original lineage and a separately recorded attempt. Preserve approved registered-study, evidence, walk-forward and paper eligibility semantics; a valid completed backtest is not automatically eligible evidence for paper trading.

**Future:** Advanced automated root-cause analysis and execution anomaly detection.

## 11.14 — Backtesting Execution Validation and Safety

**Classification: MVP v1.**

**Approved minimum validation:** Functional, integration and regression testing of all thirteen execution decisions and common safeguards. The following fourteen groups contain six minimum validation scenarios each (84 total); reuse/extend applicable existing tests rather than needlessly duplicating them. These are acceptance requirements, not executed tests or evidence of completed implementation.

| Validation group | Six minimum scenarios |
|---|---|
| Common execution engine | Chronological observation processing; warm-up without trades; common strategy semantics; deterministic identical inputs; replay speed independence; isolated independent test state. |
| Signal and execution timing | Completed-candle ordinary signals; next eligible market observation; protective monitoring at execution resolution; no pre-creation execution; execution-time risk/capital checks; session-end signal eligibility. |
| Order types and fills | Market execution; limit prices and confirmation; stop-market gaps; stop-limit pending state; slippage/tick compliance; unsupported order rejection. |
| Intrabar ambiguity | Established chronology first; ambiguous eligible stop/target conflict prioritizes stop; no retrospective same-candle entry/exit; no retrospective trailing stop; no invented unsupported fills; ambiguity traceability. |
| Order lifecycle | Accurate status transitions; DAY expiry; IOC validity; simulated positional GTC; cancellation rules; reservation release/reconciliation. |
| Simulated fill quantity | Eligible full requested quantity; no percentage volume restriction; no artificial volume-based partial fills; historical lot compliance; no fabricated fills without valid market observations; applicable partial-fill accounting feedback. |
| Linked protective orders | Activation after confirmed entry; stop cancels remaining target on full exit; target cancels remaining stop on full exit; ordinary/scheduled exits cancel associated protection; quantities reconcile; trailing updates/competing exits cannot unintentionally reverse positions. |
| Financial accounting | Cash/capital/margin reconciliation; realized/unrealized P&L accuracy; instrument accounting and settlement; margin shortfall blocks entries; eligible mandatory liquidation; no duplicate charges/settlement proceeds. |
| Trading schedule | Historical calendars; entry windows/cutoffs; intraday square-off; positional holdings across sessions; overnight gaps; failed square-off retains/reports exposure. |
| Derivative expiry | Historical expiry dates; eligible configured pre-expiry exit; cash-settled futures use applicable settlement values; option expiry calculations; physical obligations not concealed; no silent rollover. |
| End-of-backtest treatment | Open positions retained by default; eligible optional liquidation; final equity includes open valuation; unfinished trades excluded from completed-trade metrics; boundary order cancellation; no post-boundary execution. |
| Execution management | Browser-independent execution; restored persistent activity state; resource-controlled concurrency; individual/batch cancellation; safe interrupted-run recovery; retries without unintended duplicate results. |
| Failure handling and research integrity | Valid normal losses/zero trades; warning/critical distinction; critical failure stops affected simulation; independent completed results preserved; diagnostic records/lineage retained; incomplete results cannot bypass qualification. |
| Security and regression | Server safeguards cannot be bypassed; running configurations immutable; existing evidence reuse remains valid; existing walk-forward/paper qualification safeguards remain effective; unauthorized execution access prevented; no actual market orders. |

Use independently calculated expected financial results, chronological boundary and negative cases, deterministic repeat runs with identical inputs and applicable software, and integration from submitted configuration to authoritative simulated outcomes and durable records. Financial accuracy and prevention of misleading research take priority over speed. Explicitly verify revised 11.6 rather than the withdrawn liquidity proposal. Preserve accepted tests and equivalent coverage when retiring dummy user-facing paths; internal controlled test fixtures remain permissible. No separate independent review or new manual technical approval gate.

### Portion 11 — Repository comparison and implementation boundaries

Verified baseline: `kanasu-01/kanasu-trading-system`, branch `m9-v1-research-platform`, HEAD `4ef78d320a4ebb545715ff7f75551d69cd006519`, tree `b1e500eac05b8eaad056af1dcdc67615041acf89`, canonical design blob `a056fd22290d6908bcd4fd906463a10939a3b7a1`. Existing 358 files; no prior Portion 11 heading. Governing Global SOP registry retrieved from `kanasu-01/kanasu-sops`, branch `main`, `global/GLOBAL_SOP_REGISTRY.md`, blob `606ebadeeb9c296662491c26a204608bfa9efb6a`. No previous canonical text needs replacement.

| Existing component(s) | Observed foundation and required extension |
|---|---|
| `core/backtest/backtest_engine.py`, `core/runtime/backtest_runtime.py`, `core/strategies/strategy_runner.py` | Existing candle processing, pending signal intents, strategy warm-up/lifecycle, execution feedback and mark-to-market foundations. Extend for approved distinct strategy/execution resolutions, chronological event ordering, schedules, general user strategies and end-boundary semantics; preserve accepted runtime/replay parity and safeguards. |
| `core/execution/trade_execution_engine.py`, `core/execution/order.py`, `core/execution/pending_intent.py`, `core/execution/execution_feedback.py`, `core/risk/stop_loss_manager.py` | Existing order, execution, long-side stop and feedback facilities. Full approved order lifecycle/validity, all order types and permitted directions, linked protection, ambiguity handling, full-quantity model and feedback accounting require verification/extension. Do not infer complete support from filenames. |
| `core/portfolio/portfolio_manager.py`, `core/config/execution_config.py`, `core/execution/slippage_model.py`, `core/execution/brokerage_model.py` | Existing cash/position/equity/P&L state and simplified percentage slippage/brokerage foundations. Extend to approved historical instrument-specific margin, settlement, reservation, financial and charge models; no artificial volume-constrained fills. |
| `core/research/research_job_queue.py`, `core/research/claimed_research_job_executor.py`, `core/research/backtest_research_orchestrator.py`, `core/research/successor_backtest_research_coordinator.py` | Existing durable atomic claim authority, bounded worker pool, cancellation checkpoints, preparation/execution, result/evidence and failure classification foundations. Preserve authoritative job and research semantics; extend activity monitoring, resource safeguards, supported recovery/cancellation and integrity handling. No replacement queue required. |
| `core/backtest/backtest_result.py` and existing backtest, execution, portfolio, runtime, risk and research tests | Existing trade/bar records, equity curve and relevant test suites. Extend outcome records and applicable tests for approved requirements. Detailed result interface belongs to Portion 12. No test execution established by this comparison. |

Public design references discussed: QuantConnect LEAN order timing, fill models, accounts, scheduling, contract expiry and jobs; TradingView broker emulator, Bar Magnifier, limit confirmation, order links and open-trade reporting; NautilusTrader common event-driven execution; AmiBroker trade delays and independent simulations; NSE/NSE Clearing and Indian broker order validity, schedules and derivative settlement; Backtesting.py conservative ambiguity treatment; Backtrader and Zipline volume participation concepts (the proposed volume-based model was rejected for MVP v1); Interactive Brokers OCO concept. These are conceptual comparisons only, not selected dependencies or commitments to reproduce every feature. Specific external claims and dates have not been independently reverified during consolidation and are not acceptance requirements; historically applicable rules and data must be verified during implementation. No new functional choices are made by this consolidation. The necessary interaction of revised 11.6 with IOC/partial-fill accounting is stated explicitly to preserve the approved simplification. No application code, tests, dependencies, stored results or GitHub branch changed during preparation; no protected Git operation is authorized by this append itself.

### Portion 11 completion status

14 approved decisions: 2 MVP v1 (11.11, 11.14), 12 MVP v1 Partial; 84 minimum functional validation scenarios. Functional design approved; publication and implementation remain separate. Following verified append-only publication, cumulative product design comprises 11 of 20 portions (55%) and 145 approved decisions (9 MVP v1, 131 MVP v1 Partial, 5 Future). Next design portion: Historical Backtesting Results.

---

# Portion 12 — Historical Backtesting Results

**Scope and objective:** Extend the existing Kanasu backtesting, common charts, replay, financial statistics and research evidence facilities to present, investigate, preserve and retrieve the outcomes of the historical backtests approved in Portions 10 and 11. Preserve the approved strategy identity, immutable revision, effective parameters, instruments, primary timeframe, execution resolution, historical data, financial assumptions and research lineage. No separate backtesting, replay, financial calculation or research evidence system is required. Detailed strategy comparison and optimization primarily belong to Portion 13. Examples and interactive demonstrations discussed during design are illustrative, not actual research results, required dummy records, fixed chart layouts, numerical thresholds, historical tariff schedules or exact implementation formulas beyond the approved calculation conventions. No actual market orders in MVP v1.

## 12.1 — Historical Backtesting Results Workspace

**Classification: MVP v1 Partial.**

**MVP v1:** Retain the Configuration, Activities and Results destinations within the single Historical Backtesting workspace approved in 10.1. Results provides a list of saved backtests and a detailed page for each selected backtest. Open the Overview by default. Organize the detailed result into seven sections: Overview (key performance and financial information); Performance (financial and statistical analysis, equity, drawdown, period-wise returns and costs); Trades (completed trades and retained open positions); Orders (recorded order outcomes); Charts & Replay (historical visual investigation); Configuration (original effective settings); Reliability (assumptions, warnings, validation and research evidence). The same authoritative result page is accessible from the Results list, completed Activities, clickable strategy performance summaries and strategy activity history. Preserve applicable result and revision context. Opening an existing result does not rerun the simulation. Subsequent strategy changes do not modify earlier results. Clearly distinguish invalid, failed and incomplete runs from valid completed results. No duplicate results storage or conflicting financial calculations. Reuse existing result, metrics, frontend, chart, replay and research infrastructure.

**Future:** Advanced strategy comparison and parameter optimization primarily addressed in Portion 13, subject to applicable scope decisions there.

## 12.2 — Backtest Results List

**Classification: MVP v1 Partial.**

**MVP v1:** Provide persistent, searchable, sortable and filterable access to saved results, not limited to a fixed recent-run count. Default columns: backtest name/ID, strategy name, revision, instrument, primary timeframe, parameter set, historical testing period, initial capital, net P&L, net return (%), maximum drawdown (%), completed trades, win rate, profit factor, completion date and execution/evidence status. Optional columns: execution resolution, total trading charges, Sharpe ratio, CAGR and batch ID. Allow showing, hiding and rearranging columns according to preference. Search by strategy, instrument and run identity. Filter by strategy, revision, parameter set, market, instrument, timeframe, historical period, completion date, batch, validity and performance thresholds. Sort applicable columns, defaulting to most recently completed first. Selecting a result opens its detailed page; returning restores prior search, filters and sort. Preserve independently identifiable results. Retain profitable, loss-making and valid zero-trade results equally. Distinguish failed, invalid and incomplete activities and unavailable statistics (N/A, not zero). Do not silently combine revisions or infer paper eligibility from profitability or sorting.

**Future:** Advanced saved filter presets and sophisticated multi-result comparisons, subject to the separate comparison portion.

## 12.3 — Backtest Performance Overview

**Classification: MVP v1 Partial.**

**MVP v1:** Present result identity (strategy, revision, instrument, primary timeframe, historical period), key performance metrics, account equity curve, drawdown chart, winning/losing/breakeven trade distribution, financial summary and reliability information. Default key metrics: net account P&L, net return, maximum drawdown, profit factor, completed trades, win rate, Sharpe ratio and Sortino ratio. Financial summary includes initial capital, final equity, gross and net realized P&L, incurred charges, unrealized P&L and remaining open positions. Show validation results, warnings and applicable execution assumptions, including sufficient liquidity and ambiguity where present. Allow user customization of key metrics and remember display preferences. Relevant metrics link to detailed analysis. Provide understandable explanatory tooltips. Use the same authoritative recorded results and calculations as all other pages. Include retained positions in applicable account-level metrics; distinguish missing or undefined metrics from zero. Keep backtest validity separate from paper qualification.

**Future:** Advanced custom dashboards and user-defined statistical formulas.

## 12.4 — Financial and Statistical Performance Metrics

**Classification: MVP v1 Partial.**

**MVP v1:** Use consistent definitions across historical backtesting, forward testing and paper trading wherever applicable, without silently changing existing walk-forward or paper qualification calculations. Financial metrics: initial capital, final equity including open positions, gross realized P&L before charges, net realized P&L after applicable charges, unrealized P&L, net account P&L (final equity less initial capital), net return (net account P&L divided by initial capital), total incurred trading charges, slippage impact and CAGR. Slippage already incorporated in simulated execution prices is not deducted a second time.

Completed-trade metrics: completed count, winning (positive net P&L), losing (negative net P&L) and breakeven (zero net P&L) counts; win rate (winners divided by completed trades); mean net winning profit, mean net losing loss, mean net P&L per completed trade, largest winning and losing trades, profit factor (sum of net winning profits divided by absolute sum of net losing losses), payoff ratio (average winning profit divided by absolute average losing loss), expectancy (estimated monetary net P&L per completed trade), maximum consecutive winning and losing streaks. Breakeven trades interrupt both streaks. Exclude unfinished trades from completed-trade statistics.

Risk metrics: maximum monetary drawdown and maximum percentage drawdown from preceding equity peaks; maximum drawdown duration (longest period below a previous equity peak); recovery duration; annualized volatility of daily account returns; Sharpe ratio (return above risk-free rate relative to overall volatility); Sortino ratio (return above target rate relative to downside volatility); Calmar ratio (CAGR divided by maximum percentage drawdown); recovery factor (net account P&L divided by maximum monetary drawdown). Use authoritative recorded equity, including unrealized performance, and complete recorded equity series for drawdown rather than trade-only or daily-close-only series. Sharpe and Sortino use daily account returns including eligible no-trade days and a documented annualization convention, initially 252 trading days for Indian equity markets. Configurable annual risk-free rate, initially 0%, recorded and disclosed. Warn about annualized statistics from short periods. Distinguish undefined, missing or invalid statistics with N/A and explanation; profit factor may display infinity where positive winning profits exist without losing trades.

Activity statistics: eligible trading sessions, sessions with confirmed executions, profitable and loss-making days by account P&L, average daily P&L over eligible sessions, average and maximum completed-trade holding duration, market exposure (proportion of eligible market time with open positions), maximum capital utilization (highest applicable proportion of equity committed to positions, margin and reservations), and final open-position count. Preserve distinction between account and instrument/trade returns. Use authoritative calculations consistently across pages and exports.

**Future:** Advanced benchmark-relative statistics, Alpha, Beta, Information Ratio and probabilistic statistical analysis.

## 12.5 — Equity Curve and Drawdown Analysis

**Classification: MVP v1 Partial.**

**MVP v1:** Synchronized equity and drawdown charts, with equity in rupees or cumulative percentage return, initial capital reference, optional highest recorded equity line, realized and unrealized P&L curves, monetary and percentage drawdown, synchronized inspection, zoom, pan, date selection and full-screen chart. Include initial capital as the first reference and all applicable valuations and incurred charges. Use complete authoritative equity records for statistics; retain significant peaks and troughs in simplified chart rendering. Viewing/zooming does not silently change full-run statistics. Disclose actual valuation resolution; no claim of tick accuracy from minute data.

Provide detailed history of drawdown episodes: peak date/value, trough date/value, monetary and percentage loss, time to trough, recovery date, recovery duration and recovered/unrecovered status. Do not assume recovery at test end. Selecting an episode focuses corresponding charts, historical period and associated trade analysis. Provide optional buy-and-hold comparison only when a meaningful supported benchmark with suitable historical data and equivalent starting capital can be calculated; disclose assumptions and distinguish benchmark performance from strategy performance.

**Future:** Monte Carlo drawdown analysis and multiple advanced benchmarks.

## 12.6 — Period-wise Performance Analysis

**Classification: MVP v1 Partial.**

**MVP v1:** Calendar returns heatmap with monetary and percentage views, monthly/yearly results and periodic return charts. Support daily, weekly, monthly, quarterly, half-yearly, calendar-year, Indian financial-year (April–March) and custom date ranges. Selecting a period opens its statistics, trades, orders, equity, drawdown and historical chart without rerunning. Provide opening/closing equity, account P&L and return, realized P&L, change in unrealized P&L, within-period maximum drawdown, completed/winning/losing trades, win rate, profit factor, trading charges and trading days. Show best/worst period, average period return, profitable-period percentage and longest sequence of loss-making periods.

Calculate periodic returns from opening and closing equity, including changes in valuations of positions spanning periods; compound monthly/yearly returns rather than add percentages. Attribute completed-trade statistics to closing period and charges to period incurred. Identify partial months/years and leave periods outside the test blank, not zero. Eligible no-trade periods include applicable open-position valuation changes. Distinguish within-period drawdown from inherited ongoing drawdown. Use original recorded results and historically applicable exchange calendars.

**Future:** Advanced seasonality detection, statistical significance testing and automated favourable-period identification.

## 12.7 — Detailed Trade History

**Classification: MVP v1 Partial.**

**MVP v1:** Provide detailed completed-trade records with configurable columns, search, filter and sort. Include trade ID, strategy/revision, exchange, instrument/contract, direction, entry signal and execution timestamps, price and reason, exit signal/trigger and execution timestamps, price and reason, executed quantities and associated fills, holding duration and applicable strategy candle count, gross P&L, brokerage/taxes/charges, net P&L, instrument and applicable trade-level returns, original stop-loss/target and protective levels, maximum favourable excursion (MFE), maximum adverse excursion (MAE), cumulative completed-trade net P&L and ambiguity/warnings. Keep completed trades distinct from open positions, unexecuted signals and rejected/cancelled orders. Preserve individual fill details and consistent trade grouping, without double-counting quantities, trades or costs. Cumulative completed-trade P&L is not account equity.

Selecting a trade provides original entry/exit rule conditions, recorded indicator values and rule outcomes, associated orders/fills, historical chart markers, stop-loss/target/trailing changes, financial charges, slippage and applicable execution assumptions. MFE and MAE show favourable/adverse movement during actual holding, based on available chronological evidence; do not assume that a candle high/low occurred while a position was open if chronology is not established. Preserve the distinction between observed excursions and uncertain intrabar movements. Illustrative excursion calculations before charges do not replace net P&L.

**Future:** Automated trade-pattern discovery and AI-based improvement suggestions.

## 12.8 — Detailed Order History

**Classification: MVP v1 Partial.**

**MVP v1:** Read-only historical order book using authoritative order events and execution feedback. Include order and associated trade identities, strategy revision, exchange/instrument/contract, signal/submission/activation/trigger/execution times as applicable, side, order type, purpose (entry, ordinary/protective exit, mandatory liquidation), requested/executed/unexecuted quantities, requested/trigger/limit/fill prices, validity, recorded status, margin/reservations/charges, related protective orders, reasons and reliability warnings. Search, filter, sort and customize columns. Preserve complete chronological lifecycle, including accepted/pending, rejected, triggered but unfilled, executed, cancelled, expired and applicable partial-fill feedback. Show links to associated trades, charts, strategy conditions and protective orders where applicable.

Report total submitted, fully executed, rejected, cancelled, expired and unfilled orders, completion/rejection rates, rejection reasons and counts, average simulated submission-to-fill duration and orders affected by ambiguity. Simulated duration is not actual exchange/broker latency. Reuse underlying order history functionality across historical, forward and paper environments, keeping each environment's simulated records separate; actual broker records only when future live trading is introduced. Revised 11.6 remains governing: sufficient-liquidity full requested quantity when eligible, no percentage volume restriction or artificial partial fills, retain partial-fill accounting and never fabricate executions without valid observations.

**Future:** Actual exchange latency and order-book/queue-position analysis; live execution reporting subject to separate approval.

## 12.9 — Chart-Based Backtest Analysis

**Classification: MVP v1 Partial.**

**MVP v1:** Extend common Portion 7 chart facilities using original historical data, strategy revision, parameters and recorded execution. Default visible historical candlesticks, original strategy indicators, executed long/short entries and exits, applicable stop-loss/target/trailing movements and holding zones. Configurable signals, rejected/unfilled orders, ambiguity markers, volume and open interest. Allow individual show/hide controls. Distinguish actual signals from recorded executions and additional research indicators from indicators actually used by the strategy. Change supported viewing timeframes independently of the strategy timeframe and execution resolution; no change to original signal timing or outcomes. Where signal and execution instruments differ, provide both charts with synchronized time navigation; show signals and execution prices on their respective instruments.

Trade selection focuses entry/exit period; order selection focuses its historical event; entry/exit markers provide applicable conditions, reasons, fills and P&L; drawdown selection focuses historical period; date range zooms; double-clicking a marker opens associated details. Read-only investigation without rerunning. Data corrections and later strategy changes must not silently alter original analysis. Disclose unavailable original data. Chart adjustments do not modify stored results. Preserve applicable replay observation boundaries.

**Future:** Advanced multi-chart layouts and automated chart pattern discovery.

## 12.10 — Historical Backtest Replay

**Classification: MVP v1 Partial.**

**MVP v1:** Retain and extend existing replay controllers, page, chart, recorded bar and decision snapshot facilities, not a new replay engine. Replay any selected saved backtest instead of a fixed demonstration dataset. Retain play/pause, next/previous candle, reset and Run Full (jump to final recorded state). Add/extend adjustable speed, selectable starting date/time, progress slider, next/previous trade and execution event, keyboard shortcuts and synchronized instrument replay. Support candle-by-candle and event-by-event navigation using the same authoritative historical records. Show recorded indicators, strategy conditions/state, signals, order outcome, execution price/quantity, position, protective levels, available capital, realized/unrealized P&L and rejection reasons as applicable to the selected strategy. Preserve flexible decision panel rather than restricting to predefined indicators.

Display recorded financial/execution state rather than inferring fills and P&L from BUY/SELL signals and closing prices. Moving backwards restores historical state. All replay charts, indicators, markers, tables, metrics and tooltips respect the current observation boundary, including higher-timeframe candle availability; do not reveal future executions or performance. Playback speed and viewing timeframe do not modify strategy or recorded outcomes. Final replay reconciles with original saved backtest. Viewing does not rerun the strategy. No broker connection required when original required records are available locally.

**Future:** Tick-by-tick replay and interactive manual trading during replay.

## 12.11 — Open-Position Reporting

**Classification: MVP v1.**

**MVP v1:** Provide a separate Open Positions at Backtest End section within Trades in accordance with 11.11. Show instrument/contract, direction, original entry, average entry price, remaining quantity, final eligible valuation price/time, unrealized P&L, incurred charges, applicable margin, last effective protective levels and reason for remaining open. Link to entry orders, strategy decisions and original charts. Distinguish normal retained positions, successfully closed optional end-of-test liquidation (completed trade), unsuccessful optional liquidation, mandatory exit failure and unresolved settlement. Assess mandatory failures under applicable validation rules, not as ordinary retained positions. Historical open positions are read-only historical records, not active positions; no current market updates, artificial report-only closing fills or transfer to paper/live accounts.

Include open-position valuation in final equity, account P&L, return, equity curve, drawdown and applicable annualized/risk metrics. Exclude unfinished trades from completed count, win rate, profit factor, mean completed-trade P&L and expectancy. Reconcile completed-trade P&L, other realized amounts where applicable, open-position valuation and incurred charges with final equity. Count each incurred charge once, distinguish gross unrealized P&L from net contribution, and do not treat prospective closing charges as already incurred. Valuation uses eligible observations within original period.

## 12.12 — Trading Costs and Slippage Analysis

**Classification: MVP v1 Partial.**

**MVP v1:** Detailed reporting of incurred brokerage, STT, exchange transaction charges, GST, SEBI charges, stamp duty, depository and other applicable approved charges, plus separate slippage impact. Use historically applicable profiles approved in Portion 10; distinguish verified and estimated tariffs and never silently treat missing applicable charges as zero or apply current tariffs to historical periods without basis. Report net P&L, trading charges, slippage and total execution cost impact; provide reconciliation from reference-price profit to execution-price gross profit and net profit where supported. Reference-price analysis uses the same recorded fills/quantities valued at pre-slippage reference prices, not a separately simulated zero-cost strategy. Retain per-fill reference and final simulated execution prices, effective slippage setting, quantity and monetary slippage impact. Slippage included in fills is not deducted again. Include all applicable incurred open-position costs; prospective closing charges are not incurred costs.

Report total brokerage, statutory charges, slippage, turnover, average charges per executed order/completed trade, average slippage per executed order, entry and exit costs, costs relative to turnover and initial capital, and reference profit consumed by costs where meaningful. N/A with explanation for undefined or misleading percentages. Analyze by instrument, trade, order, entry/exit, day, week, month, year and custom period; navigate to relevant financial records. Viewing is read-only; evaluating full effects of changed cost assumptions requires a new backtest, since capital, sizing and subsequent trading decisions may change.

**Future:** Automated cost sensitivity testing and advanced market-impact models, subject to other applicable design decisions.

## 12.13 — Instrument-wise and Batch Backtest Results

**Classification: MVP v1 Partial.**

**MVP v1:** Use registered study, trial, job and evidence infrastructure for independent runs across instruments, periods and parameter sets. Preserve batch ID/name, strategy/revision, selected instruments, periods, parameter sets, per-run initial capital, planned/completed/failed/cancelled/excluded runs, reused verified results and original configuration. Actual planned population follows registered historical instrument membership episodes and variants, not necessarily a simple instrument count. Provide individual performance summaries, filters/sorting, detailed result navigation and reasons/status where results are unavailable.

Show average/median/highest/lowest individual return, percentage of valid completed runs that are profitable, average and worst individual maximum drawdown, return dispersion, average applicable win rate and average applicable finite profit factor. Identify denominators; do not treat failed/cancelled/invalid/undefined statistics as zero. Preserve differing periods, capital and parameter configurations, and applicable evidence reuse without unintended duplication. Provide instrument-wise returns and drawdown charts, return distribution, profitable/loss-making run distribution and normalized equity curve comparison with periods identified. Individual simulations retain separate capital, positions and risk. Do not present summed profit, average return or average drawdown as shared-capital portfolio performance. Preserve existing study integrity and qualification safeguards.

**Future:** Advanced parameter heatmaps/optimization and systematic strategy comparison primarily addressed in Portion 13; shared-capital portfolio simulation and portfolio-level correlation/risk analysis remain Future.

## 12.14 — Backtest Reliability, Assumptions and Research Evidence

**Classification: MVP v1 Partial.**

**MVP v1:** Human-readable reliability report showing historical data source, coverage, resolution and validation; strategy revision, parameters and timeframe; execution eligibility, fill/confirmation assumptions; sufficient-liquidity assumption without volume restrictions or artificial partial fills; capital, margin, brokerage, taxes and slippage; historical sessions, instrument eligibility and settlement; execution ambiguity events and affected trades; financial reconciliation; dataset, configuration and result identities, original software revision and evidence; applicable qualification assessment and outstanding requirements. Provide event-level investigation of ambiguity, associated candles/orders/trades, recorded evidence and applied conservative policy. Distinguish conservatively resolved from unresolved events and report applicable counts and affected trade proportions. Apply earlier execution rules, including conservative stop-loss priority only in genuinely ambiguous eligible protective-order chronology; no invented fill or guaranteed stop price.

Present understandable status (Valid, Valid with warnings, Invalid, Incomplete, Failed, Cancelled, Unknown) from authoritative execution and evidence states, without replacing them or collapsing independent dimensions of execution, validity and qualification. No arbitrary reliability score. Disclose relevant research limitations: look-ahead and survivorship bias, overfitting, small sample, intrabar ambiguity, estimated costs and liquidity assumptions. Identify detected issues, invalidate mandatory violations as required and disclose non-invalidating limitations. Passing automated validation does not establish absence of overfitting or all biases. Valid or profitable backtest does not confer paper eligibility. Preserve applicable qualification assessments, evidence and policies, including walk-forward safeguards.

**Future:** Automated statistical bias detection, alternative intrabar scenario simulation and Monte Carlo robustness analysis. Detailed robustness and strategy optimization subject to Portion 13 decisions.

## 12.15 — Backtest Result Preservation, Retrieval and Export

**Classification: MVP v1 Partial.**

**MVP v1:** Automatically preserve required original strategy/revision, effective parameters, configuration, historical data references, performance statistics, equity/drawdown, completed trades, orders/events, final open positions, decision/replay records, financial charges, validation/reliability and research evidence/provenance. Successful completion requires reliable result preservation. Reopen saved records without executing again. Provide open results/replay, rename, favourites, research notes, reuse configuration (prepare a new configuration, not automatically run), export, archive, restore, recoverable deletion and dependency-safe permanent deletion with explicit confirmation. Display metadata changes do not change original results or research identity. No arbitrary automatic expiration in MVP v1. Do not permanently delete records whose removal compromises registered studies, qualification, walk-forward or other research dependencies. Share identical immutable historical datasets by reference where possible, avoiding unnecessary duplication. Preserve earlier result when reproducing; reproduction is a new execution attempt subject to existing approved evidence reuse and lineage. Disclose unavailable original dataset/software and do not claim exact reproduction where unsupported.

Support Excel (.xlsx) with organized numeric worksheets, CSV for individual tables (multiple tables may be packaged as ZIP as illustrated), JSON structured configuration/data/evidence and readable PDF report with charts/statistics/assumptions. Select complete or partial/filtered exports and identify scope. Applicable sections: overview/performance, equity/drawdown, period returns, trades, open positions, orders, costs/slippage, configuration, reliability/evidence and replay records. Suggested Excel organization includes separate Overview, Performance, Equity Curve, Drawdown, Monthly Returns, Yearly Returns, Trades, Open Positions, Orders, Trading Costs, Configuration and Reliability sheets. PDF provides readable replay summaries rather than machine-readable replay data. Preserve numeric cells in spreadsheets. For large exports offer split or machine-readable formats without silent truncation. Valid zero-trade results must export correctly even when trade collections are empty. CSV export does not replace approved Parquet historical storage. Reuse existing result/evidence/artifact storage and exporter infrastructure.

**Future:** Scheduled report delivery, public result sharing and advanced automatic retention policies.

## 12.16 — Backtest Results Validation and Regression Testing

**Classification: MVP v1.**

**MVP v1:** All applicable functional, integration and regression tests are mandatory for implemented scope. Reuse and extend existing test suites where compatible, not a separate test framework. Validate financial reconciliation and consistent authoritative metrics across views, replay and exports; immutable saved results after strategy changes; no future information in replay; invalid/incomplete results not presented as reliable completed runs; preservation of accepted research, walk-forward and paper qualification safeguards; no actual market orders. Correct defects and repeat applicable tests in accordance with current Global SOP. Minimum functional coverage below is not a cap on automated test cases; technical tests do not require separate functional approval. Illustrative independently calculable test: initial ₹100,000, three completed trades gross +₹5,000, −₹2,000, +₹3,000 with ₹100 charges each, gross unrealized +₹2,000 on one open position with ₹100 incurred charges. Expected completed net ₹5,700, final equity ₹107,600, return 7.60%, win rate 2/3, profit factor 7,800/2,100 ≈ 3.71, three completed trades and one open position. This is a proposed test, not an executed result.

### Minimum functional validation scenarios

The following 92 scenarios preserve the complete approved enumerated checklist (the preceding conversational total of 90 was a counting error, not a change to scope).

**Results workspace and navigation (6)**

1. Open the correct saved result.
2. Navigate from strategy performance summary.
3. Navigate from completed activity.
4. Preserve original revision context.
5. Restore result-list filters.
6. Distinguish missing and invalid results.

**Results list and filtering (6)**

7. Search by strategy and instrument.
8. Filter by revision and parameters.
9. Sort performance correctly.
10. Handle unavailable statistics.
11. Display valid zero-trade results.
12. Preserve column preferences.

**Financial and statistical metrics (8)**

13. Profitable backtest.
14. Loss-making backtest.
15. Breakeven trades.
16. Zero completed trades.
17. Profit factor without losses.
18. Sharpe and Sortino edge cases.
19. Trade expectancy calculation.
20. Annualization and short-period warnings.

**Equity and drawdown (7)**

21. Include initial capital.
22. Identify maximum monetary drawdown.
23. Identify maximum percentage drawdown.
24. Recovered drawdown.
25. Unrecovered drawdown.
26. Preserve chart peaks and troughs.
27. Reconcile optional benchmark assumptions.

**Period-wise performance (6)**

28. Daily and weekly returns.
29. Monthly and yearly compounding.
30. Indian financial-year boundaries.
31. Partial periods.
32. Positions spanning multiple periods.
33. Period-specific and inherited drawdown.

**Trade history (6)**

34. Long trade calculations.
35. Short trade calculations.
36. Multiple associated fills.
37. Trading charge allocation.
38. MFE and MAE chronology.
39. Entry and exit rule investigation.

**Order history (7)**

40. Filled orders.
41. Rejected orders.
42. Cancelled orders.
43. Expired orders.
44. Triggered but unfilled orders.
45. Linked protective orders.
46. Applicable partial-fill accounting.

**Chart analysis (5)**

47. Correct execution prices and timestamps.
48. Signal versus execution markers.
49. Independent viewing timeframe.
50. Separate signal and execution instruments.
51. Historical dataset preservation.

**Historical replay (7)**

52. Forward stepping.
53. Backward state restoration.
54. Play and pause.
55. Playback speed independence.
56. Event navigation.
57. No future information exposure.
58. Replay final-state reconciliation.

**Open-position reporting (6)**

59. Normally retained position.
60. Unrealized profit.
61. Unrealized loss.
62. Incurred charges.
63. Failed mandatory exit or settlement.
64. Successful optional liquidation.

**Trading costs and slippage (5)**

65. Individual charge reconciliation.
66. Historical tariff selection.
67. No duplicate slippage deduction.
68. Open-position charges.
69. Unavailable tariff information.

**Batch results (5)**

70. Independent simulation capital.
71. Failed and cancelled runs.
72. Correct aggregate denominators.
73. Evidence reuse without unintended duplication.
74. No misleading portfolio aggregation.

**Reliability and evidence (5)**

75. Valid result with warnings.
76. Invalid or incomplete result.
77. Intrabar ambiguity disclosure.
78. Immutable research identity.
79. Qualification safeguards.

**Preservation and export (9)**

80. Automatic result saving.
81. Retrieval after server restart.
82. CSV export.
83. Excel export.
84. JSON export.
85. PDF report export.
86. Zero-trade export.
87. Dependency-safe deletion.
88. Large export without silent truncation.

**Regression and integration (4)**

89. Existing backtest behaviour.
90. Existing walk-forward safeguards.
91. Existing paper qualification safeguards.
92. Failure recovery and result integrity.

## Portion 12 — Repository comparison and implementation boundaries

Read-only comparison at branch `m9-v1-research-platform`, HEAD `414fd093afb96b1e9511d0ae3d7e2f85aa8ae2a9`, tree `6f37d25ba22e59394e4cbabe8e3533fd5379ac7f`, canonical predecessor blob `e94203b9c74c0bf8cda5099661853f04b066021a`. Global SOP registry blob `606ebadeeb9c296662491c26a204608bfa9efb6a` verified. No existing Portion 12 section at this baseline. Source inspection does not establish runtime correctness or completed implementation of the new requirements.

| Existing component(s) | Observed foundation and required extension |
|---|---|
| `core/backtest/backtest_result.py`, `core/backtest/performance_metrics.py`, `api/models/backtest_models.py`, `api/routes/backtest_routes.py`, `frontend/src/pages/BacktestPage.tsx` | Canonical trade/bar result and equity series, existing metrics, typed backtest response and frontend result presentation. Extend for persistent result navigation, financial/period/statistical analysis, authoritative result state and consistent metrics. Existing zero/undefined metric behavior and initial-equity treatment require reconciliation with approved definitions. |
| `core/entities/trade.py`, `core/execution/order.py`, `core/execution/order_response.py`, `core/execution/execution_feedback.py` | Basic trade/quantity/cost data, limited order types/statuses and feedback/rejection foundations. Extend for the approved lifecycle, trade grouping, rule/indicator evidence, excursions and final position reporting. |
| `frontend/src/components/CandleChart.tsx`, `frontend/src/chart/markers/tradeMarkers.ts`, `frontend/src/chart/overlays/tradeZones.ts`, `frontend/src/pages/ReplayPage.tsx`, `frontend/src/runtime/replay/useReplayController.ts`, `core/backtest/replay/replay_controller.py`, `core/backtest/bar_record.py`, `frontend/src/PerformancePanel.tsx` | Existing chart, replay, decision snapshot and recorded equity/execution foundations. Frontend replay currently fetches fixed `RELIANCE_15m_bars.json` and uses fixed 600 ms interval. Replay performance panel uses BUY/SELL signals and closing prices rather than authoritative fills and financial records. Retain and extend; remove dependence on fixed demonstration data and simplified conflicting performance calculations for product replay. |
| `core/execution/brokerage_model.py`, `core/execution/slippage_model.py`, `core/config/backtest_economic_policy.py` | Simplified brokerage/tax and percentage slippage with economic identity; extend reporting and applicable historical charge support under Portions 10 and 11. Historical tariff, margin, settlement and calendar coverage remain implementation prerequisites. |
| `core/research/models/registered_study.py`, `core/research/registered_study_registration.py`, `core/research/successor_backtest_research_coordinator.py`, `core/research/models/research_evidence.py`, `core/research/models/backtest_run_manifest.py`, `core/research/sqlite_research_evidence_store.py` | Existing study revisions, trials, membership episodes, parameter variants, jobs, evidence reuse, immutable evidence and original configuration/data fingerprints. Extend result/diagnostic presentation without replacing identities or weakening research/qualification controls. |
| `core/research/research_artifact_store.py`, `core/research/backtest_research_orchestrator.py`, `core/backtest/exporters/csv_exporter.py`, `core/backtest/exporters/json_exporter.py`, existing walk-forward exporters | Existing content-addressed artifacts, manifest/result fingerprints, evidence persistence and structured exports. CSV/JSON exporters currently reject empty record collections; extend for valid zero-trade exports, retrieval, additional formats and approved retention safeguards. |
| `tests/backtest/test_performance_metrics.py`, `tests/runtime/test_backtest_result_parity.py`, `tests/api/test_backtest_http.py`, `frontend/tests/BacktestPage.test.tsx`, `tests/research/test_research_artifact_store.py` and applicable existing execution/research tests | Existing financial accounting, parity, typed API, frontend result and artifact integrity coverage. Extend for approved scope and preserve accepted protections. No runtime test execution established during design consolidation. |

Public design references discussed: TradingView strategy reports, chart navigation, commission/slippage and replay; QuantConnect results, research records, performance and fills; AmiBroker reports, individual instrument results, drawdown and replay; AlgoTest trade logs and performance reporting; Indian brokerage charge and order-history presentation. These are conceptual comparisons, not selected dependencies or commitments to replicate each platform. External claims have not been independently reverified during consolidation and are not acceptance requirements. No application code, tests, dependencies, stored results or GitHub branch changed during preparation. No protected Git operation is authorized by this append itself.

### Portion 12 completion status

16 approved decisions: 2 MVP v1 (12.11, 12.16), 14 MVP v1 Partial; 92 minimum functional validation scenarios. Functional design approved; publication and implementation remain separate. Following verified append-only publication, cumulative product design comprises 12 of 20 portions (60%) and 161 approved decisions (11 MVP v1, 145 MVP v1 Partial, 5 Future). Next design portion: Strategy Refinement and Comparison.

# Portion 13 — Strategy Refinement and Comparison

Design approved in conversation on 13 December 2026. This portion consolidates 11 approved decisions, including the subsequently approved terminology simplification. All interface previews, sample instruments, numerical values and performance examples were illustrative, not required defaults or evidence of profitability. No application implementation or protected Git operation is authorized by this planning record alone.

## Approved cross-portion terminology and scope supersession

The user explicitly approved discontinuing the term Forward Testing and renaming Portion 14 to Walk-Forward Analysis. The active MVP v1 activity names are Backtesting (historical backtesting), Walk-Forward Analysis (WFA), and Paper Trading. Live Trading remains Future. The provisional application journey remains 20 portions: Portions 10–12 cover Backtesting configuration, execution and results; Portion 13 covers strategy refinement and comparison; Portion 14 covers Walk-Forward Analysis; Portion 15 covers Paper Trading. All other portion boundaries remain unchanged.

- Backtesting uses historical observations for strategy development, evaluation, comparison, refinement and optimization. WFA uses chronological historical in-sample and out-of-sample windows to evaluate strategy robustness; the detailed user-facing WFA requirements belong to Portion 14. Paper Trading uses incoming market observations and simulated execution/account state. Actual market order submission is outside MVP v1.
- This decision explicitly supersedes the earlier definition of Forward Testing as a distinct incoming-market-data activity, and any earlier active requirement for a separate Forward Testing workspace, status, activity type, report or navigation entry. It also supersedes the provisional description of the relationship between Forward Testing and WFA, including statements that WFA is not interchangeable with Forward Testing under that former definition. Earlier text is retained as historical approval evidence; where it conflicts with this decision, this decision governs.
- Map earlier references by their functional meaning, not by indiscriminate text replacement. Replace the former Forward Testing navigation destination, dashboard box, strategy performance summary/filter source and activity selection with the WFA equivalent. Do not represent historical WFA as incoming-market-data simulation. Incorporate applicable previously approved incoming-market simulation, current data, operational monitoring, simulated trade records, interruption handling, background execution, lifecycle, recovery, security and isolation requirements into Paper Trading without duplicating them. Details of WFA-specific dashboard measures and Paper Trading presentation are to be addressed in their corresponding portions. Preserve the seven-box dashboard and other non-conflicting interface requirements.
- Apply this supersession to the document purpose and provisional journey, Portions 1–4 application/startup/status/navigation/authentication/dashboard requirements (especially 2.3, 2.19, 4.1, 4.5–4.6 and 4.9–4.13), Portion 5 instrument eligibility and selection, Portion 6 historical/live data architecture and aggregation, Portion 7 chart purpose/timeframes/modes, Portions 8–9 common strategy definitions, validation, management, activity histories, filters, revisions and initiation, and Portions 10–12 execution-resolution, engine, progress, reliability, results and test requirements. All other applicable previously approved requirements remain effective. The common strategy engine, immutable revision and effective parameter identity, data provenance, historical/live distinction, risk/execution semantics, authorization, recovery and financial correctness remain mandatory as applicable.
- Preserve existing accepted research registration, historical qualification, WFA scoring and qualification, fixed-candidate evidence and qualified paper campaign admission policies. No eligibility requirement is relaxed or added here. Historical WFA, including candidate-bound qualification, is not a substitute for current-market Paper Trading. Do not create a second WFA engine, a standalone historical splitting facility, or a separate incoming-market simulation environment. The terms in-sample and out-of-sample remain useful technical descriptions within WFA, not separate primary navigation destinations. Prior approved terminology and requirements are superseded only to the extent stated here.

## 13.1 — Strategy Refinement and Comparison Workspace

**Scope: MVP v1 Partial**

**MVP v1:** Integrate Refinement & Comparison as a fourth section of the existing Backtesting workspace, alongside Configuration, Activities and Results. Provide entry points from saved strategies, named parameter sets, individual and batch results, and selected comparisons. Include result comparison, strategy revision comparison, parameter optimization, sensitivity analysis and access to existing robustness/qualification evidence. WFA is a separate main workspace under the approved terminology supersession; provide access to it rather than duplicating its engine or configuration interface in Backtesting. An optional research sequence is baseline evaluation, refinement, comparison, optimization and WFA; this is not a new mandatory approval or execution gate. Reuse common historical execution and research facilities. Preserve prior strategy revisions, effective parameter identities and qualification evidence. Do not automatically change default parameters or initiate another activity.

**Future:** Advanced capabilities only as identified in the following decisions or separately approved; no independent research platform or new automatic strategy development workflow is introduced by this decision.

## 13.2 — Side-by-Side Backtest Comparison

**Scope: MVP v1 Partial**

**MVP v1:** Select multiple saved backtest results for comparison without rerunning them. Provide configurable comparable metrics, sorting, baseline selection, absolute differences and percentage-point differences where applicable, and navigation to the original result. Use the authoritative financial, drawdown, risk-adjusted, trading activity, costs, periodic performance, reliability and qualification metrics approved in Portion 12. Disclose differences in strategy revision, effective parameters, instruments, dates, strategy timeframe, execution resolution, capital, risk settings, costs, historical data and execution model. Comparisons with unequal conditions are allowed with explicit disclosures; differences do not establish causation where multiple factors changed. Show equity, normalized equity, drawdown, periodic return, trading cost and trade statistics comparisons, including return-risk scatter where applicable. Do not equate missing values with zero or hide nonmatching periods. Highlight favourable individual metrics in context, not an overall winner without a declared objective. Save named comparisons, optional notes and exportable views by referencing existing results rather than copying underlying data.

**Future:** Advanced statistical significance testing and automated multi-objective selection.

## 13.3 — Strategy Refinement and Revision Comparison

**Scope: MVP v1 Partial**

**MVP v1:** Extend 9.2 with human-readable comparisons of strategy revisions: rules added, removed or modified; conditions and logical groups; indicator settings and candle references; stop, target and trailing rules; position sizing, risk, schedule, timeframe, instrument rules and named parameter definitions. Support full and differences-only views, baseline selection and associated backtest result comparison under 13.2. Preserve the approved distinctions: execution-rule/default changes create a new strategy revision; named parameter value changes create a parameter-set revision; per-run overrides and dates belong to the activity; metadata changes do not rewrite execution identity. Allow optional research notes, reopening and retesting previous revisions, restoration as a new revision, and independent strategy duplication where desired. Never mutate active activities or inherit qualification improperly. Do not automatically replace default parameters.

**Future:** Advanced branching/merging, AI-assisted strategy improvement and automated attribution of performance changes.

## 13.4 — Parameter Optimization Using Grid Search

**Scope: MVP v1 Partial**

**MVP v1:** Retain and extend the existing deterministic Grid Search optimizer to evaluate every valid combination of selected eligible strategy-defined parameters. Support whole-number, decimal, percentage, Boolean, predefined-choice and time parameters using applicable typed ranges/increments or explicit candidate lists. Non-selected parameters retain their effective values. Validate parameter types, ranges, choices and cross-parameter constraints before execution; identify excluded combinations and reasons. Preview eligible candidate count and actual workload across independent instruments and historical membership episodes as applicable to registered-study population rules. Respect available resources and warn about large workloads without imposing an arbitrary product-level fixed combination cap. Use the existing common execution engine with fresh state per independent evaluation, fixed revision/data/assumptions within comparable groups, independent instruments and capital. Reuse registered research, job/progress/cancellation and evidence facilities. Preserve every evaluation, including loss-making and zero-trade results; distinguish failed, cancelled, invalid, excluded and reused evaluations from completed valid results. Existing WFA optimization scoring and qualification policy remain unchanged.

**Future:** Genetic, Bayesian, AI-assisted and distributed optimization.

## 13.5 — Optimization Objectives and Ranking Criteria

**Scope: MVP v1 Partial**

**MVP v1:** Select one optimization objective with a clearly identified maximize/minimize direction. Default standalone objective is the existing transparent score: account return percentage minus 0.5 times maximum equity drawdown percentage. Selectable alternatives: maximize net account return, net account profit, CAGR, Sharpe ratio, Sortino ratio, Calmar ratio, profit factor, recovery factor, trade expectancy or win rate; minimize maximum equity drawdown. Use approved authoritative metric definitions, with N/A for undefined metrics and explicit infinity/sample-size context where applicable. Allow optional user-selected maximum drawdown, minimum return, completed trade count, profit factor, Sharpe ratio, win rate, trade expectancy and maximum trading charges. No mandatory numerical thresholds are introduced; these criteria filter research results rather than restrict execution or confer qualification. A valid result that does not satisfy an optional criterion remains valid and visible. No qualifying combination is a legitimate outcome; do not silently relax criteria.

Re-rank saved results without rerunning where required metrics are available; retain original objective/ranking and subsequent changes in research history. Failed, cancelled and invalid results cannot receive performance rankings. Retain valid losing results. Equal objective values receive equal ranks with consistent display ordering. Do not represent independent instrument evaluations as a shared-capital portfolio. Allow inspection, comparison, selection, saving as a named parameter set and reuse in subsequent research. No automatic default replacement or activation. Standalone objectives/constraints do not change WFA scoring, historical qualification or Paper Trading admission.

**Future:** User-defined mathematical scoring expressions, multi-objective Pareto optimization and AI-assisted recommendations.

## 13.6 — Parameter Sensitivity and Stability Analysis

**Scope: MVP v1 Partial**

**MVP v1:** Reuse saved optimization results to display single-parameter graphs and two-parameter heatmaps with selectable parameter axes and performance metrics. For additional parameters require explicit fixed values; do not silently combine dissimilar configurations. Inspect individual cells and navigate to saved results. For ordered parameters compare adjacent evaluated values; for unordered choices provide category comparisons without invented numerical neighbourhoods. Report neighbourhood size, range, average, median, best/worst, variability and proportion of profitable runs; disclose parameter-range edges, incomplete neighbourhoods and invalid/failed/cancelled/untested combinations. Do not interpolate untested combinations as actual observations. Distinguish isolated peaks from broad stable regions for human investigation; do not assign a new arbitrary stability score, automatically reject a strategy or alter WFA/qualification safeguards. Parameter stability alone does not establish future profitability.

**Future:** Three-dimensional optimization surfaces, advanced system parameter permutation and automated stable-region detection.

## 13.7 — Historical In-Sample and Out-of-Sample Testing Boundary (Revised)

**Scope: MVP v1 — scope boundary; no additional standalone feature.**

**MVP v1:** Retain historical in-sample and out-of-sample evaluation within the existing WFA infrastructure, covered in Portion 14. Ordinary Backtesting remains available for manually selected historical dates. Do not create a separate historical data-splitting workspace or mandatory separate evaluation procedure. The initial proposal for a separate two-period/three-period configuration facility was withdrawn; the additional three-period facility is deferred. The subsequent approved terminology supersession above governs: the earlier separate incoming-data Forward Testing activity is discontinued and applicable current-market simulation requirements move into Paper Trading. Preserve existing WFA qualification safeguards.

## 13.8 — Strategy Robustness Assessment (Revised)

**Scope: MVP v1 Partial**

**MVP v1:** Reuse approved independent instrument batch results, periodic performance reports, cost/slippage analysis, strategy/revision comparison, sensitivity analysis and comparative risk/return metrics. WFA provides historical out-of-sample evaluation in Portion 14; Paper Trading provides current-market simulated evaluation in Portion 15. Do not develop a separate robustness testing module, engine, workspace, new mandatory thresholds, arbitrary robustness score or new qualification restriction. A strategy may be designed for a particular instrument or condition; broad cross-instrument profitability is not mandatory. Distinguish independent results from portfolio performance and disclose comparison conditions.

**Future:** Monte Carlo simulation, randomized execution stress testing, automated market regime detection and advanced statistical robustness testing. Earlier cost and intrabar sensitivity deferrals remain in force.

## 13.9 — Selection of Strategies for Walk-Forward Analysis

**Scope: MVP v1**

**MVP v1:** From the strategy list, individual/batch backtest results, optimization results, sensitivity heatmap and comparison views, allow the user to select one or multiple configurations and open the same WFA configuration workspace with relevant information prepopulated. Preserve exact saved strategy revision, effective parameters, instrument configuration and applicable authoritative research evidence. Reuse fixed-candidate and qualification records rather than introduce a duplicate candidate management system. Do not automatically select the highest-ranked result, re-enter parameters unnecessarily, start WFA on navigation, or initiate Paper Trading. Applicable validation and existing fixed-candidate safeguards remain effective. Optimization ranking is not qualification. No additional shortlist-management workspace or mandatory manual approval procedure. Detailed WFA configuration, execution and qualification presentation belong to Portion 14.

## 13.10 — Saving and Reopening Optimization Results

**Scope: MVP v1**

**MVP v1:** Automatically preserve optimization activity history, including original strategy revision/effective parameters, instruments, timeframe, dates, capital, parameter ranges/steps/choices, all evaluated combinations and backtest references, original objective/constraints/ranking, start/completion times and lifecycle, exclusions/failures/cancellations/reuse, data and execution assumptions and subsequent ranking changes. Search and filter saved completed and partial activities. Reopen without execution, inspect individual results, re-rank when metrics are available, compare across optimization activities, reuse configuration for new activities, export CSV/Excel/JSON/PDF as applicable, rename, favourite, archive, restore and safely delete under Portion 12 retention and dependency safeguards. Store references to immutable saved results and data rather than duplicate complete backtests and datasets. Existing evidence reuse applies only to compatible valid results with matching authoritative identity; incompatible revisions, parameters, data or material assumptions must not reuse evidence incorrectly. No arbitrary automatic expiry or separate storage system.

## 13.11 — Functional Validation and Acceptance Criteria

**Scope: MVP v1**

**MVP v1:** Reuse and extend the existing automated test infrastructure. All applicable functional, integration and regression tests for implemented scope are mandatory. Verify the following minimum categories; they are not a cap on technical tests. Correct defects and repeat applicable tests under the active Global SOP. No separate test framework, independent review procedure, additional approval stage or qualification threshold is introduced.

| Category | Required validation |
|---|---|
| Strategy comparison | Saved metrics and configuration differences are accurate; baseline differences and missing values are correctly handled; noncomparable conditions disclosed; no underlying rerun merely to compare. |
| Strategy refinement | Earlier immutable revisions remain unchanged; rule and parameter differences are correct; restore creates a new revision; no unintended default or running-activity changes. |
| Grid Search | Every valid combination is evaluated or accounted for; workload reflects actual eligible independent instruments/episodes; fresh independent state and fixed comparable assumptions. |
| Parameter validation | Invalid typed values and cross-parameter combinations correctly rejected/excluded with reasons; non-selected effective values preserved. |
| Optimization ranking | Correct objective direction, balanced default calculation, valid negative outcomes, N/A, infinity disclosure, equal ranks and consistent ordering. |
| Optional constraints | User-selected criteria applied without changing original results; unsuccessful selection does not silently relax conditions or invalidate otherwise valid evidence. |
| Sensitivity | Graphs, heatmaps, fixed-parameter slices and neighbourhood statistics reconcile to recorded results; gaps and untested combinations are not fabricated. |
| Robustness | Reused analytical facilities are consistent with original results; independent research is not a shared portfolio; no added qualification rule. |
| WFA integration | Selected exact revision, effective parameters and authoritative research references transfer; navigation never starts execution; preserve fixed-candidate qualification. |
| Preservation | Reopen completed/partial optimization without rerun; original ranking retained; reranking, export, reuse and retention are correct. |
| Cancellation | Completed valid evaluations remain available and unfinished states remain explicit. |
| Evidence reuse | Incompatible research results cannot be reused incorrectly; existing lineage/dependency safeguards remain effective. |
| Qualification | Existing historical and WFA qualification and qualified Paper Trading admission remain effective; no bypass through ranking or navigation; no actual orders. |

Illustrative independently checkable Grid Search test: Fast EMA values 5, 10, 15, 20; Slow EMA values 10, 20, 30, 40; example strategy-specific constraint Fast EMA strictly less than Slow EMA. Of 16 combinations, 12 valid and 4 excluded. For five independent instruments with one eligible historical period each, 60 valid evaluations must be accounted for. This is a proposed test, not an executed result or a universal strategy constraint.

### Portion 13 — Repository comparison and implementation boundaries

Design-stage source observations at verified baseline commit `30bc12b092847ecfb1c68aedd93ef3249f6b2dd9`:

| Existing component(s) | Observed foundation and required extension |
|---|---|
| `core/walk_forward/optimizer.py`, `core/walk_forward/optimization_result.py`, `tests/walk_forward/test_optimizer.py` | Existing deterministic Grid Search, exact effective parameter validation, fresh backtest execution and account-return-minus-half-drawdown scoring; evaluations and selected parameters retained. Extend/reuse for standalone research without changing existing WFA scoring. |
| `core/backtest/backtest_result.py`, `core/backtest/performance_metrics.py`, `api/routes/backtest_routes.py` | Existing authoritative backtest result and account/trade metrics foundations. Reuse and extend for comparison, standalone optimization ranking, sensitivity and result access. |
| `core/research/models/registered_study.py`, `core/research/registered_study_registration.py`, `core/research/successor_backtest_research_coordinator.py`, `core/research/models/research_evidence.py`, `core/research/models/backtest_run_manifest.py`, `core/research/research_artifact_store.py`, `api/routes/research_routes.py` | Registered revisions/trials, parameter variants, independent membership episodes, activity status, evidence reuse, durable artifacts and provenance. Reuse for optimization execution, persistence and references; preserve research identity and actual population. |
| `core/walk_forward/runner.py`, `core/walk_forward/window_generator.py`, `core/walk_forward/result.py`, `core/walk_forward/metrics.py`, `core/runtime/walk_forward_runtime.py` | Existing rolling/expanding windows, optimization, out-of-sample evaluation, warm-up, per-window and aggregated metrics and stitched equity. Retain; detailed functional design belongs to Portion 14. |
| `core/research/models/qualification.py`, `core/research/models/wfa_qualification.py`, `core/research/candidate_wfa_service.py`, `core/research/sqlite_candidate_wfa_store.py`, `tests/research/test_m96_candidate_bound_wfa.py` | Existing fixed candidate identity, historical qualification and candidate-bound WFA records. Candidate service validates exact fixed parameters across windows; do not substitute adaptive research results for fixed-candidate qualification evidence. |

Public conceptual design references discussed: QuantConnect, AmiBroker, MetaTrader and StrategyQuant optimization, comparisons, parameter sensitivity and walk-forward methods. These are research references, not selected dependencies or commitments to reproduce their interfaces. No external claims are acceptance criteria; source observations are not runtime verification or proof of implementation of the newly approved scope. No application code, tests, dependencies or stored results are modified by this design append.

### Portion 13 completion status

11 approved decisions: 3 explicitly classified MVP v1 (13.9–13.11), 7 MVP v1 Partial (13.1–13.6 and 13.8), and one MVP v1 scope-boundary decision (13.7; no additional standalone feature). The approved cross-portion terminology change is consolidated here, not counted as an additional numbered decision. Counting 13.7 as an MVP v1 scope boundary for reporting only, cumulative design following verified append-only publication is 13 of 20 portions (65%), 172 decisions (15 MVP v1 including the scope boundary, 152 MVP v1 Partial, 5 Future). The original proposed Decision 13.8 on WFA was withdrawn without functional approval; its detailed design is reserved for Portion 14. Next portion: Walk-Forward Analysis. Publication and implementation remain separate.

# Portion 14 — Walk-Forward Analysis

Functional design approved in conversation on 13 December 2026. This portion consolidates 12 approved decisions. The approved terminology supersession in Portion 13 governs: Backtesting and WFA use historical data; Paper Trading uses incoming market observations; Live Trading is Future. There is no separate Forward Testing environment. Examples and numerical illustrations are not executed results. This planning record does not authorize implementation or protected Git operations.

## 14.1 — Walk-Forward Analysis Workspace

**Scope: MVP v1 Partial**

**MVP v1:** Provide a dedicated main-navigation WFA workspace with Configuration, Activities, Results and Qualification sections, consistent with Backtesting. Support two purposes using the same underlying WFA infrastructure: (a) research WFA, including user-configurable window settings and optional independent parameter optimization in each window, and (b) qualification WFA, evaluating the exact fixed candidate revision and effective parameters across every window under authoritative qualification configuration and evidence rules. Research WFA is not a substitute for fixed-candidate qualification. Show the purpose explicitly in configuration and results. Provide the direct navigation and prepopulated strategy/configuration selection approved in 13.9 without automatic execution. Qualification reporting explains the assessment and supporting evidence. No second WFA engine.

**Future:** Automatic parameter adaptation during Paper Trading.

## 14.2 — Walk-Forward Analysis Window Configuration

**Scope: MVP v1**

**MVP v1:** Retain existing rolling (constant-length moving IS) and expanding (fixed-start growing IS) windows. Research WFA supports selection of historical start/end dates, window mode, initial In-Sample (IS) length, Out-of-Sample (OOS) length and step interval, expressed in strategy candles. The saved strategy timeframe remains unchanged. Default research step equals OOS length; identify incompatible overlapping OOS configurations before execution because existing authoritative equity stitching requires strictly increasing, non-overlapping observations. Disclose gaps for configurations with uncovered periods. Preview actual calendar boundaries, count of complete windows, required preceding indicator warm-up observations, estimated evaluation workload, insufficient data and invalid settings. Do not count incomplete final windows as complete. Preserve existing qualification window configuration of 300 IS candles, 150 OOS candles, step 150 candles and rolling mode; research configuration cannot override it. Policy thresholds revised in 14.6–14.8 do not change this window configuration.

## 14.3 — Strategy and Parameter Configuration for WFA

**Scope: MVP v1 Partial**

**MVP v1:** Select saved strategy revisions and named parameter sets. Research WFA supports fixed effective parameters or window-specific Grid Search optimization using eligible strategy parameter ranges/choices under 13.4. Optimize only against the respective preceding IS observations; freeze selected parameters throughout its OOS window. Preserve all evaluated combinations, selected parameters and their lineage. Retain existing WFA optimization objective (account return percentage minus 0.5 times maximum equity drawdown percentage), separate from selectable standalone optimization objectives under 13.5. Qualification WFA must use the exact candidate parameters in every IS/OOS window, including the existing single-configuration evaluation safeguard. Do not automatically modify default or saved parameters or running activities. Reuse the common strategy and optimization engine.

**Future:** Automatic parameter adaptation during Paper Trading and AI-based parameter selection.

## 14.4 — Walk-Forward Execution and Capital Management

**Scope: MVP v1 Partial**

**MVP v1:** Preserve the existing independent-window execution methodology. Each independent IS evaluation and OOS window starts with the declared initial capital and fresh account, strategy, order, position and risk state; no open positions, pending orders or risk counters carry between independent windows. Eligible preceding observations may warm indicators without scored warm-up trades or future leakage. Selected effective parameters stay fixed during each corresponding OOS window. Apply applicable approved execution, charges, slippage and end-of-window valuation/liquidation policy. Report open positions and unrealized value accurately without falsely treating them as completed trades. Reuse authoritative existing equity stitching to compound successive non-overlapping OOS relative equity performance. Exclude IS profits from consolidated OOS performance. Clearly distinguish stitched analytical equity from continuous account execution and from independent raw window profits. Retain existing stitching integrity safeguards, including valid positive starting equity, strictly increasing non-overlapping timestamps and finite results.

**Future:** Continuous cross-window position, capital and trading-state carry-forward simulation.

## 14.5 — Walk-Forward Analysis Results and Performance Reporting

**Scope: MVP v1 Partial**

**MVP v1:** Provide Overview, Window Analysis, Equity and Drawdown, Parameter Analysis, Trade History, Configuration, Reliability and Qualification sections. Reuse applicable Portion 12 reporting and detailed result navigation. Overview includes initial capital, stitched final equity, combined OOS return, maximum stitched drawdown, completed/profitable/losing windows, consistency ratio and completed trades, with relevant execution status and configuration. Show individual window IS and OOS periods, performance, drawdowns, selected parameters and optimization results; open corresponding detailed saved backtest records including trade/order history. Show stitched OOS equity and drawdown, original strategy/configuration/data/execution identity, warnings, gaps and incomplete windows. Keep IS/OOS results distinct; preserve losing and zero-trade windows. Disclose independent window capital versus stitched equity; exclude IS results from OOS totals. Reuse authoritative consistency and stability metrics, subject to the explicit qualification policy supersession in 14.6–14.8. Profitable research WFA results alone do not establish Paper Trading eligibility.

**Future:** Advanced Walk-Forward Matrix analysis across multiple window-length combinations.

## 14.6 — Industry-Aligned WFA Qualification Criteria (Revised)

**Scope: MVP v1**

**Approved supersession:** The following industry-aligned framework replaces the earlier six-criterion WFA performance qualification policy, including the earlier mandatory account return variance-based stability criterion. It explicitly supersedes earlier statements that WFA qualification criteria must remain unchanged, including applicable Parts 9–13 boundaries, only to the extent of this approved change. Existing fixed-candidate identity, historical qualification, chronological integrity, evidence validity and qualified Paper Trading admission safeguards remain effective. Existing qualification window configuration and WFA optimization objective remain unchanged. The numerical defaults are practitioner-informed Kanasu choices, not universal industry standards. There is no universal numerical WFA PASS/FAIL standard.

| Qualification criterion | Approved default |
|---|---|
| Overall OOS profitability | Positive, both average independent-window account return and stitched OOS return (14.7) |
| Walk-Forward Efficiency (WFE) | At least 50% |
| Profitable OOS windows | At least 60% |
| Maximum single-window profit concentration | Strictly less than 50% of total net OOS profit |
| Maximum individual-window equity drawdown | No more than 20% |
| Maximum stitched equity drawdown | No more than 20% |
| Minimum completed WFA windows | At least 5 |

**MVP v1:** Assess all seven criteria under the active authoritative policy, with transparent criterion-wise actuals, thresholds, outcomes and explanations. Valid evidence must satisfy all applicable criteria for a qualification PASS. Retain variance-based account return stability and optimization stability as informational metrics, not additional mandatory criteria. Support Eligible, Rejected, Insufficient, Invalid and Not assessed presentation; distinguish evidence validity, performance verdict, current-policy assessment and overall Paper Trading eligibility. Insufficient evidence cannot qualify. No research/adaptive WFA result may replace exact fixed-candidate qualification evidence. WFA PASS alone does not bypass other Paper Trading admission requirements. Preserve historical decisions under their original policy and identify superseded assessments. Threshold configurability and reassessment follow 14.8.

## 14.7 — Qualification Metric Calculations

**Scope: MVP v1**

**MVP v1 — Walk-Forward Efficiency:** Compare the duration-normalized arithmetic net account returns of the selected IS results and corresponding OOS results. Use scored strategy candle counts and the same annualization basis for both sides; do not substitute CAGR or treat overlapping IS windows as one continuous account. For each side, divide the sum of applicable window account-return percentages by the sum of its scored candle counts (equivalently, candle-count-weighted mean of per-candle arithmetic returns); WFE is 100 times the OOS rate divided by the IS rate. A common annualization factor cancels in the ratio. Example: IS return 6% over 300 scored candles, OOS return 2% over 150 scored candles, WFE = 66.666…%. Use authoritative net account return, not gross trade-only profit. Where the IS rate is non-positive or the denominator/required observations are unsuitable, report WFE undefined, not a fabricated zero or infinity; undefined required WFE cannot qualify. WFE above 100% is valid. Include the selected IS result for each complete corresponding window; do not combine all rejected parameter candidates into the selected IS performance.

**MVP v1 — Profit concentration:** On the common independent-window initial-capital basis, calculate the largest positive OOS window net account profit divided by total net account profit of all OOS windows, multiplied by 100. Include loss-making windows and zero outcomes in the denominator. Do not substitute gross profits or stitched equity contributions. Example net account profits ₹2,000, ₹1,500, −₹500, ₹1,000, ₹1,000 total ₹5,000; concentration 40%. Concentration can exceed 100% if losses offset gains. If total profit is non-positive, the positive-profitability requirement fails and concentration is not a meaningful qualifying ratio. Equality at the default 50% concentration threshold fails.

**Other safeguards:** Overall profitability requires strictly positive average independent-window account return and strictly positive stitched return, preserving existing positive-return checks. Profitable-window ratio = count of strictly positive OOS account returns / count of completed OOS windows. Include valid zero-trade and losing windows; do not omit them to improve eligibility. Use existing authoritative individual and stitched equity drawdown calculations and valid completed-window counts. Fewer than the policy minimum completed windows is insufficient evidence; incomplete/cancelled analyses cannot qualify merely from partial results. Missing required valid metrics cannot establish PASS. Retain informational account return stability, optimization stability, completed trade count, profit factor, Sharpe/Sortino ratios and trade expectancy, with applicable Portion 12 definitions and N/A handling. No additional thresholds for these informational metrics.

## 14.8 — Qualification Policy Configuration and Management

**Scope: MVP v1**

**MVP v1:** Provide Settings → Qualification Policy → Walk-Forward Analysis, with Save Changes, Restore Defaults, Cancel and Policy History. Maintain one active authoritative saved WFA qualification policy. The overall strictly positive profitability requirement remains mandatory and non-editable. Permit editing the six other criteria's thresholds (WFE, profitable-window percentage, exclusive maximum profit concentration, maximum individual drawdown, maximum stitched drawdown, minimum completed windows). Validate settings; invalid settings cannot be saved. Each saved policy change creates a new immutable policy version, including restoration of default values when changed. Prior assessments retain their policy identity, actual metrics, evidence and decisions. No strategy-specific threshold relaxation, hidden per-strategy policy override or silent mutation of prior records. Historical Backtesting qualification policy remains separate.

Where compatible saved fixed-candidate evidence contains the required authoritative valid metrics, reassess against the active policy without unnecessarily repeating historical execution. Preserve earlier assessments; current eligibility must reflect the active policy, not an obsolete PASS. Explain when valid compatible evidence or required new metrics are unavailable and new analysis is necessary. Do not automatically initiate Paper Trading after policy changes or reassessment. Treatment of already-running Paper Trading activities following policy changes belongs to Portion 15.

## 14.9 — Walk-Forward Analysis Execution Management

**Scope: MVP v1**

**MVP v1:** Reuse and extend approved Portion 11 research job/activity facilities for WFA. Display strategy revision, instrument, purpose (research or qualification), status, actual completed/total windows, current operation and distinct progress for individual simulations. Allow multiple activities within available resources, queue excess work, continue on server independently of browser closure, preserve completed valid evaluations when cancelled, support safe interruption/recovery and retry with original configuration and distinct attempt history, prevent duplicate submissions, and preserve immutable running configurations. Allow inspection of completed windows during activity where available. A cancelled/incomplete planned analysis cannot receive final qualification PASS based only on completed windows. Do not create a separate execution management system.

## 14.10 — WFA Evidence Preservation and Reuse

**Scope: MVP v1**

**MVP v1:** Persist exact strategy/candidate revision and effective parameters, instruments, timeframe, dates, capital, IS/OOS/step/mode configuration, all optimization evaluations and selected parameters, individual IS/OOS result references, stitched equity/drawdown and aggregate metrics, qualification policy and criterion-wise assessment, dataset/version and execution assumptions, activity status/interruption/attempt history. Reuse existing content-addressed research artifacts, immutable candidate identities and qualification records. Reference compatible existing datasets and backtest results without unnecessary duplication. Reopen without execution; compare saved analyses; reassess against active policy where compatible valid evidence suffices; reuse configuration to prepare a new activity; export CSV, Excel, JSON and PDF as applicable; rename, favourite, archive, restore and delete only under previously approved dependency-safe retention safeguards. No arbitrary automatic expiry. Changes to strategy, effective parameters, data, material execution assumptions or window settings require identity validation and may require new execution. Preserve earlier result and assessment records; never use incompatible evidence for qualification.

## 14.11 — WFA Dashboard and Strategy Management Integration

**Scope: MVP v1**

**MVP v1:** Complete the Portion 13 terminology supersession by replacing the former Forward Testing Dashboard box with WFA, preserving seven-box layout. Display distinct strategies evaluated, total WFA activities, completed, running, queued, failed/cancelled activities and strategies eligible for Paper Trading under all applicable requirements. Distinguish distinct strategy counts from activity counts, and use authoritative lifecycle and eligibility; clicking metrics opens corresponding filtered WFA views. Integrate WFA performance (including return and WFE) and current Paper Trading qualification into the existing Strategies list alongside Backtesting and Paper Trading summaries. Clicking WFA metrics opens the identified detailed result; clicking eligibility opens the criterion-wise assessment. Identify exact strategy revision/effective configuration; distinguish research results from qualification results and current versus superseded policy assessments. Do not present missing metrics as zero or confuse historical WFA with incoming market observations. No automatic Paper Trading initiation or separate management workspace.

## 14.12 — WFA Functional Validation and Acceptance Criteria

**Scope: MVP v1**

**MVP v1:** Reuse and extend existing automated functional, integration and regression tests. Correct defects and repeat applicable tests under the active Global SOP. No additional approval procedure or separate testing framework. The following are mandatory minimum functional validation categories, not a limit on technical tests.

| Category | Required verification |
|---|---|
| Window generation | Rolling/expanding lengths, steps, previews, actual dates, gaps, warm-up and complete-window counts; reject incompatible overlapping OOS. |
| Chronological integrity | No future leakage; strictly preceding eligible warm-up; no scored warm-up trades; no duplicate OOS observations. |
| Optimization | IS-only selection, deterministic existing WFA objective, exact effective parameter validation, preserved candidates and frozen OOS parameters. |
| Fixed candidate | Exact strategy revision and parameters in every window; research/adaptive WFA cannot substitute for qualification. |
| Capital management | Independent initial capital/state, no carry-forward of positions/orders/risk counters; correct final open-position valuation. |
| Financial reporting | Authoritative returns, costs, equity, drawdown and individual/aggregate metrics; IS performance excluded from OOS totals. |
| Stitching | Existing relative compounding, non-overlap and finite/positive starting-equity safeguards; distinguish analytical stitched equity from continuous execution. |
| WFE | Duration-normalized selected IS/OOS arithmetic account return rates; differing IS/OOS lengths; expanding windows; invalid/non-positive denominator and valid WFE >100%. |
| Concentration | Independent net account profits, losses included, valid >100% cases, non-positive total and exact threshold handling. |
| Qualification | Evaluate all seven criteria, accurate evidence status and outcome; preserve other historical and Paper Trading admission requirements. |
| Policy | Valid settings, immutable versions, default restoration, current-policy eligibility and compatible evidence-based reassessment. |
| Evidence | Immutable original results/assessments, provenance, history, exports, safe retention and no incompatible evidence reuse. |
| Activities | Queuing, actual progress, cancellation, recovery, retry, duplicate prevention and preservation of partial results without premature PASS. |
| Integration | Correct Dashboard counts and strategy revision/configuration-specific WFA and qualification navigation; no obsolete Forward Testing workspace. |
| Admission and regression | No eligibility bypass, preserve prior Backtesting/research/security protections and exact candidate identity; no actual orders in MVP v1. |

Minimum default-policy boundary tests (criterion-wise; satisfying one criterion does not establish eligibility): WFE 50% passes and 49.99% fails; profitable-window ratio exactly 60% satisfies criterion; concentration 49.99% passes and 50% fails; either individual or stitched maximum drawdown exactly 20% passes and 20.01% fails; four completed windows insufficient, five satisfies count criterion; zero overall OOS return fails positive profitability; undefined WFE cannot qualify; cancelled/incomplete analysis cannot qualify. These are proposed test cases, not executed results. Preserve existing exact numeric boundary and financial evidence validation protections as applicable to revised policy.

### Portion 14 — Repository comparison and implementation boundaries

Design-stage source observations at verified baseline `b732d4d4be54d4bf9d2cfb52175a3f9735e91c76`:

| Existing component(s) | Observed foundation and required extension |
|---|---|
| `core/config/walk_forward_config.py`, `core/walk_forward/window_generator.py` | Existing rolling/expanding candle windows; 300/150/150 rolling qualification configuration. Expose research settings and preview, preserve authoritative qualification configuration. |
| `core/walk_forward/runner.py`, `core/walk_forward/optimizer.py`, `core/walk_forward/optimization_result.py` | Existing independent IS optimization and OOS engine runs, preceding warm-up, selected parameters and evaluation records. Reuse for both purposes; preserve fixed-candidate and scoring safeguards. |
| `core/walk_forward/equity_stitcher.py`, `core/walk_forward/metrics.py`, `core/walk_forward/result.py` | Existing independent-window metrics, finite/chronological equity stitching, aggregate consistency and return variance-based stability, and earlier six-criterion verdict. Extend authoritative selected IS/OOS metrics and revised policy evaluation; retain original historical verdicts and informational stability. Existing source is not implementation of newly approved qualification policy. |
| `core/research/models/qualification.py`, `core/research/models/qualification_policy.py`, `core/research/models/wfa_qualification.py`, `core/research/candidate_wfa_service.py`, `core/research/sqlite_candidate_wfa_store.py`, `tests/research/test_m96_candidate_bound_wfa.py` | Existing immutable historical qualification policy foundation, candidate/evidence identities, exact fixed-parameter evaluation, validation and persisted WFA assessment. Extend WFA policy versioning and evidence compatibility/reassessment separately from historical qualification. Preserve qualified Paper Trading admission and evidence integrity while explicitly superseding the old WFA performance policy. |
| Existing registered research/job/artifact storage, common Backtesting results, dashboard and strategy-management foundations | Reuse and extend for WFA progress, result persistence, comparison, reporting and navigation as applicable. Verify actual interfaces and tests during implementation. |

Public conceptual design references discussed: AmiBroker, QuantConnect, TradeStation, StrategyQuant and CFA Institute. Industry practices informed the approved decisions; the Kanasu defaults and duration-normalized calculation choices are not represented as universal standards. External claims were not independently reverified during consolidation; no selected dependency or exact third-party interface replication is required. No application code, tests, dependencies or stored results have been modified or runtime-tested during this design consolidation. The revised WFA policy, reporting and other extensions remain implementation work.

### Portion 14 completion status

12 approved decisions: 8 MVP v1 (14.2 and 14.6–14.12), 4 MVP v1 Partial (14.1, 14.3–14.5). The approved policy supersession is consolidated under 14.6–14.8, not counted separately. Following verified append-only publication, cumulative functional design is 14 of 20 portions (70%), 184 approved decisions (23 MVP v1 including 13.7 scope boundary, 156 MVP v1 Partial, 5 Future). Publication and implementation remain separate. Next portion: Paper Trading.

# Portion 15 — Paper Trading

**Scope and objective:** Extend the existing qualified Paper Trading infrastructure into an automated, persistent, multi-strategy simulation using incoming market observations, one common virtual trading account and portfolio, and the common trading engine. Preserve exact qualified configurations, applicable historical qualification, revised WFA qualification (Portion 14), market data integrity, strategy rules and financial safeguards. No actual market orders in MVP v1. Examples and numerical values discussed during design are illustrative, not mandatory defaults or limits.

**Approved supersession:** Decisions 15.3–15.5 explicitly replace the proposed independent strategy capital allocation model with one shared account and first-come, first-served order processing. They supersede prior deferral or exclusion of shared-capital execution and basic portfolio-level risk management only for Paper Trading, including applicable earlier strategy, execution and portfolio boundaries. The common account is not a sum of separately funded strategy accounts. Independent historical Backtesting and WFA capital/state and their existing qualification/evidence methodologies remain unchanged. Advanced shared-capital historical portfolio backtests, multi-instrument decision logic and multi-leg strategies remain subject to previously approved Future boundaries. Future Live Trading should reuse applicable common functionality; actual brokerage execution and actual account authority remain Future. The terminology supersession in Portion 13 remains effective: no separate Forward Testing environment.

## 15.1 — Paper Trading Workspace

**Scope: MVP v1 Partial.**

**MVP v1:** Provide Overview (overall operational status, account capital/equity/P&L and active strategies), Configuration (qualified strategy selection and activation), Active Strategies (individual monitoring and controls), Positions (open simulated positions), Orders (pending, executed, rejected and cancelled simulated orders), Performance (strategy and overall account performance), and History (prior activities and completed trades). Reuse common positions, orders and reporting components addressed in Portions 16–17 instead of duplicating them. Extend existing engine/service, incoming-market runtime, warm-up, qualified campaign admission and persistence, API and frontend infrastructure; do not introduce another independent trading engine. Multiple qualified strategies can operate concurrently on the server independently of browser closure/logout. Use the same applicable strategy rules as Backtesting and WFA. Keep overall and individual execution states, market data connectivity and financial performance distinct. Integrate the previously approved Paper Trading Dashboard box and Portfolio box using matching authoritative scopes and valuations. Opening a page must not start or stop execution. Label all financial records simulated; exclude historical research profits from account balances.

**Future:** Actual Live Trading and automatic strategy parameter adaptation.

## 15.2 — Strategy Eligibility and Admission to Paper Trading

**Scope: MVP v1.**

Retain and extend existing qualified Paper campaign admission, candidate and evidence integrity safeguards. Before activation, validate current historical Backtesting qualification, applicable current revised WFA qualification, exact candidate revision and effective parameters, valid supporting evidence and current qualification authority, and supported instrument, timeframe and data provider. Display eligible, ineligible, not assessed and reassessment-required configurations with understandable reasons and navigation to evidence; preserve distinctions between invalid, insufficient and failed evidence. Only eligible configurations may initiate trading. Qualification does not transfer automatically to a changed strategy or effective configuration. Reuse valid compatible evidence rather than require redundant historical runs. No additional profitability thresholds or separate manual approval procedure.

Separately check operational readiness: configuration, common account readiness and available capital/margin as applicable, valid data provider and instrument, historical warm-up and market session. A closed market is not a qualification failure; an otherwise ready strategy can wait for the next eligible session. Capital requirements apply at account/order level under 15.3–15.5, not through per-strategy allocation. Extend existing certified 5m/15m, NSE cash-equity and Angel One implementation boundaries according to previously approved supported instrument, timeframe and market data requirements; enable each supported configuration only after applicable validation. Existing limitations are not new permanent product restrictions.

## 15.3 — Common Paper Trading Account and Capital Management (Revised and Approved)

**Scope: MVP v1 Partial.**

**MVP v1:** One simulated trading account, one capital pool and one portfolio shared by all running strategies. No mandatory strategy-wise capital allocation, reserved strategy budgets or independent virtual account balances. Each strategy independently evaluates its own rules, position sizing, quantities, risk restrictions and signals. Process eligible orders first-come, first-served, with chronological and consistent processing and prevention of double use of available funds; no strategy-specific preferential funding. Account-level funds, margin utilization, portfolio equity, common financial transactions and account risk rules are authoritative. Reserve applicable funds/margin for pending orders until execution or cancellation, and update account records on confirmed simulated execution. Release funds according to valid settlement/margin/account rules. Reject unaffordable fixed-quantity orders instead of silently reducing size; preserve approved dynamic sizing and lot rules. No automatic retry of old missed/rejected signals as if they were new eligible signals. Subsequent valid signals may use newly available funds. Identify the originating strategy for each order, trade and position, maintaining strategy-specific performance without independent capital accounts. At applicable account-level risk limits, restrict new entries across strategies while keeping necessary protective and risk-reducing exits operational.

**Future:** Multiple separate simultaneously active trading accounts and advanced portfolio optimization. The earlier proposal to allocate fixed amounts/percentages and maintain strategy-specific capital balances is rejected, not a deferred MVP requirement.

## 15.4 — Account-Level Risk Management

**Scope: MVP v1 Partial.**

**MVP v1:** Apply common account controls in addition to approved strategy risk rules. Offer optional user-configurable maximum daily loss (amount in currency or percentage), maximum portfolio drawdown (percentage), maximum daily completed trades (number), maximum simultaneous open positions (number), maximum capital utilization (percentage), and manual emergency suspension of new entries. Mandatory funds, margin and order-validity checks remain enabled. No arbitrary numerical defaults or mandatory additional limits were approved. Calculate daily loss from realized and unrealized P&L changes and applicable charges without double deduction or external capital movements; percentage reference is beginning-of-day equity. Measure portfolio drawdown against the applicable equity high-water mark with adjustment for external capital movements. Respect applicable limits at their relevant boundaries and retain authoritative risk counters.

At an applicable limit restrict new entries; cancel pending entry orders on account-wide loss/drawdown suspension. Continue existing stops, targets, risk-reducing exits, market monitoring and performance recording. Do not automatically liquidate solely on a daily loss breach. Daily loss/trade restrictions reset at the next applicable trading session subject to remaining checks. Funds and open-position restrictions can clear when sufficient capacity is available. Drawdown and manual emergency suspensions require explicit user action and applicable validation; user action does not bypass a still-applicable mandatory or enabled risk limit. Record restriction reason, time and account state. Preserve restrictions through interruptions and restarts.

**Future:** Advanced correlation, sector exposure, VaR, hedging and automated risk-based capital redistribution.

## 15.5 — Order Processing Across Multiple Strategies

**Scope: MVP v1 Partial.**

**MVP v1:** Common order processing and chronological first-come, first-served prioritization, with consistent reproducible ordering for identical timestamps. No preference based on historical ranking/profitability. Validate/reserve common funds and margin without concurrent double utilization; retain strategy-defined sizing, order identity, ownership, order/fill history, rejected-order reasons, duplicate prevention and actual simulated fills/charges. Preserve all applicable order validity, instrument and risk checks and approved sufficient-liquidity full-quantity execution (no arbitrary volume participation or synthetic partial fills).

When strategies trade the same instrument, display the consolidated account position while retaining attributable strategy position quantities, entry prices, protective orders, targets and P&L. An exit for one strategy shall not inadvertently close another strategy's quantity or reverse the combined position. For a netted instrument and trading product, reject conflicting new opposing entries that would unintentionally reduce/close another strategy's position; explain the rejection. Risk-reducing/protective exits remain operational during entry restrictions and must respect actual remaining quantity. Preserve account-level accounting and strategy attribution without duplicate balances.

**Future:** Advanced cross-strategy order netting and independent opposing-position management in a netted trading product.

## 15.6 — Paper Trading Start, Pause, Resume and Stop Controls

**Scope: MVP v1.**

Provide individual strategy and applicable account-wide controls: Start activates the selected qualified configuration after validation; Pause suspends new entries and cancels pending entry orders while continuing existing position management; Resume restores new-entry permission after applicable qualification, readiness and risk validation; Stop disables new entries, manages remaining positions through valid exits, then terminates the activity; Square Off & Stop cancels pending entries, closes positions through valid simulated execution when executable and stops the relevant activity. Display stopping/outstanding-exit status until obligations are resolved, not a false completed stop. Keep stop-loss, trailing stop, profit targets, ordinary exit signals and position valuation active during pause/graceful stop as applicable. Preserve strategy ownership; individual controls must not interfere with other strategies' positions.

Provide explicit Square Off & Stop Strategy and Square Off & Stop All controls, with confirmation to prevent accidental execution. Account-wide square-off closes all simulated positions and suspends all strategies. If market closed or eligible prices unavailable, report outstanding exit instructions and do not fabricate executions. Controls must reflect authoritative server state and persist manual restrictions. Ordinary Start is sufficient authorization for simulated execution, not an additional approval workflow.

## 15.7 — Paper Trading Market Data and Execution Methodology

**Scope: MVP v1 Partial.**

**MVP v1:** Reuse the common chronological strategy and execution logic, live market data distribution, completed-candle evaluation and incoming market update processing. Keep the exact approved strategy timeframe and rules: ordinary signals evaluated on completed strategy candles; finer incoming eligible observations may execute orders, value positions and monitor protective exits without waiting for the next primary candle closure. No retroactive execution at a completed candle's earlier open or use of future observations. Market buys prefer eligible best ask and market sells eligible best bid; when unavailable, a valid current last traded price may be used under an explicitly identified fallback execution model. No stale/missing/ineligible price authorizes a fill. Limit executions must respect limits; stop-market orders use eligible execution prices after triggering; stop-limit activation does not guarantee execution and limits remain binding; trailing protection dynamically updates approved effective trigger. Respect applicable order types, tick/lot sizes, validity, risk, schedule, margin, capital and linked protective order safeguards.

Simulate entire requested quantity when execution conditions are met, assuming sufficient liquidity; disclose this assumption and that simulated fills are not guaranteed actual market fills. No artificial volume participation limits or volume-driven synthetic partial fills. Apply approved configurable slippage and applicable simulated brokerage, taxes and charges without violating limit prices or double counting. Preserve price evidence, fallback/model and assumptions. Use current-market observations for execution and historical data for preceding warm-up/reconciliation, not retrospective fills. Reuse existing live runtime, candle processor and causal reconciliation mechanisms, extending them for the shared account. Actual broker orders prohibited.

**Future:** Advanced order-book and queue modelling, market impact and liquidity-constrained partial-fill simulation.

## 15.8 — Common Trading Engine and Cross-Environment Code Reuse

**Scope: MVP v1 Partial.**

**MVP v1:** Maximize reuse of applicable strategy rules, indicators, entry/exit logic, position sizing, strategy risk management, order lifecycle, protective exits and performance calculations across Backtesting, WFA and Paper Trading, with a foundation for future Live Trading. Use shared components rather than successive copies of complete engines; extend or replace only environment-specific components. Backtesting uses historical observations and independent simulated capital; WFA uses historical-window analysis/optimization and qualification with independent approved state; Paper Trading uses incoming market data, simulated execution, common account and operational controls. Reuse applicable simulated execution logic across historical and current simulations while respecting chronological evidence, observation availability and account differences. Test shared behaviour for equivalent inputs/conditions and preserve environment-specific safeguards. Identical strategy rules do not imply identical financial results; shared capital, observation availability, latency and fills can legitimately differ.

**Future:** Live Trading reuses applicable common and Paper Trading functionality, replacing simulated execution and virtual account authority with actual broker execution, actual account records and brokerage reconciliation. No actual trading or additional independent engine in MVP v1. WFA optimization/qualification is not a running strategy's automatic parameter adaptation.

## 15.9 — Effect of Qualification Policy Changes on Running Strategies

**Scope: MVP v1.**

Reassess affected running configurations automatically against the current active qualification policy using compatible valid saved evidence where possible. If eligibility remains valid, continue normally. If eligibility is lost, reassessment pending or eligibility cannot be established, suspend new entries and cancel pending entry orders for the affected configuration. Continue managing existing positions, including stop-loss, targets and valid exits; do not liquidate solely due to qualification policy changes. Preserve historical performance and original assessment records. When eligibility is restored, allow explicit user resumption subject to other applicable checks. Do not override manual, operational or risk suspensions. Show current qualification and operational status separately; navigate to relevant current assessment and explain unsatisfied criteria or missing evidence. Unaffected eligible strategies continue normally. No additional qualification system or mandatory periodic backtesting is introduced. Preserve the revised policy, compatible evidence reassessment and exact configuration safeguards in Portion 14.

## 15.10 — Market Data Interruptions and Automatic Recovery

**Scope: MVP v1.**

Extend existing provider reconnect, warm-up and causal gap reconciliation safeguards to the common account and concurrent strategy runtime. Suspend affected new entries and unsupported executions during interruption. Attempt automatic reconnection/retry, authorized reauthentication where supported (request intervention when required), resubscription, duplicate/chronological validation and reconciliation of missing observations, strategy/indicator state, pending orders, positions and account records. Use authoritative missing historical candles to restore state when obtainable; do not retrospectively execute missed entries or fabricate historical exits during gaps. If a protective trigger was crossed during interruption, reconcile its state and any applicable outstanding exit, executing only at a valid eligible current price after recovery. Preserve protective obligations and report gaps/unavailable valuations and execution reliability impacts. No silent substitution of stored or stale data for valid live observations.

Persist authoritative account balance, financial transactions, open positions, pending orders, completed trades, protective/trailing state, exact strategy revisions, indicator state or reconstruction inputs, account and strategy risk counters, manual controls, qualification associations and interruption records. Recover without resetting capital, risk counters or performance, duplicating orders or generating fictitious executions. Automatic resumption only after successful state reconciliation, current qualification and all applicable readiness/risk checks; never override manual stop/pause, qualification restriction or risk suspension. Restrict affected activities for individual data failures; suspend account-wide new entries if common-account integrity cannot be established. If recovery fails, remain restricted and notify user. Server execution is independent of browser closure/logout, subject to actual runtime availability.

## 15.11 — Trading Sessions and Continuous Operation

**Scope: MVP v1.**

Once activated, strategies continue across trading days without daily manual activation. Distinguish strategy operation, relevant exchange trading sessions and provider authentication sessions. Before market opening prepare authorized connectivity, missing historical data, account reconciliation and indicator warm-up. During eligible sessions evaluate strategies, execute simulated orders, manage positions and enforce risk. Apply approved scheduled exits/intraday square-off rules near closing; after closing finalize daily records, reconcile positions and perform approved historical data updates. Preserve account and strategy state during overnight/weekends/holidays and wait for the next applicable trading session. Use actual instrument/exchange calendars, schedules and session boundaries; no fictitious closing-market fills. Intraday positions subject to applicable square-off requirements; carry-forward/delivery positions may remain open subject to applicable gaps, margin, expiry, settlement and instrument rules. If required exits cannot execute, preserve and report outstanding exposure.

Reset daily trade counters and daily loss baseline once per applicable trading day, including restart scenarios; do not reset common capital, cumulative P&L, overall drawdown history, carry-forward positions, strategy parameters, qualification evidence or manual controls. Display Running, Waiting for market opening/next session, Authentication required, Recovering, Paused, Stopped and applicable earlier approved interruption/error/unknown states based on authoritative records. Automatic preparation must not override current manual, qualification or risk restrictions. Authentication automation is subject to authorized supported provider procedures.

## 15.12 — Paper Trading Strategy Performance Measurement

**Scope: MVP v1 Partial.**

**MVP v1:** Derive strategy-wise realized, unrealized and net P&L, completed trades, winners/losers, win rate, profit factor, expectancy, average profit/loss, maximum monetary drawdown, charges, capital/margin utilization, cumulative P&L curve and contribution to overall portfolio return from attributable simulated records. Consolidate actual account equity and overall performance without inventing separate strategy capital/equity balances. Do not fabricate conventional strategy account return percentages or metrics requiring an independent equity base. Clearly distinguish contribution to common-account return from individual return. With no external cash movements, contribution equals attributable net P&L divided by common initial capital for the matching reporting period (expressed as a percentage); account return uses same account denominator. Apply appropriate cash-flow-adjusted calculations when external capital movements occur; precise financial formulas and reporting scope belong to Portions 16–17. Identify unattributed account adjustments separately rather than falsely assign them to strategies or double count; distinguish missing/undefined values from zero. Reconcile strategy contributions and overall performance for matching scope and valuation.

Extend the previously approved Strategies list with Paper Trading P&L/performance links opening the relevant detailed report, identifying revision, effective configuration and period. Keep Backtesting, WFA and Paper Trading results separate; no research profits in account balances. Retain revision-wise and activity-wise history. Reuse common reporting, Portfolio and Dashboard facilities.

**Future:** Advanced risk-adjusted strategy attribution and capital-efficiency analytics.

## 15.13 — Paper Trading Activity History and Continuity

**Scope: MVP v1.**

Preserve continuous common-account financial history independently of strategy start/stop/restart, new revision activation, server restart, logout and reopening. No automatic capital reset. Retain immutable applicable strategy revision, effective parameters, qualification evidence, activation period, orders, fills, charges, positions, risk events, interruptions and operational actions. Allow combined strategy performance and individual revision/activity inspection with correct period and scope. A new revision must meet applicable qualification; existing positions remain managed by their original approved configuration until closed, with no silent takeover. Filter, compare, archive and export activity records using common reporting facilities. Archiving shall not remove account financial transactions or alter historical performance. No automatic expiry or deletion of trading history. Preserve prior account periods through explicit non-destructive reset under 15.15.

## 15.14 — Paper Trading Configuration and Strategy Activation

**Scope: MVP v1.**

Select one or multiple eligible exact configurations and prepopulate applicable instrument, strategy timeframe, parameters, sizing, strategy risk and protective rules from the qualified configuration; show common account, available funds, market data and qualification/readiness results. No repeated parameter entry, unnecessary qualification runs, mandatory per-strategy funding or additional approval procedure. One explicit Start action initiates selected configurations after applicable checks. Independently validate batch selections; one failed configuration does not unnecessarily prevent other eligible ones from starting. All activated strategies use the same common account and active account-level risk controls. Start during the current or next eligible session; no mandatory end date. Preserve exact revision/effective configuration for running activity; editing the strategy shall not silently change it. Configuration changes require applicable qualification revalidation; prevent unintended duplicate activation. Retain persistent activation and failure/restriction records.

## 15.15 — Paper Trading Account Funding and Reset

**Scope: MVP v1.**

Provide configurable initial virtual capital, add funds, withdraw funds, capital movement history and optional explicit account reset. Deposits/withdrawals may occur while strategies run if applicable funds, reservations and margin requirements remain satisfied; reject withdrawals that violate these requirements. External virtual cash flows are not trading profits or losses. Track net contributed capital and cash movements separately from actual simulated P&L/equity and use appropriate cash-flow-adjusted performance/risk calculations. Record authoritative capital transactions without double counting.

Reset is explicitly user-initiated and non-destructive: ensure all strategies stopped, pending orders cancelled and open positions closed through valid simulated execution before starting a new account period with specified virtual capital. No fabricated exits, silent reset or automatic deletion of prior financial history or strategy qualification evidence. Archive and retain access to earlier account-period records; distinguish active account from historical periods. Multiple simultaneously active Paper Trading accounts remain Future.

## 15.16 — Paper Trading Monitoring and Operational Transparency

**Scope: MVP v1 Partial.**

**MVP v1:** Show authoritative overall and individual execution states, plain-language reason for waiting or restriction, last strategy evaluation, latest relevant observation and timestamp/freshness, next expected evaluation where calculable, open positions, account/strategy P&L and auto-refreshed performance. Provide recent strategy decision history, including no-entry explanations, entry/exit signals, execution events, trailing updates, rejected orders, risk events, connection interruptions and relevant indicator values, conditions, prices and risk checks where needed for explanation. Retain material decisions, orders, risk events and operational changes and expose essential technical errors for troubleshooting without requiring interpretation of logs. Do not unnecessarily persist every market tick as a diagnostic log. Display actual server state and stale/unknown/unavailable conditions accurately rather than infer execution from UI/browser state. Integrate approved dashboard and common reports; notification design belongs to Portion 18.

**Future:** Advanced telemetry, detailed latency analytics and exhaustive tick-level diagnostic logging.

## 15.17 — Paper Trading Functional Validation

**Scope: MVP v1.**

Reuse and extend existing automated tests and applicable integration/end-to-end validation. Implement and verify all approved MVP behaviour before declaring functionality complete; no separate independent review requirement.

| Category | Required verification |
|---|---|
| Admission | Current historical and revised WFA qualification, exact candidate/configuration, evidence integrity, operational readiness, single/batch activation, duplicate prevention and independent batch failure handling. |
| Shared account | Concurrent strategies, common capital/margin, first-come first-served ordering, consistent tie ordering, reservations, no double utilization and rejection of unaffordable subsequent orders. |
| Ownership | Same-instrument positions of multiple strategies, independent attributable exits, opposing-entry restriction for netted products, protection quantities and no unintended reversal. |
| Controls and risk | Strategy/account controls, entry suspensions, pending entry cancellation, ongoing protective exits, graceful stopping, square-off confirmation and outstanding exit handling, optional limits and daily/manual resumption rules. |
| Qualification change | Reassessment, affected-only new-entry suspension, preserved position management and explicit resumption after restored eligibility. |
| Execution | Same shared strategy logic under equivalent inputs, completed-candle signals, intrabar protective monitoring, bid/ask and disclosed valid LTP fallback, stop/limit semantics, full-quantity assumption, applicable charges and no stale or retrospective simulated fills. |
| Recovery | Data gaps, reconnect, missing candle reconciliation, persistent positions/orders/protection/account/risk state, server restart, no duplicate execution, no override of manual or other restrictions. |
| Sessions | Multi-day continuous operation, market calendars, warm-up, applicable overnight/intraday treatment, exactly-once daily risk resets and no fictitious closing fills. |
| Financial accuracy | Common-account balance/equity/margin/fees/P&L, strategy attribution without fictitious capital, correct return contribution, deposits/withdrawals excluded from profit and matching Dashboard/Portfolio/report scopes. |
| History | Exact revision continuity, new revision does not silently change active configuration or take over positions, preserved history and non-destructive reset with positions and pending orders resolved. |
| Monitoring and integration | Authoritative states, reasons, freshness, history, navigation, evidence links and relevant diagnostics; no start/stop caused by page opening or logout. |
| Safety and regression | Preserve approved Backtesting/WFA, data and research safeguards; no actual broker order submission. |

Critical acceptance examples: with insufficient common funds, first eligible order is accepted and subsequent unaffordable order rejected; exiting one strategy's same-instrument position leaves the other strategy's quantity intact; account daily loss restriction blocks new entries across all strategies; lost WFA eligibility restricts affected strategy only; a stop-loss can execute on eligible incoming observations between primary candle closures; interruption/restart preserves positions and avoids invented/duplicate fills; new revision leaves active configuration unchanged; virtual deposit does not create trading profit. These are required validation scenarios, not executed results.

### Portion 15 — Repository comparison and implementation boundaries

Design-stage source observations at verified baseline `bcec1c5436c19b7675a880b4a9e291a0142f262c`:

| Existing components | Observed foundation and required extension |
|---|---|
| `core/research/qualified_paper_campaign_service.py`, `core/research/models/paper_campaign.py`, `core/research/sqlite_paper_campaign_store.py`, `api/qualified_paper_campaign_application.py` | Existing exact qualified candidate, historical/WFA evidence, current authority, campaign history and runtime preparation foundation. Source inspection identified certified 5m/15m, NSE cash-equity and Angel One boundaries; extend validated support and revised policy, concurrent common-account admission and continuity. |
| `core/paper_trading/paper_trading_engine.py`, `core/paper_trading/paper_trading_service.py`, `core/paper_trading/paper_trading_session.py`, `core/paper_trading/paper_trading_snapshot.py` | Existing Paper Trading engine, service/session and snapshot source availability. Extend common account, concurrent strategy lifecycle, shared funds/risk and persistent financial records; current single-session-oriented interfaces are not evidence of implemented common-account concurrency. |
| `core/runtime/live_paper_runtime.py`, `core/runtime/paper_candle_processor.py`, `core/runtime/live_paper_session.py`, `core/runtime/live_paper_warmup.py` | Existing live runtime, completed-candle decisions, incoming update processing, causal reconciliation and warm-up foundations. Extend concurrent shared-account recovery and eligible execution references; preserve causal safeguards. |
| `api/paper_trading_application.py`, `api/routes/paper_trading_routes.py`, `api/models/paper_trading_models.py`, `frontend/src/pages/PaperTradingPage.tsx`, `frontend/src/api/paperTradingApi.ts`, `frontend/src/types/paperTrading.ts` | Existing API and UI source availability; extend workspace, controls, activation, monitoring and reporting. |
| Existing Paper Trading API, frontend, runtime, execution, portfolio, risk and qualified campaign test suites (including `tests/research/test_m97_qualified_paper_campaign.py` and `tests/runtime/test_live_paper_causal_validity.py`) | Reuse and extend for acceptance requirements under 15.17. Existing tests were located, not executed; no assertion of runtime correctness or current test passage. |

Public conceptual design references discussed include QuantConnect LEAN, NautilusTrader, Interactive Brokers, TradingView, Angel One SmartAPI, Backtrader, AlgoTest and Zerodha. These practices informed the design; shared-account risk, qualification suspension and non-destructive reset are approved Kanasu choices, not claimed universal standards. External claims were not independently reverified during consolidation; no third-party interface replication or new dependency is mandated. No application code, tests, dependencies or stored results have been changed or runtime-tested. Newly approved common-account concurrency, shared capital/risk, revised WFA admission and other extensions remain implementation and verification work. Detailed common portfolio accounting, positions/orders and financial reporting belong to Portions 16–17, while notifications, settings and logout/reopening details belong to Portions 18–20. Preserve all previous approved requirements except explicit supersessions.

### Portion 15 completion status

17 approved decisions: 9 MVP v1 (15.2, 15.6, 15.9–15.11, 15.13–15.15, 15.17), 8 MVP v1 Partial (15.1, 15.3–15.5, 15.7–15.8, 15.12, 15.16). Revised 15.3 is counted once; rejected individual allocation proposal is not an approved decision. Upon verified append-only publication, cumulative design is 15 of 20 portions (75%), 201 approved decisions (32 MVP v1 including the 13.7 scope boundary, 164 MVP v1 Partial, 5 Future). Design approval/publication and implementation/verification are separate. Next portion: Portfolio, Orders and Positions.

# Portion 16 — Portfolio, Orders and Positions

**Scope and objective:** Extend the common portfolio, order, position, risk and financial accounting facilities for the separately maintained financial states of Backtesting, WFA, Paper Trading and future Live Trading. Preserve the common Paper Trading account and concurrent strategy architecture approved in Portion 15. Reuse common calculation, execution and interface components rather than duplicate accounting systems. All MVP trading is simulated. Examples discussed during design are illustrative, not mandatory limits, prices, charges or tariff schedules.

**Approved clarification:** Revised 16.1 replaces the initially proposed Paper-Trading-only Portfolio workspace with common portfolio management and context-specific views across environments. This does not combine financial states, create shared-capital historical backtests, alter the independent WFA window methodology or authorize actual trading. Preserve previously approved requirements except explicit supersessions, including Portion 15's single shared Paper Trading account and Portion 13's removal of a separate Forward Testing environment.

## 16.1 — Common Portfolio Management Across All Trading Environments (Revised and Approved)

**Scope: MVP v1 Partial.**

**MVP v1:** Reuse one common portfolio management engine and applicable portfolio interfaces across Backtesting, WFA and Paper Trading, maintaining independent financial states, balances, positions, orders, risk and trading history for each applicable activity. Historical Backtesting portfolios are independent per simulation; WFA maintains separate portfolios for individual IS and OOS evaluations, with stitched OOS equity an analytical result rather than a continuously funded account. Paper Trading maintains one continuous common virtual account and portfolio shared by its running strategies, not individual strategy capital accounts. Historical states remain inspectable and read-only after completion; current prices do not alter historical valuations. Provide an environment selector and contextual access from individual Backtesting and WFA results and Paper Trading activities.

Reuse Overview (account financial position), Positions (intraday and carry-forward), Holdings (applicable delivery securities), Orders (order lifecycle), Funds & Margin (funds, capital, margin and capital movements) and Risk (applicable limits and restrictions) views. Apply only information and controls appropriate to the selected environment. Paper Trading remains the operational strategy monitoring workspace; Portfolio provides financial position and exposure monitoring. Both retrieve the same authoritative financial records and reuse common components. Detailed performance and trade history use Portion 17 facilities. Preserve approved Dashboard integration, valuation scope and freshness, simulated labeling and independent refresh. Opening the interface does not start or stop trading.

**Future:** Actual Live Trading portfolios with actual brokerage account authority, advanced portfolio analytics, benchmark comparison, sector allocation analysis, multiple simultaneously active accounts and shared-capital multi-strategy historical Backtesting. Reuse applicable common components in future Live Trading without combining actual and simulated funds.

## 16.2 — Portfolio Financial Accounting

**Scope: MVP v1 Partial.**

**MVP v1:** Maintain consistent authoritative definitions and calculations across applicable environments and related Dashboard, Portfolio and reporting views: initial capital (opening funding); net contributed capital (initial capital plus deposits less withdrawals); cash balance (recorded account cash); available funds (funds eligible for new trades); withdrawable funds (funds eligible for withdrawal); reserved funds (pending-order commitments); used margin (position commitments); position value (applicable securities valuation); exposure (applicable market exposure); realized P&L (recognized closed trades and applicable settlements); unrealized P&L (open-position P&L); net P&L (combined realized and unrealized P&L after incurred charges); portfolio equity (net account financial value). Distinguish account equity from available buying power, cash and withdrawable amounts. Preserve independent historical accounting and continuous shared Paper Trading accounting.

Apply instrument-specific rules already approved in 10.5 and 11.8: delivery equity requires full purchase value and applicable costs; intraday equity uses applicable margin, exposure and P&L; futures use applicable contract margin, distinct notional and mark-to-market settlement; long options use premium and current valuation; short options use premium received, margin and liabilities. Funds availability follows applicable settlement and margin rules. Reconcile portfolio equity to net contributed capital plus net P&L, explicitly identifying and reconciling other supported non-trading adjustments. No double counting of settlements, reservations, realized/unrealized amounts or charges. Margin reservations are not expenses; futures notional is not invested cash. Do not clamp negative equity to zero or fabricate valuations. Apply appropriate financial precision, currency, tick-size and settlement rounding. Extend existing portfolio manager, position book and P&L facilities rather than create another accounting engine.

**Future:** Advanced collateral management, cross-position portfolio margin benefits and sophisticated financing models. Applicable verified margin and settlement data remain implementation prerequisites.

## 16.3 — Portfolio Valuation and Mark-to-Market

**Scope: MVP v1 Partial.**

**MVP v1:** Value open positions using the latest eligible historical observation at the simulation time in Backtesting, the corresponding eligible observation within each WFA window, and latest valid market price in Paper Trading. Prefer eligible current last traded price (LTP) as the standard Paper Trading valuation reference for supported instruments during market hours; use official closing or applicable settlement price after market closure when available. Valuation prices are distinct from execution prices; preserve approved bid/ask preference and disclosed valid LTP fallback for simulated execution. Apply contract-specific settlement valuation for expired derivatives, not an invented ordinary execution.

During interruption retain the last verified valuation with timestamp and stale status; where unavailable display unavailable. Identify incomplete/stale overall valuation when constituent positions cannot be reliably valued. Resume updates on valid observations. Stale valuations must not authorize new trades or falsely establish risk compliance. Display daily and cumulative P&L, accounting for applicable prior closing/baseline values, current-day trades, settlement and incurred charges. Historical values remain original and chronological; no use of future observations. Preserve valuation references, freshness and scope across interfaces.

**Future:** Advanced theoretical derivative pricing and sophisticated independent valuation models; actual brokerage valuation for future Live Trading. Official closing and settlement coverage must be verified during implementation.

## 16.4 — Positions and Holdings Management

**Scope: MVP v1 Partial.**

**MVP v1:** Classify intraday equity, current-day delivery equity (with delivery status), and intraday/carry-forward derivatives in Positions; show carried-forward delivery equity in Holdings, distinguishing unsettled from settled holdings. Both views use the same underlying financial records without double counting. Provide instrument-wise and strategy-wise grouping, maintaining strategy ownership and consolidated quantities. Show instrument/exchange, product, strategy/revision, long/short direction, quantity, average entry price, current market price, entry date/time, applicable current value or exposure, margin, daily/cumulative P&L, stop-loss, target, trailing protection, derivative expiry and settlement status as applicable. Open position details with related orders, fills and originating strategy.

For compatible same-instrument positions, consolidated average entry price is quantity-weighted; retain attributable strategy entry prices and quantities when another strategy exits. Reconcile consolidated position and strategy records without duplicated financial exposure; preserve approved netted-product opposing-entry restrictions under 15.5. Historical views are read-only; filtering, grouping and detail inspection are available. Square-off controls apply to the active Paper Trading account only, subject to 15.6 and 16.6. Extend the existing symbol-based position book for independent strategy ownership within the common account.

**Future:** Advanced position conversion, pledging and sophisticated holdings management.

## 16.5 — Order Book and Order Lifecycle

**Scope: MVP v1 Partial.**

**MVP v1:** Maintain distinct environment-specific order records using common order lifecycle functionality. Trace creation, validation, acceptance/pending status, applicable stop trigger-pending/triggered state, confirmed execution, rejection, cancellation and expiry. Triggering/submission is not execution. Preserve rejected, cancelled and expired records with understandable reasons. Display order identity, originating strategy/revision/activity, instrument/exchange/product, direction, order type, requested/filled/remaining quantity, requested/trigger/limit/executed prices, relevant creation/trigger/execution/cancellation timestamps, applicable reservations/margin/charges, execution evidence and fill model, material status changes, linked positions/protective orders/fills/trades and failure reasons. Preserve unique identities, ownership and approved execution and chronology safeguards.

Distinguish an order, an individual fill/execution and a completed trade; do not count entry and exit orders as two completed round-trip trades. Preserve partial-fill accounting capability and applicable confirmed quantities without artificial volume-based partial fills. Filter by environment, strategy, revision, instrument, date, type, side and status. Historical records remain read-only; Paper Trading controls follow 16.6 and 15.6. Link relevant records and preserve complete order history.

**Future:** Advanced exchange order types, exchange queue modelling and actual broker order reconciliation.

## 16.6 — Manual Intervention in Automated Trading

**Scope: MVP v1 Partial.**

**MVP v1:** Through the common execution engine, allow user cancellation of pending entry orders, manual full or partial position exits, square-off of selected/all positions and previously approved individual/account-wide pause and stop controls in the active Paper Trading account. Do not bypass strategy ownership, actual remaining quantity, applicable lot/price/validity, risk and financial safeguards. Use valid simulated execution feedback, not assumed fills; preserve outstanding exit instructions when execution is unavailable. Retain previously approved confirmation for Square Off & Stop Strategy and Square Off & Stop All. Historical records remain read-only.

After a confirmed manual reduction, recognize applicable realized P&L for executed quantity, retain ownership, reconcile remaining position quantity and linked protective orders to the actual remaining exposure, and record the manual exit reason. A manual exit does not automatically restore the removed quantity from the original entry signal; subsequent entries require fresh valid strategy conditions and all applicable qualification/risk checks. A manual position reduction does not itself stop a strategy. Clearly identify manual interventions in trading history and performance reports; include their financial outcomes in actual simulated account performance while distinguishing manually influenced from fully automated outcomes. Preserve 15.6 controls and linked protective order safeguards.

**Future:** Independent discretionary manual buy/sell trading and manual alteration of strategy-defined stop-loss or target rules.

## 16.7 — Funds, Margin and Buying Power Management

**Scope: MVP v1 Partial.**

**MVP v1:** Provide common Funds & Margin views and authoritative available funds, cash, used capital/margin, reservations, settlement-aware eligibility and applicable withdrawable funds. Apply previously approved instrument-specific funding rules: full value and costs for equity delivery, applicable margin and costs for intraday equity/futures, premium and costs plus applicable obligations for long options, and risk-based margin and costs for short options. Use verified applicable margin requirements and preserve approved historical exploratory estimation modes and their qualification restrictions. No arbitrary leverage multiplier or strategy-wise mandatory capital allocation.

Reserve applicable funds/margin when accepting an entry; on confirmed fill reconcile reservation to purchase debit or position margin, release unused reservations on cancellation/rejection, release position commitments on closure according to applicable margin/settlement rules, and recalculate requirements on relevant market changes. Revalidate funds before execution as applicable; prevent concurrent double utilization and unnecessary double reservation for linked protective orders. Margin commitments are distinct from expenses and equity. Apply the previously approved account-level risk and margin shortfall rules: restrict applicable new entries, identify shortfall and affected exposure, notify user, preserve necessary exits and apply mandatory liquidation where required. No automatic virtual capital injection; preserve unresolved exposure if eligible execution unavailable.

**Future:** Advanced collateral pledging, cross-position margin benefits and sophisticated financing facilities. Margin and settlement data coverage remains an implementation prerequisite.

## 16.8 — Portfolio Transaction Ledger

**Scope: MVP v1 Partial.**

**MVP v1:** Maintain a traceable financial ledger for each independent Backtest, each applicable IS/OOS evaluation, and the continuous common Paper Trading account (including separate archived account periods). Record initial funding, deposits/withdrawals, applicable purchase debits and sale credits, brokerage and statutory charges, futures mark-to-market settlements, options premiums, margin reservations/releases, supported corporate-action adjustments and derivative expiry settlements. Distinguish cash transactions, commitments and valuation changes; no double accounting of margin or trading P&L. Each applicable financial entry includes unique identity, timestamp, transaction type, amount, account/simulation, related order/trade, strategy identity where applicable and resulting balance. Explain changes from opening to closing balance. Preserve records and traceable adjustments/reversals rather than silently overwriting financial history; completed historical ledgers remain read-only. Use authoritative records for balance reconciliation after interruption/restart. Provide date-range, transaction-type and strategy filtering and export via common reporting facilities.

**Future:** Advanced multi-currency accounting, financing arrangements and actual brokerage statement reconciliation.

## 16.9 — Brokerage, Taxes and Transaction Charges

**Scope: MVP v1 Partial.**

**MVP v1:** Extend the common cost calculation facility in 10.6 for Backtesting, WFA and Paper Trading. Include applicable brokerage, STT, CTT where applicable, exchange transaction charges, SEBI turnover charges, GST, stamp duty, DP charges, clearing/settlement charges and other applicable transaction levies. Personal income and capital gains taxes are outside this model. Use centrally managed reusable brokerage profiles and effective-date-based schedules: applicable historical charges for Backtesting/WFA, currently applicable selected brokerage profile for Paper Trading. Preserve historically verified, specified/estimated and explicit zero-cost research modes and their qualification restrictions; do not silently assume missing costs are zero. Record effective charge assumptions with the activity/transaction; later profile changes shall not alter completed records.

Apply applicable charging bases, transaction sides, instrument/product rules, caps, rounding and per-order/turnover/premium/settlement semantics. Avoid duplicate per-order charges on partial fills. Record incurred charges in the common ledger, attribute to originating strategy where applicable, and distinguish gross P&L, brokerage, statutory charges, total charges and net P&L. Slippage already included in fill price is not a second expense. Extend existing brokerage and economic policy facilities; no new numerical tariffs approved. Verify coverage and accuracy at implementation.

**Future:** Actual broker-reported charges, automatic tariff synchronization, advanced financing charges and comprehensive international fee models.

## 16.10 — Portfolio Risk and Exposure Monitoring

**Scope: MVP v1 Partial.**

**MVP v1:** Reuse approved strategy/account risk controls rather than create a second system or additional mandatory restrictions. Display basic long, short, gross and net exposure, instrument-wise and strategy-wise exposure, margin utilization, pending entry commitments, available funds and margin shortfalls. Distinguish exposure, invested cash, margin and equity; identify applicable derivative contract notional separately. Apply appropriate instrument-specific exposure calculations and disclose limitations. Show configured risk limits and actual utilization/restrictions: within limit, approaching limit (informational warning only), limit reached, disabled optional limit, unknown where insufficient reliable data. Warnings do not impose extra trading restrictions. Preserve authoritative restriction reasons and history. Backtesting and individual WFA windows show historical risk information read-only; Paper Trading shows current common account and strategy status. Integrate previously approved risk checks, valuation freshness and recovery safeguards.

**Future:** Advanced correlation/exposure analytics, sector concentration limits, VaR, options Greeks, portfolio stress testing and actual Live Trading account monitoring.

## 16.11 — Settlement and Corporate Actions

**Scope: MVP v1 Partial.**

**MVP v1:** Record applicable delivery securities awaiting settlement, sale proceeds and settlement status, release funds according to applicable rules, recognize futures daily mark-to-market credits/debits and apply previously approved contract-specific derivative expiry settlement. Use effective-dated exchange rules and calendars, including settlement holidays; no permanently hardcoded T+1 assumption. Preserve 11.10 settlement safeguards, including required pre-expiry exit and unresolved obligation reporting for physically settled derivatives; do not manufacture cash settlement or ordinary closure. Full physical delivery accounting for derivatives remains deferred.

Extend 6.8's essential verified corporate action information into basic portfolio accounting for supported stock splits, bonus shares, cash dividends, symbol changes and applicable derivative contract adjustments. Reconcile quantities, cost basis, instrument identity and applicable protective orders using verified event data. A split alone must not generate fictitious gain or loss; track dividend entitlement, payment and settlement according to verified records, separately identifiable from ordinary trading profit. Avoid double counting adjusted historical prices and corporate-action benefits. Preserve raw executable prices and approved data integrity rules. If reliable action/settlement data or supported semantics are unavailable, disclose affected positions, financial uncertainty and applicable execution/qualification restrictions; do not invent dividends, adjustments or settlement. Reliable data coverage is an implementation prerequisite.

**Future:** Rights issues, mergers/demergers, complex restructuring, comprehensive automated corporate action processing and complete physical derivative delivery accounting.

## 16.12 — Portfolio Selection and Historical Inspection

**Scope: MVP v1.**

Provide environment and portfolio selection: individual Backtest result; WFA result, window and IS/OOS evaluation; current common Paper Trading account or archived account period. Future actual Live Trading account selection remains deferred. Open current Paper Trading portfolio by default from main Portfolio navigation or Dashboard; contextual navigation from research results opens the corresponding historical portfolio. Clearly identify selected environment, strategy/revision/activity, instrument and relevant period where applicable, with historical read-only status. Preserve independent simulation balances, original charges, valuation and accounting records. Current prices must not change historical results. Stitched WFA results are analytical performance, not a continuously funded portfolio; do not combine independent evaluations, unrelated archived periods or actual/simulated funds into a common account. Use common reusable interfaces and applicable controls only.

## 16.13 — Portfolio Workspace Integration and Navigation

**Scope: MVP v1.**

Reuse common Portfolio Overview, Positions, Holdings, Order Book, Funds Statement, Risk and transaction detail components across applicable environments and Paper Trading views. Operational controls are available only for the applicable active Paper Trading account. Provide direct contextual navigation: Dashboard to current Paper Trading portfolio; Backtesting result to selected portfolio; WFA window to selected IS/OOS portfolio; Paper Trading to positions; Strategies Paper Trading P&L to detailed strategy performance; position to associated orders; order to related executions/trades; trade to instrument chart with entry/exit markers; funds to ledger entry; risk warning to relevant restriction. Preserve selected environment, revision, activity, instrument and reporting period where applicable and restore relevant selections/filters on return navigation. Historical records remain read-only. Use authoritative common financial records and calculation components, not duplicate financial databases or accounting systems merely for different views. Future Live Trading reuses applicable views without mixing financial authority.

## 16.14 — Portfolio Functional Validation

**Scope: MVP v1.**

Reuse and extend existing portfolio, execution, brokerage, risk, Backtesting, WFA and Paper Trading automated tests and applicable integration/end-to-end validation. Verify common behaviour under equivalent inputs and the required independent financial states before declaring approved MVP functionality complete. No separate independent review requirement.

| Category | Required verification |
|---|---|
| Environment separation | Independent Backtest simulations and IS/OOS evaluations, correct historical selection, common Paper Trading account, archived periods, no actual/simulated mixing. |
| Accounting | Reconcile cash, net contributed capital, equity, realized/unrealized/net P&L, costs and financial adjustments; instrument-specific accounting and no double counting. |
| Valuation | Chronological eligible historical/live/closing/settlement marks, daily/cumulative P&L, stale/unavailable/incomplete valuation and no unsupported trading authorization. |
| Positions and holdings | Correct classification, settlement, ownership, consolidated quantities and cost basis, same-symbol attribution and no duplicate exposure. |
| Orders and manual intervention | Complete lifecycle, distinct orders/fills/completed trades, rejection reasons, pending-entry cancellation, confirmed partial/full manual exits, protection reconciliation and fresh-entry requirement. |
| Funds and margin | Shared funds without double utilization, correct reservations/releases, instrument-specific margin, settlement-aware availability and shortfall restrictions/liquidation. |
| Ledger and costs | Traceable credits/debits, adjustments, running balances, recovery reconciliation, effective-date charge calculations, no double charges, correct strategy attribution and no artificial profit from capital movements. |
| Risk | Accurate exposure, optional limit status, warnings distinct from restrictions, preservation of existing strategy/account risk safeguards. |
| Settlement and corporate actions | Applicable effective-date schedules, supported quantities/cost basis/entitlement adjustments, no invented profit or settlement and appropriate handling of unsupported/missing records. |
| Integration | Matching financial figures across views for identical scope/timestamp, contextual navigation and filters, read-only historical records, applicable active-account controls only. |

Critical acceptance examples: two separate ₹1 lakh backtests do not affect each other's portfolio; concurrent Paper Trading orders cannot double-use funds; cancelling a pending order releases its reservation without profit; confirmed manual partial exit reduces remaining protection correctly; virtual deposit increases equity without trading profit; a split of one share into two doubles quantity and halves unit cost basis without artificial profit; stale market data produces a freshness warning; reopening historical portfolio preserves original financial state; margin shortfall enforces applicable restrictions and liquidation rules; views reconcile at matching scope and timestamp. These are validation requirements, not executed test results. Preserve earlier admission, execution, data integrity and recovery safeguards; no actual market orders in MVP v1.

### Portion 16 — Repository comparison and implementation boundaries

Design-stage source observations at verified baseline `74ff7d9cf4000dedaf6cfecf01d9babac9c276c0`:

| Existing components | Observed foundation and required extension |
|---|---|
| `core/portfolio/portfolio_manager.py`, `core/portfolio/position_book.py`, `core/portfolio/pnl_snapshot.py` | Inspected existing cash, position value, equity, realized/unrealized P&L and drawdown foundations. Inspected open/close accounting methods support long positions and disallow another open position for the same symbol; position book is symbol-keyed. Extend to appropriate instrument/product accounting, separate environment states, common Paper Trading funds, multiple strategy owners, margin/settlement, valuation freshness and cash-flow-aware accounting. Existing code does not establish these new capabilities. |
| `core/entities/position.py`, `core/entities/broker_position.py`, `core/execution/order.py`, `core/execution/order_response.py` | Existing position and order-related source availability; extend lifecycle, ownership, linked records and manual exit handling as applicable; inspect full interfaces during implementation. |
| `core/execution/brokerage_model.py` | Inspected simplified capped brokerage and combined tax calculation. Reuse and extend with separately applicable effective-dated charges, profiles, financial precision and attribution under 10.6 and 16.9. Other existing economic policy facilities remain applicable. |
| `core/risk/portfolio_risk_manager.py`, `frontend/src/pages/PortfolioPage.tsx` | Existing source availability. Reuse applicable risk controls and portfolio frontend, extending shared account risk/exposure and common context-specific views. |
| Existing tests including `tests/portfolio/test_portpolio_manager.py`, `tests/execution/test_brokerage_model.py`, `tests/execution/test_trade_execution_engine.py`, `tests/risk/test_risk_manager.py`, and existing Backtesting, WFA and Paper Trading tests | Relevant test suites located, not executed; extend for 16.14. No assertion of current runtime correctness. |

Public conceptual design references discussed include QuantConnect LEAN, NautilusTrader, AmiBroker, Zerodha Kite/Console, Interactive Brokers, Angel One and NSE Clearing. External claims were not independently reverified during consolidation; no new dependency or exact third-party interface replication is mandated. The approved design is not evidence that all supported instruments have verified tariff, margin, settlement or corporate-action coverage. Common-account concurrency, multi-owner position accounting, persistent ledger, manual intervention, settlement/corporate actions and common portfolio views remain implementation and verification work. Detailed cash-flow-adjusted performance and reporting calculations belong to Portion 17, notifications to Portion 18, settings to Portion 19 and saving/logout/reopening to Portion 20. No application code, tests, dependencies or stored results were modified or runtime-tested during consolidation.

### Portion 16 completion status

14 approved decisions: 3 MVP v1 (16.12–16.14), 11 MVP v1 Partial (16.1–16.11). Revised 16.1 is counted once. Upon verified append-only publication, cumulative functional design is 16 of 20 portions (80%), 215 approved decisions (35 MVP v1 including the 13.7 scope boundary, 175 MVP v1 Partial, 5 Future). Design approval/publication and implementation/verification are separate. Next portion: Performance Reports and Trade History.

---

# Portion 17 — Performance Reports and Trade History

**Approved streamlined approach:** Consolidate and reuse reporting functionality already approved in Portions 12–16, rather than introduce redundant reports, pages, calculation engines or data stores. Decisions 17.1 and 17.2 are common integration requirements, not additional standalone reporting systems. Preserve all previously approved report metrics, detailed records, navigation, export formats, retention, financial accounting and WFA qualification requirements except the explicit clarifications below. Actual Live Trading remains Future.

## 17.1 — Common Performance Reports and Trade History Workspace

**Scope: MVP v1 Partial.**

**MVP v1:** Provide a common Reports workspace using existing reporting components and authoritative financial records. Select an individual saved Backtest, a WFA result or individual IS/OOS window, or the current/archived common Paper Trading account with applicable strategy, revision or activity scope. Main Reports navigation defaults to the current common Paper Trading account. Contextual links from Strategies, Backtesting, WFA, Portfolio and Dashboard open the corresponding detailed report. Retain existing Backtesting and WFA result pages and reuse the same reporting components rather than duplicate them. Present applicable Overview, Performance Analysis, Equity and Drawdown, Period-wise Performance, Strategy-wise Performance, Trade History and Trading Costs sections. Preserve all previously approved detailed sections and context-sensitive navigation, including order/fill details, charts, configuration, reliability and qualification, where applicable. Historical records are read-only and unaffected by later strategy changes or current prices. Keep independent research portfolios, stitched analytical WFA results, common simulated account and future actual account separate. Do not invent separate strategy capital allocations or account equity curves.

**Future:** Actual Live Trading reports and advanced customizable reporting dashboards.

## 17.2 — Reporting Scope and Date Range Selection

**Scope: MVP v1.**

Reuse common report filters for environment, account/archived account period, all/single/multiple strategies, strategy revision/activity, exchange/market segment, instrument and long/short direction. Provide applicable reporting period presets: Today (current trading day), Yesterday (previous calendar day), This Week, This Month, This Quarter, This Financial Year (April–March), This Calendar Year, Last 7/30/90 Days, All Time and Custom. Preserve all previously approved period-wise analysis intervals including half-yearly analysis under 12.6. Default to the entire selected Backtest/WFA evaluation or since inception of the selected Paper account; future Live account uses its selected account inception. Respect original historical coverage and applicable reporting scope.

Calculate selected-period account performance from appropriate opening and closing valuations, including positions carried into the period; do not reset capital or discard positions when filtering. Completed trade statistics belong to the closing period and charges to the period incurred, consistent with 12.6. Example ignoring charges: buy for ₹1,00,000 on Monday, Thursday closing value ₹1,05,000, Friday sale ₹1,07,000. The completed trade profit is ₹7,000, while Friday's account performance is ₹2,000. Filtering must not modify saved results, original qualification assessments or create independent strategy capital balances.

## 17.3 — Portfolio Returns After Capital Deposits and Withdrawals

**Scope: MVP v1 Partial.**

**MVP v1:** Use Time-Weighted Return (TWR) as the primary common Paper Trading account performance percentage. Separate external capital additions/withdrawals from trading P&L. Determine returns using reliable account valuations immediately before and after each external cash movement and compound the resulting subperiod returns over the selected reporting period. Maintain distinct account equity and cash-flow-adjusted performance curves. External capital movements must not create artificial trading profits, losses or performance drawdowns. Show appropriate unavailable/undefined status where reliable valuations are missing or a percentage calculation is mathematically undefined; do not fabricate percentages. Preserve approved Backtest and WFA return methodologies and qualification criteria.

Example: initial capital ₹1,00,000 increases through trading to ₹1,10,000; deposit ₹1,00,000; subsequent trading increases equity from ₹2,10,000 to ₹2,31,000. Net contributed capital ₹2,00,000; net trading profit ₹31,000; current equity ₹2,31,000; compounded TWR = (1.10 × 1.10 − 1) × 100 = 21%.

**Future:** Money-Weighted Return (XIRR).

## 17.4 — Individual Strategy Contribution to Portfolio Returns

**Scope: MVP v1.**

For the shared Paper Trading account, measure individual strategies' contribution to overall portfolio return, not independent account returns. For a selected period with no external capital movements, divide attributable period net P&L by the common account's opening equity for that period and express the result as a percentage. This clarifies the matching-period denominator in 15.12 (initial capital is the opening base for an inception period). With external movements, compute contribution within corresponding subperiods and link consistently with the approved compounded TWR so that all strategy contributions and separately identified unattributed account adjustments reconcile to overall portfolio return for matching scope and valuation. Include attributable realized and unrealized P&L changes and applicable charges. Preserve all previously approved strategy-level metrics; distinguish unavailable/undefined from zero. Label percentages Contribution to Portfolio Return, not Strategy Return. No separate strategy capital allocation or additional reporting page.

Example with common opening equity ₹5,00,000 and no external cash flows: attributable net P&L of ₹25,000, ₹15,000, −₹10,000 and ₹5,000 for four strategies contributes +5%, +3%, −2% and +1%, respectively; overall net P&L ₹35,000 and portfolio return +7%.

## 17.5 — Completed Trade Counting During Partial Exits

**Scope: MVP v1.**

Use Flat-to-Flat trade counting consistently across Backtesting, WFA, Paper Trading and future Live Trading. Count a completed trade only when the individual strategy's attributable position lifecycle has been fully closed, not when each order is submitted, fill occurs or position is partially reduced. Count independently by attributable strategy position rather than consolidated account position; preserve original ownership, revision and linked executions. Example: buy 100 shares, add 50, exit 75, exit 50, exit remaining 25; completed trade count is zero until final closure, then one. Recognize realized profit/loss and applicable charges immediately after each execution, even before final closure. Include the full completed lifecycle in completed-trade statistics such as win rate, profit factor and expectancy upon closure, without double counting. Preserve detailed order, fill, partial exit, protection and manual/risk exit records under earlier approved requirements. Preserve saved historical results; assess compatibility before reusing qualification evidence calculated under a different trade-counting convention, in accordance with existing qualification policy. No new qualification gates.

## 17.6 — Financial Reconciliation Across All Reports

**Scope: MVP v1.**

Automatically reconcile the Dashboard, Portfolio, Strategies and detailed reports using the same authoritative financial records for identical scope, period and valuation time. Explain equity changes through opening equity, external capital movements, realized P&L, changes in unrealized P&L, applicable charges and other separately identified adjustments, without double counting. Example: opening equity ₹5,00,000 + deposit ₹1,00,000 + gross realized profit ₹30,000 + change in unrealized P&L ₹15,000 − charges ₹2,000 − withdrawal ₹50,000 = closing equity ₹5,93,000 and net trading profit ₹43,000. Applicable reports must reflect consistent financial outcomes. Automatically identify and display discrepancies, preserve underlying records, and mark affected reports unreliable until reconciled. Apply previously approved safety restrictions when discrepancies affect trading or available funds. No separate reconciliation page/database or manual daily reconciliation procedure.

### Portion 17 — Repository comparison and implementation boundaries

Design-stage source observations at baseline `e8bc1ca590eac3de239fdba9fea0280d212970b7`: `core/backtest/backtest_result.py` contains a canonical backtest result and equity derived from bar records; `core/backtest/performance_metrics.py` contains completed-trade and recorded-equity statistics, with starting-equity-based account return. Extend applicable common calculations for the approved cash-flow and attribution methodology and distinguish unavailable results from zero. `core/walk_forward/reporting.py` logs aggregated, stitched and per-window metrics. `frontend/src/PerformancePanel.tsx` contains simplified signal/close-price-based statistics; reporting must instead use authoritative execution and accounting records. `frontend/src/pages/PortfolioPage.tsx` is a placeholder. Existing backtest metrics/result and parity tests were located, not run. The published milestone register lists M9.8 as Being implemented. These observations are not proof of implementation or runtime verification of Portion 17.

Reuse previous functional validation requirements, extending applicable tests to cover selected-period carried positions, cash-flow-neutral TWR and drawdown, linked strategy contributions and reconciliation, flat-to-flat partial exit counting and immediate realized accounting, historical evidence compatibility and discrepancy handling. No new independent test or review procedure is required. Public conceptual references discussed were Zerodha Console, Interactive Brokers PortfolioAnalyst and QuantConnect; their external documentation was not independently reverified during consolidation. No new dependency or exact third-party interface replication is mandated. No application code, tests, dependencies or runtime records were modified or runtime-tested during design consolidation.

### Portion 17 completion status

6 approved decisions: 4 MVP v1 (17.2, 17.4–17.6), 2 MVP v1 Partial (17.1, 17.3). The superseded initial 17.3 proposal is not counted as a separate approval. Upon verified append-only publication, cumulative functional design is 17 of 20 portions (85%), 221 approved decisions (39 MVP v1 including the 13.7 scope boundary, 177 MVP v1 Partial, 5 Future). Design approval/publication and implementation/verification are separate. Next portion: Notifications and Alerts.

---

# Portion 18 — Notifications and Alerts

Preserve previously approved common feedback, confirmations, progress, errors, operational monitoring, recovery and risk requirements (including 2.9, 15.10, 15.16 and 16.7). The explicitly approved MVP v1 scope below supersedes the corresponding Future deferrals in 2.9 and other earlier general navigation/notification descriptions; unrelated Future functionality remains deferred. Reuse existing authoritative operational events and records, without creating duplicate trading or monitoring engines.

## 18.1 — Notification Centre

**Scope: MVP v1 Partial.**

**MVP v1:** Provide a common in-app Notification Centre accessible through a bell icon in the application header, with unread notification count, not a separate primary navigation destination. Classify notifications as Information (e.g. strategy started or backtest completed), Success (e.g. execution or connection restoration), Warning (e.g. insufficient funds or stale market data) or Critical (e.g. execution failure, account integrity failure or risk suspension), according to actual context. Receive material server-side events even when the browser is closed; preserve notifications for inspection after reopening. Mark individual/all notifications as read; navigate directly to relevant strategy, trade, activity or error. Avoid repeated identical notifications for an unresolved condition. Distinguish simulated Paper Trading from future actual Live Trading. Reading a critical notification does not resolve the condition or remove trading restrictions.

**Future:** External channels except Telegram and email expressly approved in 18.3.

## 18.2 — Events Requiring Notifications

**Scope: MVP v1.**

Generate meaningful notifications from actual server events, not inferred UI states:

| Category | Events |
|---|---|
| Market Data | Download completed/failed, data gaps, connection lost/restored |
| Backtesting | Completed, failed, cancelled |
| WFA | Completed, failed, qualification passed/failed |
| Strategy | Started, paused, resumed, stopped, eligibility withdrawn |
| Trading | Entry executed, exit executed, partial exit, order rejected |
| Risk Management | Risk limit reached, trading suspended, margin shortfall |
| Portfolio | Capital added/withdrawn, financial reconciliation failure |
| Broker Connection | Authentication required, connection lost/restored |
| System | Service failure, successful recovery, unsuccessful recovery requiring intervention |

Retain candle updates, indicator calculations, unmet entry conditions and ordinary trailing adjustments in applicable activity records rather than notification flooding. Backtesting and WFA produce activity-level notifications, not a separate notification for every historical trade. Group repeated occurrences of the same unresolved condition; recovery and subsequent recurrence remain separately identifiable.

## 18.3 — Notification Delivery Channels

**Scope: MVP v1 Partial.**

**MVP v1:** In-app Notification Centre, optional Telegram and optional email notifications. Telegram and email independently configurable and enabled only after user configuration. Provide Send Test Notification to verify configuration. Generate/deliver server-side independently of browser availability. Securely store notification credentials, record delivery failures without interrupting trading and explicitly label simulated Paper Trading messages. No mandatory additional paid notification service. Telegram and email are notification-only channels; no remote order placement or strategy controls. This revises earlier email deferral and introduces Telegram into MVP v1.

**Future:** SMS, WhatsApp, browser/mobile push notifications and webhooks.

## 18.4 — Notification Preferences

**Scope: MVP v1 Partial.**

**MVP v1:** Configure external delivery independently per event type and channel; restore defaults and persist preferences across application restarts and logout. Critical in-app notifications and existing safety warnings cannot be disabled. Disabling external notifications does not affect trading, risk controls or authoritative activity records. Delivery occurs only when the corresponding external channel is configured and enabled.

Approved default preferences for the listed events:

| Event | In-app | Telegram | Email |
|---|---|---|---|
| Entry executed | On | On | Off |
| Exit executed | On | On | Off |
| Order rejected | On | On | Off |
| Backtest completed | On | Off | Off |
| WFA completed | On | Off | Off |
| Strategy qualification result | On | Off | Off |
| Strategy started or stopped | On | On | Off |
| Risk limit reached | On | On | On |
| Margin shortfall | On | On | On |
| Broker authentication required | On | On | On |
| Market data interruption | On | On | Off |
| Critical system failure | On | On | On |
| Recovery completed | On | On | Off |

**Future:** Quiet hours, scheduled summaries and individual strategy-specific notification preferences.

## 18.5 — Notification Delivery Reliability

**Scope: MVP v1.**

Deliver promptly during normal operation; persist pending notifications and retry automatically within reasonable limits for temporary connectivity or external service failures. Show invalid-credential configuration errors requiring attention. Recover pending notifications after server restart; delayed messages identify delay and original event time. Record permanent failures and retain in-app notification. Notification delivery must not delay strategy execution, order processing or risk management. Prioritize critical notifications; prevent unnecessary duplicates and endless retries. Distinguish pending, sent, failed and unknown delivery status accurately; sending does not prove user readership. Notification delivery failure alone must not suspend trading. Complete server unavailability may prevent external notifications; do not guarantee delivery in that condition. Recover recorded pending notifications after service resumes. No mandatory paid monitoring service.

## 18.6 — Notification History and Retention

**Scope: MVP v1 Partial.**

**MVP v1:** Retain event time, severity, source, understandable message, applicable channel delivery status, read/unread status and related activity/trade/error link. Search, filter and export notification history through common facilities. Retain meaningful notification history indefinitely in MVP v1 without duplicating underlying trade or operational records. Marking as read or clearing from recent display does not delete underlying financial, trading or risk records.

**Future:** Automatic notification deletion and configurable retention policies.

## 18.7 — User-Defined Market Alerts

**Scope: Future.**

Prioritize already approved automated trade execution, strategy operational, risk/portfolio and system/connection alerts in MVP v1. Defer independent user-defined price alerts, indicator alerts, watchlist alerts and multiple-condition market alerts. Future functionality shall reuse existing market data, indicator, condition evaluation and notification infrastructure; no separate market alert engine in MVP v1.

### Portion 18 — Repository comparison and implementation boundaries

Design-stage source observations at Portion 17 baseline `77e3ce8221b76e946ea98665c7d358a74413337d`: existing logging infrastructure (`core/logging/logger.py`) and earlier documented page-local status/error feedback provide foundations; a dedicated notification service was not established by source inspection. Extend actual server event sources, common UI feedback, persistent notification history, channel configuration/security and non-blocking delivery with applicable functional and regression tests for browser closure, restart, deduplication, channel failures, critical notifications, preferences and historical-event suppression. No application code, tests, dependencies or runtime records were modified or runtime-tested during design consolidation. Public conceptual references discussed include Zerodha Kite, TradingView, QuantConnect, Interactive Brokers, Telegram Bot API and Amazon SES; external documentation was not independently reverified during consolidation. No exact third-party interface replication or mandatory paid dependency is specified.

### Portion 18 completion status

7 approved decisions: 2 MVP v1 (18.2, 18.5), 4 MVP v1 Partial (18.1, 18.3, 18.4, 18.6), 1 Future (18.7). Upon verified append-only publication, cumulative functional design is 18 of 20 portions (90%), 228 approved decisions (41 MVP v1 including the 13.7 scope boundary, 181 MVP v1 Partial, 6 Future). Design approval/publication and implementation/verification are separate. Next portion: Application Settings and Service Management.

---

# Portion 19 — Application Settings and Service Management

Consolidate and reuse settings already approved in earlier portions. Preserve existing requirements and Future boundaries except for the explicit scope extensions below. No duplicate settings systems or independent service administration infrastructure.

## 19.1 — Centralized Application Settings

**Scope: MVP v1.**

Provide one centralized Settings workspace accessible through the common application header, with the following organization:

| Section | Settings and controls |
|---|---|
| General | Application preferences and default behaviour |
| Appearance | Light/Dark/System theme and display preferences |
| Account & Security | Previously approved account and security controls |
| Broker & API Connections | Angel One credentials, authentication and connection status |
| Market Data | Data sources, download schedules and storage preferences |
| Brokerage & Charges | Reusable transaction-cost profiles |
| Qualification Policy | Backtesting and WFA qualification criteria |
| Risk Management | Common Paper Trading account risk limits |
| Notifications | Telegram, email and event preferences |
| Data Management | Storage, backup and restoration |
| System & Services | Service status, diagnostics and applicable recovery controls |

Reuse settings controls in their respective workspaces; changes from either location update the same authoritative settings. Strategy-specific configuration remains within Strategies; individual Backtesting and WFA configurations remain within their own workspaces. The section list does not automatically promote previously deferred functionality into MVP v1. Preserve approved authentication, secret handling, deployment security and prohibition of actual market orders.

Settings may link to the Instrument Master controls in Control Panel. Read and apply the schedule and state through their existing authoritative settings. A link from Settings does not introduce a second schedule or a second place to store a setting.

## 19.2 — Applying Settings Changes

**Scope: MVP v1.**

Apply settings according to functional impact:

| Setting | Effective point |
|---|---|
| Application theme and display preferences | Immediately |
| Notification preferences | Future notification events |
| Market data download schedule | Subsequent scheduled downloads |
| Account-level risk limits | Immediately after successful save and validation |
| Qualification policy | Upon saving, followed by approved eligibility reassessment |
| Brokerage and charges | Applicable effective dates and saved execution configuration |
| Strategy parameters | New qualified activation; existing activities retain original configuration |
| Backtesting configuration | Subsequent backtest executions |
| WFA configuration | Subsequent WFA executions |
| Broker connection settings | After successful connection validation and safe reconciliation |

Validate before saving; indicate when changes become effective. Preserve previous valid settings if saving fails. Do not unintentionally restart activities, reset capital or alter historical results. Require confirmation only for consequential changes in accordance with previously approved safeguards. Restore defaults by category without deleting strategies, credentials, historical results or trading records. Preserve mandatory financial, security and risk controls. Example: reduction of maximum daily loss from ₹10,000 to ₹5,000 when current daily loss is ₹6,000 triggers applicable approved entry restrictions immediately after successful saving; protective exits continue. Preserve approved risk resumption rules, qualification history and existing activity configuration.

## 19.3 — Application and Service Status Management

**Scope: MVP v1 Partial.**

**MVP v1:** Extend basic connectivity/status facilities under 1.9 and 1.18 with a common service status page accessible through Settings → System & Services and the existing service status indicator. Provide actual available information and applicable safe retry/reconnect controls:

| Service | Information and applicable controls |
|---|---|
| Kanasu Server | Availability and last successful communication |
| Database & Storage | Availability and storage capacity |
| Angel One API | Authentication, connectivity and reconnect |
| Historical Data | Download status, last successful update and retry |
| Live Market Data | Connection, data freshness and reconnect |
| Backtesting | Running activities and execution availability |
| WFA | Running activities and execution availability |
| Paper Trading | Operational and recovery status |
| Telegram | Configuration and test notification |
| Email | Configuration and test notification |
| Backup | Last successful backup and failure status |

Use labelled status indicators: Operational (green), Degraded (yellow), Unavailable (red), Recovering (blue), Inactive (neutral/white; intentionally disabled or unconfigured), and Unknown (cannot verify actual current status). Maintain accessible labels independent of colour. Reuse approved recovery mechanisms; reconnecting does not reset capital, duplicate orders, bypass risk restrictions or activate stopped strategies. Preserve applicable freshness, authentication and reconciliation safeguards. This partially supersedes the earlier deferral of individual service monitoring in 1.18.

**Future:** Advanced infrastructure monitoring, resource utilization charts and comprehensive service administration. Arbitrary server restart, shutdown, deployment management and advanced infrastructure diagnostics remain outside the MVP application interface.

## 19.4 — Settings History and Change Tracking

**Scope: MVP v1.**

Maintain consequential change history for account-level risk limits, Backtesting and WFA qualification policies, brokerage and transaction charges, market data source configuration and broker connection configuration (excluding secrets). Retain previous/new values, change timestamp and effective timestamp where applicable. Do not record routine theme, ordinary display preference or notification preference changes in this settings history. Never include passwords, API keys, tokens or other confidential credentials. Reuse existing approved qualification-policy versioning, security audit records and execution configuration preservation; no separate audit system. Preserve the original effective settings of historical results. Existing mandatory security and operational records remain unaffected.

## 19.5 — Backup Destination and Retention Settings

**Scope: MVP v1.**

Complete the previously undecided backup destination and retention defaults under 6.11. Maintain one primary historical archive and one independent, incrementally updated complete logical backup archive; no daily duplicate copy of the entire archive. Provide user-configured independent storage destination. Retain approved daily backup frequency, incremental method and long-term historical market data retention subject to licensing and approved safeguards. Default older corrected data version retention to 90 days, configurable; preserve research-referenced versions for as long as required by saved research. Retain daily operational database snapshots for 30 days. Preserve monthly restoration verification (configurable under 6.11). Enable backup encryption for sensitive data. Consistent operational backups also cover strategies, saved configurations, research results, trading records, portfolio records and essential application settings. No particular cloud provider, paid subscription or additional backup software is mandated. Clearly identify lack of independent protection when independent storage is unconfigured. Preserve all 6.11 backup consistency, integrity, protected dependencies, restoration authorization, verification, licensing and recovery safeguards; retention defaults do not authorize deleting primary records or required historical inputs.

### Portion 19 — Repository comparison and implementation boundaries

Design-stage source observations at baseline `f7f2e1b25b23171cf8edabe1943369cebb53a558`: repository configuration foundations include `core/config/`, `core/broker/angelone_config.py`, backtest economic policy, and research qualification services. Reuse these and existing security, risk, data, backup and notification foundations as applicable. A complete centralized Settings workspace has not been established by source inspection. Extend normal functional and regression tests for settings validation and failed saves, effective timing, historical immutability, risk and qualification changes, safe service recovery, secret exclusion from change records, and incremental backup/retention/restoration safeguards. No application code, tests, dependencies or runtime records were modified or runtime-tested during design consolidation. Public conceptual references discussed include Zerodha Kite/Console, Interactive Brokers, QuantConnect, AmiBroker and Restic; external documentation was not independently reverified during consolidation. No exact third-party interface replication or new mandatory dependency is specified.

### Portion 19 completion status

5 approved decisions: 4 MVP v1 (19.1, 19.2, 19.4, 19.5), 1 MVP v1 Partial (19.3). Upon verified append-only publication, cumulative functional design is 19 of 20 portions (95%), 233 approved decisions (45 MVP v1 including the 13.7 scope boundary, 182 MVP v1 Partial, 6 Future). Design approval/publication and implementation/verification are separate. Next portion: Saving Progress, Logout and Reopening.

---

# Portion 20 — Saving Progress, Logout and Reopening

Consolidate and reuse previously approved persistent sessions, multiple tabs, background execution, recovery, unsaved changes handling, logout, authentication expiry, saved configurations/results, chart preferences and continuous Paper Trading records (including 1.13, 1.15–1.17, 2.8, 3.5, 3.7, 3.10, 7.9, 10.11, 12.15, 13.10, 15.10 and 15.13). Preserve these requirements except for the explicitly approved MVP v1 scope extensions below. Saving, restoring, reopening or authenticating never automatically executes a test, activates a strategy, submits an order or resets capital.

## 20.1 — Automatic Saving of Unfinished Work

**Scope: MVP v1 Partial.**

**MVP v1:** Distinguish automatically preserved unfinished drafts from explicitly finalized saved configurations. Automatically save drafts for unfinished strategy creation, unfinished strategy modifications, unfinished Backtesting configuration and unfinished WFA configuration. Automatically save applicable chart and display preferences. Finalized strategy changes require explicit Save; financial and risk settings require explicit Save and validation. Continue automatic preservation of trading records and research results under earlier approved requirements. Passwords, API credentials and other sensitive authentication inputs must never be retained as unfinished drafts.

Provide clear draft-saving feedback (e.g. Saving draft, Draft saved, Draft not saved). After unexpected browser closure, make the last successfully saved draft available for continuation following authenticated reopening. Do not claim that unsaved inputs are recovered when they were not successfully persisted. Automatic draft saving must not modify a finalized strategy revision, change a running strategy, start Backtesting/WFA/Paper Trading, or overwrite conflicting saved changes from another device. Retain previously approved Save/Discard/Stay safeguards and explicit finalization requirements. This advances basic automatic draft saving and recovery from Future under 2.8 into MVP v1.

**Future:** Advanced draft version history, conflict merging and configurable autosave intervals.

## 20.2 — Reopening Kanasu and Restoring the Workspace

**Scope: MVP v1 Partial.**

**MVP v1:** Under Settings → General → Startup Page, provide System Default (Unified Dashboard), Restore Last Workspace (last-used workspace) and Custom Startup Page (user-selected supported workspace). Unified Dashboard remains the default until the user changes the preference. Restore applicable last-used page and selected strategy, saved chart preferences/instrument/timeframe, last selected Backtest/WFA result or report, available unfinished drafts, filters and display preferences. Restore only information and workspaces permitted by current authentication and authorization. Retrieve actual current server activity status rather than presenting outdated trading information as current. If the preferred workspace is unavailable, open Unified Dashboard and explain the reason without changing the saved preference.

Reopening shall not start a backtest, activate a strategy, submit an order or reset portfolio capital. Preserve approved security, session expiry, logout, historical result integrity and background activity continuity. This advances basic configurable startup pages and workspace restoration from Future under 1.4–1.7 into MVP v1; it does not advance comprehensive cross-device workspace synchronization.

**Future:** Advanced multi-window restoration, exact chart viewport restoration and comprehensive cross-device workspace synchronization.

## 20.3 — Recovery of Unfinished Work Across Devices

**Scope: MVP v1 Partial.**

**MVP v1:** Store eligible unfinished drafts securely on the Kanasu server rather than exclusively within a browser. After authentication, enable continuation from another device using the last successfully saved draft. Provide cross-device availability of unfinished strategy drafts, saved strategies, unfinished Backtesting/WFA configurations, research results, portfolio and trading records, and application settings except device-specific preferences. Theme and screen layout remain device-specific; authentication sessions remain device-specific under existing security requirements.

Prevent simultaneous edits from silently overwriting another device's changes; display last successful draft save time and preserve unsaved modifications on conflicts. Require authentication for private drafts and never persist sensitive credentials as recoverable drafts. Never execute a strategy or test automatically when restoring unfinished work. Reuse the existing Kanasu server and common persistence mechanisms; no separate synchronization service or additional cloud subscription is required. This advances basic server-side draft storage and cross-device retrieval with basic conflict protection from the earlier Future scope; preserve prior safeguards for finalized saved records, concurrent modifications and running activities.

**Future:** Real-time collaborative editing, advanced conflict merging and comprehensive workspace synchronization.

### Portion 20 — Repository comparison and implementation boundaries

Design-stage source observations at baseline `7ed0bfe6510af284fdf9238dbf86ac011ba75f8f`: the repository tree contains existing session and research persistence foundations including `core/app/session_manager.py`, `core/paper_trading/paper_trading_session.py`, `core/research/research_session.py`, `core/runtime/live_paper_session.py` and associated persistence/runtime tests. Reuse applicable existing facilities; file presence alone does not establish secure persistent draft saving, cross-device restoration or the complete approved browser/session behaviour. Extend applicable functional and regression testing for successful and failed draft saves, unexpected closure and recovery, conflicts, authenticated cross-device retrieval, preferred-page fallback, fresh server status, separation of drafts from finalized revisions, protection of secrets and absence of unintended execution. Public conceptual references discussed include Zerodha Kite, TradingView and QuantConnect; external documentation was not independently reverified during consolidation. No exact third-party interface replication or additional mandatory service is specified. No application code, tests, dependencies or runtime records were modified or runtime-tested during design consolidation.

### Portion 20 completion status

3 approved decisions, all MVP v1 Partial (20.1–20.3). Upon verified append-only publication, cumulative functional design is 20 of 20 portions (100%), 236 approved decisions (45 MVP v1 including the 13.7 scope boundary, 185 MVP v1 Partial, 6 Future). All functional design portions are approved. Design approval/publication and implementation/verification are separate. Preserve earlier approved requirements subject to explicit later supersessions. The next phase is to compare the complete approved product design against the actual repository and establish a practical implementation sequence, maximizing reuse of existing code and avoiding unnecessary redevelopment, under the active Global SOP. This completion statement does not certify implementation or runtime verification, change milestone implementation status, or authorize protected Git operations for subsequent work.

---

# Portion 21 — Error Handling, Logging and Diagnostics

Owner-approved additional portion following completion of Portion 20. These cross-cutting requirements apply throughout Kanasu and shall be incorporated from the beginning of implementation and testing, not postponed until other functionality is complete. Consolidate and reuse earlier approved safeguards including 1.17–1.18, 2.9, 3.12, 4.12, 11.13, 15.10, 15.16, 17.6, 18.5 and 19.3. Distinguish technical logs for troubleshooting, security and consequential settings audit records, authoritative trading and financial records, and user notifications. Do not duplicate their authoritative records or apply technical log deletion to other record categories. Technical implementation decisions remain the development agent's responsibility under the active Global SOP.

## 21.1 — Common Error Handling Framework

**Scope: MVP v1.**

Use a consistent error handling methodology across frontend and backend. Explain invalid user inputs and allow correction; attempt safe recovery from temporary network failures; request authorized reauthentication for broker authentication failures; prevent invalid research execution when required historical data is missing; restrict the affected strategy or activity when indicator calculation fails; reject unaffordable entries and record the reason; protect existing records and restrict affected operations during database failure; suspend affected new entries when portfolio reconciliation fails until applicable reconciliation succeeds; record and retry notification delivery failures without interrupting trading; preserve valid data, record diagnostics and isolate unexpected application failures wherever safe.

Provide understandable error messages with corrective actions wherever possible. Never silently ignore consequential errors. Distinguish ordinary trading outcomes (including insufficient funds and rejected orders) from software failures. Prevent retries from duplicating trades, orders or research executions. Preserve existing protective exits wherever reliable execution remains possible. Allow unaffected activities to continue only when their safety and integrity can be established; failures affecting shared integrity trigger applicable shared restrictions. Record technical diagnostic details separately from user-facing messages. Preserve all previously approved risk, recovery, data integrity and financial reconciliation safeguards. Specific exception classes, retry mechanisms and internal architecture are implementation decisions.

## 21.2 — Common Logging Framework

**Scope: MVP v1.**

Provide one common structured logging framework throughout Kanasu with these severity levels:

| Level | Purpose | Example |
|---|---|---|
| DEBUG | Detailed troubleshooting | Indicator calculation details |
| INFO | Normal operational events | Strategy started successfully |
| WARNING | Abnormal but manageable conditions | Temporary data connection interruption |
| ERROR | Failed operation | Historical data download failed |
| CRITICAL | Serious system or financial integrity failure | Common portfolio reconciliation failure |

Record timestamp, severity, module/service, environment (Backtesting, WFA, Paper Trading or System), activity/request identity, strategy identity and revision, instrument, error code, message and technical diagnostic details as applicable. Default logging level INFO; support temporary DEBUG logging for selected modules when troubleshooting. Preserve ERROR and CRITICAL records regardless of ordinary logging preferences, subject to applicable technical retention and storage safeguards. Logging must not unnecessarily delay trading or market data processing. Avoid unnecessary tick-by-tick or indicator-calculation logging in normal operation. Never record passwords, API secrets, authentication tokens or other confidential credentials. Maintain separate authoritative trading, financial and security audit records unaffected by technical logging preferences. Logging library, internal format and storage architecture are implementation decisions.

## 21.3 — Log Retention and Storage Management

**Scope: MVP v1.**

Apply separate technical log retention defaults:

| Record category | Default retention |
|---|---|
| DEBUG technical logs | 7 days |
| INFO technical logs | 30 days |
| WARNING technical logs | 90 days |
| ERROR technical logs | 180 days |
| CRITICAL technical logs | 365 days |
| Security audit records | 180 days under 3.12, subject to its existing conditions |
| Notification history | Indefinite under 18.6 |
| Trading and financial records | Previously approved long-term retention |
| Research results/evidence | Previously approved retention and dependency safeguards |

Provide automatic log rotation, compression of older technical logs and deletion of expired technical logs. Allow configurable technical retention periods and maximum technical log storage capacity under Settings. Warn before available storage becomes critically low. Preserve diagnostic records associated with unresolved critical incidents until resolution, within safe storage limits. Detect logging failures and storage exhaustion without unnecessarily interrupting unaffected trading activities; retain all previously approved safety and integrity restrictions. Technical cleanup must never delete trading or financial records, research evidence or separately governed audit records. No additional paid logging service required.

## 21.4 — Technical Logs and Diagnostics Interface

**Scope: MVP v1 Partial.**

**MVP v1:** Provide Settings → System & Services → Logs & Diagnostics, reusing existing service monitoring and activity navigation. Display recent technical logs, message/error-code search, severity/module/environment/strategy filters, date range, automatic refresh, expandable error details, selected-log export (TXT, CSV or JSON), Copy Diagnostics for troubleshooting, and log storage usage and retention settings. Error notifications link to corresponding diagnostic records wherever available; strategy and activity pages provide direct access to relevant logs. Exclude confidential credentials from exported/copied diagnostics. Viewing/exporting logs must not interfere with trading activities. Display actual retained coverage and identify unavailable records. Restrict technical log access to authenticated users, preserving previously approved security audit access restrictions. This partially advances the service logs interface previously deferred under 1.18.

**Future:** Advanced observability dashboards, distributed tracing and AI-based diagnostics.

## 21.5 — Error Investigation and Recovery Tracking

**Scope: MVP v1 Partial.**

**MVP v1:** Assign a unique incident reference to significant errors/incidents and associate related logs, notifications and recovery attempts. Identify affected services, strategies and trading activities; record recovery attempts and actual outcomes. Support incident statuses Unresolved (problem active), Recovering (recovery in progress), Action Required (user intervention necessary) and Resolved (successful recovery verified). Automatically mark an incident resolved only when applicable recovery checks succeed; acknowledgement is not resolution and must not bypass trading restrictions or approved resumption safeguards. Present incident details through the existing Logs & Diagnostics interface, without a separate incident management workspace or external monitoring service.

Illustrative market data interruption lifecycle under one incident reference: connection lost, affected new entries suspended, automatic reconnection attempted, connection restored, missing data recovery initiated, trading state successfully reconciled, eligible activities resumed and incident marked resolved. These steps illustrate associated events, not guaranteed timings or automatic resumption without the approved readiness, qualification and risk checks.

**Future:** Automated root-cause analysis, predictive failure detection and advanced incident management.

### Portion 21 — Repository comparison and implementation boundaries

Design-stage source inspection at baseline `f3aef1a744932fdcfb24b15fbce7e684bd30a19f` confirms `core/logging/logger.py` uses Python named loggers and `core/logging/log_config.py` configures INFO by default with timestamp, severity, logger name and message, file and console handlers. Reuse and extend these foundations as appropriate; the inspected configuration alone does not establish structured activity context, severity-based retention, automatic rotation/compression, secret redaction, incident tracking or an authenticated diagnostics interface. Validate common error handling, isolation and recovery, logging failure/storage safeguards, confidential data protection, independent retention and authoritative record preservation, incident traceability and diagnostic navigation/export through normal functional and regression tests. Public conceptual references discussed include Zerodha Kite Connect, QuantConnect LEAN, NautilusTrader, Tradetron, Render and Python logging; external documentation was not independently reverified during consolidation. No exact third-party interface replication or additional mandatory paid service is specified. No application code, tests, dependencies or runtime records were modified or runtime-tested during design consolidation.

### Portion 21 completion status

5 approved decisions: 3 MVP v1 (21.1–21.3), 2 MVP v1 Partial (21.4–21.5). Upon verified append-only publication, cumulative functional design is 21 of 21 portions (100%), 241 approved decisions (48 MVP v1 including the 13.7 scope boundary, 187 MVP v1 Partial, 6 Future). This supersedes the earlier 20-portion completion count, without removing or reopening prior approved functionality. All functional design portions are approved. Design approval/publication and implementation/verification are separate. The next phase is repository-to-design implementation gap analysis and practical implementation sequencing under the active Global SOP, maximizing reuse of existing code. This completion statement neither certifies implementation or runtime verification nor changes milestone implementation status or authorizes subsequent protected Git operations.
