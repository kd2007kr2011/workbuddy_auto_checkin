"""Buddy travel operation facade."""


def run_buddy(headers, endpoint):
    from wb_auto import run_buddy as operation
    return operation(headers, endpoint)


def query_buddy(headers, endpoint):
    from wb_auto import query_buddy as operation
    return operation(headers, endpoint)
