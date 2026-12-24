"""Uploads module: pictures of bank statements and transaction screenshots.

Flow: upload image -> worker reads it (StatementReader) and deletes it -> rows wait
for the user to review -> the kept ones become transactions, through the budget's
service, in the same save that marks the upload as added.
"""
