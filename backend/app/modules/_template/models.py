from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, HouseholdScoped, IdMixin, TimestampMixin


class Item(IdMixin, HouseholdScoped, TimestampMixin, Base):
    __tablename__ = "template_items"
    name: Mapped[str] = mapped_column(String(120))
