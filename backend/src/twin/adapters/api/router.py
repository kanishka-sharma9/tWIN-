from fastapi import APIRouter

from twin.adapters.api import auth, files, folders, google, health, uploads
from twin.adapters.api.errors import ERROR_RESPONSES

api_router = APIRouter(responses=ERROR_RESPONSES)
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(google.router)
api_router.include_router(files.router)
api_router.include_router(folders.router)
api_router.include_router(uploads.router)
