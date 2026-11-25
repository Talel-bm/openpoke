"""Routing evaluation: which execution agent gets each request (SPEC 9).

world.py and harness.py import `server`, which binds its data paths at import
time; run.py sets OPENPOKE_DATA_DIR and USER_IDENTITIES before importing them.
cases.py, costs.py and score.py don't import `server`.
"""
