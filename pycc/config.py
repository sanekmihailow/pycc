"""Typed settings loaded from environment / .env (lowest priority layer)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

from .i18n import _

Match = Literal["exact", "regex", "contains"]


class CutSettings(BaseModel):
    mode: Literal["keep", "drop"] = "keep"
    columns: list[str] = []


class FilterSettings(BaseModel):
    # dict {field: value | [values] | null} or list of expressions ("F=v", "F!=v", "F~re", "F")
    fields: dict[str, Any] | list[str] = {}
    match: Match = "exact"
    ignore_case: bool = False


class SortSettings(BaseModel):
    by: list[str] = []
    desc: bool = False
    numeric: bool = False


class UniqSettings(BaseModel):
    fields: list[str] = []
    count: bool = False
    count_column: str = "count"
    min_count: int = 1


class GroupSettings(BaseModel):
    by: list[str] = []
    join_sep: str = ", "
    count: bool = False
    count_column: str = "count"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    input_format: str | None = None
    output_format: str | None = None
    has_header: bool = True
    sep: str | None = None        # csv/txt separator, input and output; unset: csv ';', txt whitespace
    out_sep: str | None = None    # output separator, default = sep
    encoding: str = "utf-8"
    sheet: str | None = None
    delete_source: bool = False
    delete_intermediate: bool = False
    debug: bool = False

    cut: CutSettings = CutSettings()
    filter: FilterSettings = FilterSettings()
    sort: SortSettings = SortSettings()
    uniq: UniqSettings = UniqSettings()
    group: GroupSettings = GroupSettings()


def load_settings(env_file: str | None = None) -> Settings:
    """Load settings from environment + an env file (default: ./.env if present).

    An explicitly given env_file must exist. Real environment variables still win
    over values from the file.
    """
    if env_file is None:
        return Settings()
    if not Path(env_file).is_file():
        raise FileNotFoundError(_("env file not found: %(path)s") % {"path": env_file})
    return Settings(_env_file=env_file)
