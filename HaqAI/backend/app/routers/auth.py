from fastapi import APIRouter, Depends

from app.dependencies import current_user
from app.models import User
from app.schemas import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


def user_view(user: User) -> UserRead:
    home_loc = user.user_locations[0].location if user.user_locations else None
    return UserRead(
        id=user.id,
        supabase_user_id=user.supabase_user_id,
        email=user.email,
        role=user.role.value,
        display_name=user.profile.display_name if user.profile else None,
        preferred_language=user.profile.preferred_language if user.profile else "ur",
        avatar_url=user.profile.avatar_url if user.profile else None,
        location_id=home_loc.id if home_loc else None,
        location_name=home_loc.name if home_loc else None,
    )


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(current_user)) -> UserRead:
    return user_view(user)
