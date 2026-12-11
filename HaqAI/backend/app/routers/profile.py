from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user
from app.models import Location, User, UserLocation, UserProfile
from app.routers.auth import user_view
from app.schemas import LocationUpdate, ProfileUpdate, UserRead

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=UserRead)
def profile(user: User = Depends(current_user)) -> UserRead:
    return user_view(user)


@router.put("", response_model=UserRead)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> UserRead:
    if user.profile is None:
        user.profile = UserProfile(user_id=user.id)
    if payload.display_name is not None:
        user.profile.display_name = payload.display_name.strip() or None
    if payload.preferred_language is not None:
        user.profile.preferred_language = payload.preferred_language.value
    db.commit()
    db.refresh(user)
    return user_view(user)


@router.put("/location", response_model=UserRead)
def update_location(
    payload: LocationUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> UserRead:
    if not db.get(Location, payload.location_id):
        raise HTTPException(status_code=404, detail="Location not found")
    preference = db.query(UserLocation).filter_by(user_id=user.id).first()
    if preference:
        preference.location_id = payload.location_id
    else:
        db.add(UserLocation(user_id=user.id, location_id=payload.location_id, location_type="home"))
    db.commit()
    db.refresh(user)
    return user_view(user)
