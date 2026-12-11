import uuid

from sqlalchemy import ForeignKey, Index, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class UserInterestCategory(Base):
    """Normalized category interests owned by a single user account."""

    __tablename__ = "user_interest_categories"
    __table_args__ = (
        Index("ix_user_interest_categories_category_id", "category_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("opportunity_categories.id", ondelete="CASCADE"),
        primary_key=True,
    )

    user = relationship("User", back_populates="interest_categories")
    category = relationship("OpportunityCategory")
