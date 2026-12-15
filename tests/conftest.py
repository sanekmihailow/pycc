import pandas as pd
import pytest


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch, tmp_path):
    """Run every test in an empty dir so a developer's .env doesn't leak in."""
    import os

    for k in list(os.environ):
        if k.split("__")[0] in {"INPUT_FORMAT", "OUTPUT_FORMAT", "HAS_HEADER", "SEP", "OUT_SEP",
                                "ENCODING", "SHEET", "DELETE_SOURCE", "DELETE_INTERMEDIATE", "DEBUG", "CUT", "FILTER", "SORT",
                                "UNIQ", "GROUP"}:
            monkeypatch.delenv(k, raising=False)
    monkeypatch.chdir(tmp_path)
    # messages in English regardless of the developer's locale
    for k in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(k, raising=False)
    from pycc import i18n
    i18n.setup("en")


RULES = [
    {"Rule Name": "allow-web", "Enabled": "true", "Source Zones": "LAN",
     "Destination Zones": "DMZ", "Source Networks": "10.0.0.0/24",
     "Destination Networks": "web-srv", "Destination Ports": "443", "Comment": "x"},
    {"Rule Name": "allow-web", "Enabled": "true", "Source Zones": "LAN",
     "Destination Zones": "DMZ", "Source Networks": "10.0.1.0/24",
     "Destination Networks": "web-srv", "Destination Ports": "443", "Comment": ""},
    {"Rule Name": "allow-dns", "Enabled": "false", "Source Zones": "LAN",
     "Destination Zones": "WAN", "Source Networks": "any",
     "Destination Networks": "8.8.8.8", "Destination Ports": "53", "Comment": ""},
    {"Rule Name": "deny-all", "Enabled": "true", "Source Zones": "WAN",
     "Destination Zones": "LAN", "Source Networks": "any",
     "Destination Networks": "any", "Destination Ports": "", "Comment": "last"},
]


@pytest.fixture
def rules_df():
    return pd.DataFrame(RULES, dtype=str)


@pytest.fixture
def rules_csv(tmp_path, rules_df):
    p = tmp_path / "rules.csv"
    rules_df.to_csv(p, index=False, sep=";")
    return p
