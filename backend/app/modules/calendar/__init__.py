"""Calendar module: events, tasks and errands, plus read-only items derived from
other modules (chore assignments, bill due dates).

Recurring items are stored once as an RRULE and expanded at read time.
Everything is stored in UTC and displayed in the household timezone.
"""
