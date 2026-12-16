"""Uploads module: pictures of bank statements and transaction screenshots.

Flow: upload image -> worker reads it (StatementReader) -> rows wait for the
user to review -> on confirm, publish StatementParsed -> the budget module adds
the transactions (deduped) and the calendar's day totals update with them.
"""
