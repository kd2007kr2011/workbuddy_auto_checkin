"""Programmatic task entry point."""


def execute(task="full"):
    from wb_auto import main
    return main(["--task", task])
