from pydantic import BaseModel


class MigrationStatus(BaseModel):
    versions: dict[str, int]  # per type, the version the loader writes today
    outdated: dict[str, int]  # per type, the documents still below it


class MigrationResult(BaseModel):
    migrated: dict[str, int] = {}  # per step ("champion v1"), the documents it changed
    warnings: list[str] = []
    errors: list[str] = []
