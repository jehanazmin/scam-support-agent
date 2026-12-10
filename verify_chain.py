"""Shortcut so the contract command works from the repository root:  python verify_chain.py <audit.jsonl>"""
import pathlib
import runpy
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "src"))
runpy.run_path(str(pathlib.Path(__file__).resolve().parent / "src" / "verify_chain.py"), run_name="__main__")
