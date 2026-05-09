"""兼容入口：转发到 legacy.cli_stack.core_client。"""

from legacy.cli_stack.core_client import init_file, init_mic, main_file, main_mic

__all__ = ["init_file", "init_mic", "main_file", "main_mic"]


if __name__ == "__main__":
    import sys
    import typer
    from legacy.cli_stack.core_client import _ensure_macos_permission

    _ensure_macos_permission()
    if sys.argv[1:]:
        typer.run(init_file)
    else:
        init_mic()
