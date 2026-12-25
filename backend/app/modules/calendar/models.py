"""Calendar tables: everything shown on a day, and the people on it."""
import enum
import datetime as dt
import uuid

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, Enum, ForeignKey, Index, String, Text, Time, Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, HouseholdScoped, IdMixin, TimestampMixin


class ItemType(str, enum.Enum):
    event = "event"
    task = "task"
    errand = "errand"
    chore = "chore"
    bill = "bill"
    income = "income"


class ChorePicture(str, enum.Enum):
    clean = "clean"
    trash = "trash"
    laundry = "laundry"
    dishes = "dishes"
    plants = "plants"
    vacuum = "vacuum"
    bathroom = "bathroom"
    pet = "pet"
    bed = "bed"
    cooking = "cooking"


class Item(IdMixin, HouseholdScoped, TimestampMixin, Base):
    """One thing on one day: an event, task, errand, chore, bill or income.

    A repeating item is one row per date; the rows share series_id.
    Bills need amount_cents and category_id, except imported ones until someone fills them in;
    only chores have a picture. Income has the amount expected, and once received the transaction it became.
    """

    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint(
            "(type IN ('bill', 'income') OR amount_cents IS NULL) AND (type = 'bill' OR category_id IS NULL)", name="bill_fields"
        ),
        CheckConstraint("picture IS NULL OR type = 'chore'", name="chore_picture"),
        Index("ix_items_household_id_date", "household_id", "date"),
        Index("uq_items_transaction_id", "transaction_id", unique=True),
    )
    type: Mapped[ItemType] = mapped_column(Enum(ItemType, name="item_type"))
    date: Mapped[dt.date] = mapped_column(Date)
    time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)  # empty = all day
    title: Mapped[str] = mapped_column(String(200))
    where: Mapped[str] = mapped_column(String(255), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    color: Mapped[str | None] = mapped_column(String(40), nullable=True)  # empty = the type's colour
    done: Mapped[bool] = mapped_column(Boolean, default=False)  # for a bill: paid; for income: received
    everyone: Mapped[bool] = mapped_column(Boolean, default=False)
    series_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    # How it repeats, in words: "Every week". Google has patterns the form doesn't offer.
    repeats: Mapped[str | None] = mapped_column(String(120), nullable=True)
    picture: Mapped[ChorePicture | None] = mapped_column(Enum(ChorePicture, name="chore_picture"), nullable=True)
    amount_cents: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # Budget categories belong to the budget module; the FK is by table name only.
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    # Income that was received: its transaction, and whether the tick added it (or found it there already).
    # Received without one means it isn't in the budget, like pay from before it was imported.
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    made_transaction: Mapped[bool] = mapped_column(Boolean, default=False)

    source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # "google" if imported from there

    people: Mapped[list["ItemPerson"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="ItemPerson.position"
    )


class ItemPerson(Base):
    """A person named in an item's Who. member_id is set when they are a household member;
    name keeps the name as written, so a helper or a removed member still shows."""

    __tablename__ = "item_people"
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("items.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("members.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(120))
