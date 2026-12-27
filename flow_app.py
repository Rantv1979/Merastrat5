"""Stand-alone Money Flow screen:  streamlit run flow_app.py
Read-only. Uses KITE_API_KEY (secrets or environment) plus today's access token; without them it runs in demo mode."""
import ast
import os
import pathlib

import streamlit as st

import flow_panel


def fno_symbols():
    """Read the F&O list from the main terminal's source, so there is only one copy to maintain."""
    src = pathlib.Path(__file__).with_name("trading_app_updated.py").read_text(encoding="utf-8")
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "_FNO_STATIC" for t in node.targets):
            return node.value.func.value.value.split()
    raise RuntimeError("_FNO_STATIC not found in trading_app_updated.py")


def secret(name):
    try:
        return st.secrets[name]
    except Exception:
        return os.getenv(name, "")


st.set_page_config(page_title="Money Flow", layout="wide")
kite = None
api_key = secret("KITE_API_KEY")
token = st.sidebar.text_input("Kite access token (today's)", type="password") or secret("KITE_ACCESS_TOKEN")
if api_key and token:
    from kiteconnect import KiteConnect
    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(token)
else:
    st.sidebar.info("Set KITE_API_KEY in secrets and give today's access token for live data.")
flow_panel.render(kite, fno_symbols())
