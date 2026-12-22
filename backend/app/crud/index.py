from abc import ABC, abstractmethod

from sqlalchemy.orm import Session


class IRepository[ItemT, DbT](ABC):
    """Contract for the repositories in this layer.

    ``ItemT`` is the input DTO accepted by :meth:`add`, ``DbT`` the persisted DTO
    returned by :meth:`add` and :meth:`get_all`.
    """

    @abstractmethod
    def __init__(self, session: Session):
        raise NotImplementedError

    @abstractmethod
    def get_all(self) -> list[DbT]:
        raise NotImplementedError

    @abstractmethod
    def add(self, item: ItemT) -> DbT:
        raise NotImplementedError
