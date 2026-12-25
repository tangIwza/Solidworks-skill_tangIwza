"""Run the upstream SolidWorks tools as a local, on-demand stdio server."""

import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
os.environ.setdefault("PYTHON_DOTENV_DISABLED", "1")
os.environ["SW_MCP_HOST"] = "127.0.0.1"
os.environ["SW_MCP_SMB_PATH"] = str(ROOT / "exports")
os.environ["SW_MCP_SMB_CLIENT_PATH"] = ""

template = Path(r"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2024\templates\Drawing.DRWDOT")
if template.is_file():
    os.environ.setdefault("SW_MCP_TEMPLATE", str(template))

sys.path.insert(0, str(ROOT / "src"))
from errors import SWNotRunningError
from server import mcp, sw
import win32com.client
from pywintypes import com_error


def main() -> None:
    upstream_execute = sw.execute

    async def execute(func, *args, **kwargs):
        def call_with_active_document_session():
            try:
                sw._sw_app = win32com.client.GetActiveObject("SldWorks.Application")
            except com_error as error:
                raise SWNotRunningError(
                    "Open SOLIDWORKS on this Windows desktop, then retry the tool."
                ) from error
            try:
                return func(*args, **kwargs)
            finally:
                sw._sw_app = None

        return await upstream_execute(call_with_active_document_session)

    # Let the upstream single-threaded COM worker serve requests. Attach on that
    # thread for each operation, so MCP discovery works with SOLIDWORKS closed.
    sw._init_com = lambda: None
    sw.execute = execute
    (ROOT / "exports").mkdir(exist_ok=True)
    sw.start()
    try:
        mcp.run(transport="stdio")
    finally:
        sw.shutdown()


if __name__ == "__main__":
    main()
