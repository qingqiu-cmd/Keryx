"""A deliberately small in-memory database stand-in."""


class DemoDatabase:
    """Counts commits so the service can be exercised without a real DB."""

    def __init__(self) -> None:
        self.commits = 0
        self.inputs: list[str] = []

    def commit(self) -> None:
        self.commits += 1

    def execute(self, sql: str, params: tuple[str, ...] = ()) -> list[tuple[str, float]]:
        self.inputs.append(sql)
        return []


db = DemoDatabase()
