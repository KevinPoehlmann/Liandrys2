from fastapi import APIRouter, HTTPException

import src.server.database as db
from src.server.loader.patchloader import patch_load_lock
from src.server.migrations import migrate
from src.server.models.migration import MigrationResult, MigrationStatus


admin = APIRouter()


@admin.get("/")
async def get_migration_status() -> MigrationStatus:
    return MigrationStatus(versions=db.SCHEMA_VERSIONS, outdated=await db.count_outdated_documents())


@admin.post("/")
async def run_migration() -> MigrationResult:
    if patch_load_lock.locked():
        raise HTTPException(status_code=409, detail="A patch load is running; migrate after it.")
    async with patch_load_lock:
        return await migrate()
