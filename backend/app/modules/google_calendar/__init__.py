"""Google Calendar module: turns entries in people's Google calendars into the household's own items.

Each member connects their own Google account and picks which of its calendars to import. Every few
minutes the worker reads them, sorts each entry into one of the app's five kinds (sorting.py) and saves
it as an ordinary item (importing.py). Google itself is only ever read.
"""
