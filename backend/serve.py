from __future__ import annotations

import uvicorn

from backend.bootstrap import bootstrap


def main() -> None:
    bootstrap()
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    main()
