"""Direct OAuth callback to preserve Discord's code and state query parameters."""
from pathlib import Path
import sys
root=str(Path(__file__).resolve().parents[2])
if root not in sys.path:sys.path.insert(0,root)
from api.hp import handler
