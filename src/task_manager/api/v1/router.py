"""Aggregates all API v1 routers."""

from fastapi import APIRouter

from task_manager.api.v1.tasks import router as tasks_router

api_v1_router = APIRouter()
api_v1_router.include_router(tasks_router)
