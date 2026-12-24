"""Google Calendar module: shows events from the calendars people choose, read-only.

Each member connects their own Google account and picks which of its calendars the household
sees. The worker copies those events into google_events every few minutes; the app reads the copy.
Google can't notify this server of changes, because it isn't reachable from the internet.
"""
