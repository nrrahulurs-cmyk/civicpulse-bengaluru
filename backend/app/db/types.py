import json
from typing import Any

from geoalchemy2 import Geometry
from pgvector.sqlalchemy import Vector
from sqlalchemy import Text
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class GeoPolygonType(TypeDecorator[str]):
    """Store PostGIS MultiPolygon(4326) on PostgreSQL and GeoJSON text on SQLite."""

    impl = Text
    cache_ok = True
    spatial_index = False

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect is not None and dialect.name == "postgresql":
            return dialect.type_descriptor(
                Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False)
            )
        return Text() if dialect is None else dialect.type_descriptor(Text())


class GeoPointType(TypeDecorator[str]):
    """Store PostGIS Point(4326) on PostgreSQL and WKT/JSON text on SQLite."""

    impl = Text
    cache_ok = True
    spatial_index = False

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect is not None and dialect.name == "postgresql":
            return dialect.type_descriptor(
                Geometry(geometry_type="POINT", srid=4326, spatial_index=False)
            )
        return Text() if dialect is None else dialect.type_descriptor(Text())


class EmbeddingVectorType(TypeDecorator[list[float]]):
    """Store pgvector Vector(dim) on PostgreSQL and JSON float list on SQLite."""

    impl = Text
    cache_ok = True

    def __init__(self, dim: int = 384) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect is not None and dialect.name == "postgresql":
            return dialect.type_descriptor(Vector(self.dim))
        return Text() if dialect is None else dialect.type_descriptor(Text())

    def process_bind_param(self, value: list[float] | None, dialect: Dialect) -> Any:
        if value is None:
            return None
        if dialect.name == "postgresql":
            return value
        return json.dumps(value)

    def process_result_value(self, value: Any, dialect: Dialect) -> list[float] | None:
        if value is None:
            return None
        if isinstance(value, str):
            loaded = json.loads(value)
            return [float(x) for x in loaded]
        return [float(x) for x in value]
