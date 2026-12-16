"""Notifications module: upcoming bills, event reminders and chore pop-ups.

Subscribers turn domain events into notification rows. The browser shows them
as pop-ups through the live SSE stream, and the worker delivers web push and
email for the ones not yet delivered.
"""
