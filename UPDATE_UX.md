# EventFlow — UX upgrade

Cumulative patch based on Notifications/Photos server and Attendance UI. Preserves the C++ engine, data model, order details, manual seat selection, check-in and attendance map. No database, executable or credentials are included.

## Windows installation
1. Stop the server (Ctrl+C). Back up eventflow.sqlite while the server is stopped; if you configured EVENTFLOW_DB, back up that database instead. Also back up server.py, web/app.js and web/style.css.
2. Extract the archive into the actual project folder containing server.py, main.cpp and Start_EventFlow.bat. For this laptop: D:\EventFlowWeb\EventFlowWeb. Merge the web folder; do not delete or replace the entire web directory. Existing index.html and images remain unchanged.
3. Install the QR encoder in the same Python environment as the launcher: `py -3 -m pip install -r requirements-ux.txt` (if py is unavailable, use `python -m pip install -r requirements-ux.txt`). Internet access is needed unless dependency is cached. QR uses qrcode 8.2 and SVG without Pillow.
4. Launch `.\Start_EventFlow.bat`, press Ctrl+F5 in the browser, and sign in with existing credentials. No C++ rebuild or database reset required.
5. Optional isolated tests: `py -3 -m unittest -v test_eventflow test_notifications_photos test_ux`. With Node.js: `node test_ux_ui.js`; if the attendance test is in the project, `node test_attendance_ui.js`.

## Changes
- Individual digital tickets include event artwork, venue, guest, seat, type, order, status, price, reference and QR. QR encodes the existing ticket reference and is served only to its owner or administrator. Cancelled tickets cannot retrieve a QR. Print/Save PDF uses browser print and waits for QR images. Camera scanning is not included; check-in still uses the existing reference or Admit button.
- Three-step checkout: seats, review/payment, confirmation. C++ calculates pricing; the adapter rejects changed quoted totals. Simulated payments only.
- Profile updates name/email/password, requires current password, rejects duplicate email and mismatched password confirmation. Other sessions are invalidated after email/password changes.
- Admin unread notifications for new bookings and cancellations. Confirmation uses existing C++ Observer output; no historical alerts backfilled. Polling every 10 seconds.
- Booking filters by order number (exact with #), customer, event, venue, seat, reference and status. Dashboard charts reflect confirmed sales and revenue.
- Responsive styles, transitions, reduced-motion support, and featured event carousel (upcoming published events, 15-second rotation, manual arrows, pause, hover/focus pause). No upcoming events: original banner fallback.

## Verification
Original integration tests, new UX integration test, JS syntax, attendance UI test and UX UI tests passed in the Linux environment. SVG QR was rasterized and decoded to the original reference. Actual headless browser navigation was blocked by the environment (ERR_BLOCKED_BY_ADMINISTRATOR); actual Windows/browser visual appearance, checkout interaction and printing remain to be checked manually. No schema or C++ source changes. No production hosting or real payments.
