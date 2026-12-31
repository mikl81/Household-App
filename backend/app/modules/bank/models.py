"""Bank tables: connected banks, and the transactions they reported."""
import datetime as dt
import enum
import uuid

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Enum, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, HouseholdScoped, IdMixin, JSONType, TimestampMixin


class BankState(str, enum.Enum):
    pending = "pending"  # not final at the bank yet, so not counted
    review = "review"  # waiting for someone to file it
    added = "added"  # filed in the budget (and perhaps deleted there since)
    aside = "aside"  # kept out of the budget, such as a transfer between the household's own accounts


class BankConnection(IdMixin, HouseholdScoped, TimestampMixin, Base):
    """One sign-in at one bank, made by one member."""

    __tablename__ = "bank_connections"
    __table_args__ = (Index("uq_bank_connections_item_id", "item_id", unique=True),)
    member_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"))
    institution_id: Mapped[str] = mapped_column(String(80))
    institution_name: Mapped[str] = mapped_column(String(255))
    item_id: Mapped[str] = mapped_column(String(255))  # Plaid's id for the connection
    # Encrypted with HH_SECRET_KEY.
    access_token: Mapped[str] = mapped_column(Text)
    # How far the changes at Plaid have been read. Saved together with what was read.
    cursor: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[dt.date] = mapped_column(Date)  # anything earlier is left out
    # [{id, name, mask, type, subtype, shared, same_as, chosen}]; shared = another connection already brings this
    # account in, as its account same_as; chosen = a person said so, or said that it isn't.
    accounts: Mapped[list] = mapped_column(JSONType, default=list)
    # Why it can't be read, until it can: "sign_in" (the bank wants the person again), "ended" (gone at Plaid) or
    # "key" (HH_SECRET_KEY changed). Empty for an outage, which passes by itself.
    problem: Mapped[str | None] = mapped_column(String(20), nullable=True)
    synced_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BankTransaction(IdMixin, HouseholdScoped, TimestampMixin, Base):
    """A transaction as the bank reported it. Once filed, it points at its row in the budget."""

    __tablename__ = "bank_transactions"
    __table_args__ = (
        Index("uq_bank_transactions_household_id_plaid_id", "household_id", "plaid_id", unique=True),
        Index("ix_bank_transactions_household_id_state", "household_id", "state"),
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("bank_connections.id", ondelete="CASCADE"), index=True
    )
    plaid_id: Mapped[str] = mapped_column(String(255))
    account_id: Mapped[str] = mapped_column(String(255))
    date: Mapped[dt.date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(255))
    merchant_key: Mapped[str] = mapped_column(String(255))  # the same for every purchase at one merchant
    amount_cents: Mapped[int] = mapped_column(BigInteger)  # money out is negative, as in the budget
    currency: Mapped[str | None] = mapped_column(String(20), nullable=True)
    category: Mapped[str] = mapped_column(String(80))  # Plaid's detailed category
    state: Mapped[BankState] = mapped_column(Enum(BankState, native_enum=False, length=20))
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_row: Mapped[bool] = mapped_column(Boolean, default=False)  # filing added the budget row, not only linked it
    # What filing last put in the budget row. Anything that differs now was changed by someone.
    # For a row that was there already, also what it was before.
    saved: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
