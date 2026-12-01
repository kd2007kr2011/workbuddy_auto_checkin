"""Check-in operation facade.

The validated endpoint implementation remains in ``wb_auto`` for backward
compatibility with existing users importing that script directly.
"""


def run_checkin(headers, endpoint):
    from wb_auto import run_checkin as operation
    return operation(headers, endpoint)


def query_checkin(headers, endpoint):
    from wb_auto import query_checkin as operation
    return operation(headers, endpoint)
