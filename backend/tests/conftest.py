import os

# API tests run against the committed mock so they pass on any machine (CI, Isha's laptop).
os.environ.setdefault("OFFERLEDGER_MODE", "mock")
