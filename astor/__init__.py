"""Astor: a headless browser for AI agents.

Astor gives every agent its own clean, isolated browser session.
It fetches pages, runs a readable snapshot pipeline, and exposes
navigate / snapshot / click / fill / evaluate tools over MCP so
clients like Claude Desktop can drive the web directly.
"""
__version__ = "0.1.0"
__all__ = ["__version__"]
