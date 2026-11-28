"""faved-mcp: an MCP server for Faved."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("faved-mcp")
except PackageNotFoundError:  # running from a source tree without installed metadata
    __version__ = "0.0.0"
