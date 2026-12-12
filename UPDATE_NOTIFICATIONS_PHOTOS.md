# EventFlow — notifications and photos update

Stop the running server (Ctrl+C), close it, and back up your current eventflow.sqlite and the three source files below. Extract this patch into the folder containing main.cpp and Start_EventFlow.bat, preserving the web/ subfolder. Replace server.py, web/app.js, web/style.css. This app.js includes the earlier View order update. No C++ rebuild is needed. Run Start_EventFlow.bat and hard refresh the browser (Ctrl+F5). Sign in again.

The database migration adds notifications.is_read and uploaded_images without resetting any records. Existing notifications initially count as unread. Customers see an unread count; the browser checks for new messages every ten seconds while signed in. Booking confirmation, cancellation, and ticket check-in generate notices. Mark all as read persists for that account. This is an in-site alert, not an operating-system push notification.

Administrators can upload JPG, PNG or WebP images up to 5 MB when creating events or venues. For existing events use Events > Edit > Event cover photo > Save photo. For existing venues use Venues > Change photo > Save photo. Uploaded image bytes are saved in SQLite; built-in images remain available. Image-only updates do not change bookings or venue layouts. Image type is checked using file signatures; full image decoding is left to the browser.

Tested: original C++/HTTP integration suite, new migration/notification/image upload/access-control integration test, JavaScript syntax. Browser visual testing remains to be done on the user's laptop. Optional: python -m unittest -v test_notifications_photos (compiled engine required).
