"""兼容入口：转发到 legacy.cli_stack.core_server。"""

from legacy.cli_stack.core_server import init, main

__all__ = ["init", "main"]


if __name__ == "__main__":
    init()
