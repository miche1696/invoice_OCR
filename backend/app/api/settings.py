from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import RuntimeSettingsPatch, RuntimeSettingsResponse
from app.services.runtime_settings import get_runtime_settings, update_runtime_settings

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=RuntimeSettingsResponse)
def get_settings_api(db: Session = Depends(get_db)) -> RuntimeSettingsResponse:
    runtime = get_runtime_settings(db)
    return RuntimeSettingsResponse(**runtime)


@router.patch("", response_model=RuntimeSettingsResponse)
def patch_settings_api(
    payload: RuntimeSettingsPatch,
    db: Session = Depends(get_db),
) -> RuntimeSettingsResponse:
    runtime = update_runtime_settings(db, payload.model_dump(exclude_none=True))
    return RuntimeSettingsResponse(**runtime)
