# EventFlow Web — C++ design patterns project

A local browser-based event-management prototype inspired by the supplied black/lime design reference. The structure is adapted from the supplied FinTrack example: `main.cpp`, `server.py`, `web/index.html`, `web/style.css`, `web/app.js`, Visual Studio solution and Windows batch launchers. No FinTrack data or finance logic is included.

## Start on Windows
1. Extract this folder separately from the existing Qt project (e.g. `D:\EventFlowWeb`).
2. Install Python 3 if `py -3 --version` does not work. No pip dependencies.
3. Run `Build_EventFlow.bat`. The script uses a C++17 compiler already on PATH, the existing MinGW compiler in D:\Qt or C:\Qt, or MSVC from a Developer Command Prompt. It does not link any Qt libraries. Alternatively, open `EventFlow.sln` in Visual Studio 2022 with Desktop development with C++ installed; build x64 Release.
4. Run `Start_EventFlow.bat`. On first launch, enter a name, email and private administrator password (12–128 characters) in the terminal. Password entry is hidden. There is no one-time code because only the operator of the local server can provision the initial administrator. Public registration always creates customers. Keep the server terminal open.
5. Open http://127.0.0.1:8765 if the browser does not open automatically. Sign in with your administrator account. Sign out and register a different customer email to test buying tickets.
6. Stop the server with Ctrl+C. Launch again using `Start_EventFlow.bat` without rebuilding unless C++ changes.

To initialize an empty database instead, use PowerShell in the project directory: `$env:EVENTFLOW_DB = "$PWD\fresh.sqlite"; py -3 server.py --empty`. A new administrator is required for each database. The default database is `eventflow.sqlite`; it is created automatically. Never share a database containing real accounts. Backup while the server is stopped.

## Architecture
Browser -> JSON HTTP requests -> Python standard-library HTTP adapter -> C++ executable via stdin/stdout. Python handles account hashing, authorization, SQLite persistence, request validation and transactions. For every quote and confirmed purchase, C++ validates seat availability/duplicates, creates the ticket objects, applies a pricing policy, adds optional services, and calculates the amount. On confirmation, the C++ observer emits a notification persisted in the same SQLite transaction as the booking. Python does not recalculate ticket prices. Amounts are integer piastres.

| Pattern | C++ participants | Runtime use |
|---|---|---|
| Factory Method | TicketCreator, StandardCreator, VIPCreator, Ticket, StandardTicket, VIPTicket | Ticket type derived from chosen seat |
| Decorator | Ticket, ServiceDecorator | Optional fee per ticket |
| Strategy | PricingStrategy, RegularPricing, DiscountPricing | Normal or discounted event prices |
| Observer | BookingPublisher, BookingObserver, NotificationObserver | Confirmation notification |

## Baseline features
- 5 previously selected TicketsMarche sample events and 3 venues; dates/prices follow the previous EventFlow catalog. The Standard/VIP mapping, cover artwork, seating layouts, and descriptions are illustrative project data rather than official ticket categories or posters. The events have fixed December 2026 dates; edit them in the administrator portal to future dates for a later demo.
- Minimalist login and customer registration; role-based administrator pages.
- Event discovery and search, category filters, detail page, manual seats, C++ pricing, simulated payment, ticket references, cancellation, notifications and browser Print/Save PDF.
- Admin overview, add/edit events, add venues, bookings list, attendance check-in, duplicate check-in rejection. Optional discount and service kept in collapsed pricing controls for academic demonstration.
- Near-black/lime styling on every page, reused illustrative artwork from the prior EventFlow assets. No official venue photos or event posters.

## Tests
After building, `py -3 test_eventflow.py` runs two automated test methods (multiple assertions): C++ patterns and validation, and an isolated HTTP/SQLite workflow covering five seed events, three venues, admin login, customer registration, authorization, quote, declined payment, confirmed purchase, duplicate seat rejection, notifications, cancellation, seat release, rebooking and duplicate check-in. `node --check web/app.js` is optional JS syntax validation. Linux C++ build: `mkdir -p bin && g++ -std=c++17 -O2 main.cpp -o bin/eventflow`.

## Scope / limitations
This is a new local baseline, not a direct Qt port. The prior 10 Qt tests do not apply. The C++ build and API tests passed in Linux; browser execution in the sandbox was blocked by local-navigation policy. Windows build and visual browser acceptance remain to be verified. No production hosting, real payments, direct PDF file generation, file uploads, editable venue layouts, event cancellation/publishing workflow, or separate report export yet. Browser print dialog can save a ticket as PDF. The simple local server is bound to loopback and not intended for public deployment. No old SQLite accounts or bookings are imported.
