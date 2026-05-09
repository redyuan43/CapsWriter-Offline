"""兼容入口：转发到 backend.http_api.app。"""

from backend.http_api.app import create_app, main

__all__ = ["create_app", "main"]


if __name__ == "__main__":
    main()
