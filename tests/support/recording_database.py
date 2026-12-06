from typing import Any


class RecordingDatabase:
    def __init__(self, *answers: list[dict[str, Any]]) -> None:
        self.statements: list[tuple[str, tuple[Any, ...]]] = []
        self._answers = list(answers)

    async def execute(self, query: str, parameters: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        self.statements.append((" ".join(query.split()), parameters))
        return self._answers.pop(0) if self._answers else []
