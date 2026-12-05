"""
BlueTunth MCP Server
Exposes Bluetooth + OBD2 capabilities as MCP tools to AI assistants (Claude, etc.)
Run standalone: python run.py --mcp
"""
import json
import logging
import sys
from mcp.server.fastmcp import FastMCP
from config import Config

logger = logging.getLogger("bluetunth.mcp.server")

mcp = FastMCP(Config.MCP_SERVER_NAME)

# Import all tools
from mcp.tools import register_all_tools
from mcp.extended_tools import register_extended_tools
from mcp.diagnostic_tools import register_diagnostic_tools
register_all_tools(mcp)
register_extended_tools(mcp)
register_diagnostic_tools(mcp)


def run_mcp_server():
    """Run MCP server in stdio mode (for Claude Desktop / MCP clients)."""
    logger.info(f"Starting {Config.MCP_SERVER_NAME} MCP server v{Config.MCP_SERVER_VERSION}")
    mcp.run()
