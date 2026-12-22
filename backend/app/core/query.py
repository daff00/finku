from typing import Any

from sqlalchemy.orm import Query, Session


def scoped_query(db: Session, model: Any, user_id: int) -> Query:
    return db.query(model).filter(model.user_id == user_id)


def paginate(query: Query, limit: int, offset: int) -> Query:
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if offset < 0:
        raise ValueError("offset must be non-negative")
    return query.limit(limit).offset(offset)
