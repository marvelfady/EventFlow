# EventFlow — optional ticket extras

Install on top of the Event Management update. Stop the server, make a copy of the project/database, then extract the files into the inner EventFlowWeb project directory (the one containing main.cpp, server.py and eventflow.sqlite). Rebuild using Build_EventFlow.bat, then start using Start_EventFlow.bat. Refresh the browser with Ctrl+F5. No new dependencies.

Administrators: Events → Edit → Ticket add-ons. Set Parking pass, Food & drinks and Event merchandise prices in EGP per ticket. Zero disables an add-on. Existing event settings are not changed automatically. The existing generic service remains available for compatibility; set it to zero if not needed.

Customers: choose seats and tick optional extras. All chosen extras apply to every selected ticket. The review page, confirmation, digital tickets and admin order details show purchased add-ons. Old bookings retain their original totals. The database migration adds two columns without replacing existing tables. Event cancellation uses the original total, including extras, for simulated refunds.

C++: main.cpp accepts the original one-fee protocol and an extended *_addons protocol. Each selected fee wraps the ticket in another ServiceDecorator; the pricing Strategy applies the discount to the base price before decorators are added. Factory Method and Observer are retained. Python validates options and persists price snapshots. JavaScript never supplies authoritative prices.

Tests: Linux C++17 build, JS syntax, five existing Python integration tests and one new add-on integration scenario passed. Windows/browser visual testing is pending. Local edits after the previously supplied Event Management update are not available for merging here: keep a backup and compare before replacing if you made additional edits.
