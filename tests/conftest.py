import sys
from pathlib import Path

AZURE_FUNCTIONS = Path(__file__).resolve().parents[1] / "AzureFunctions"
if str(AZURE_FUNCTIONS) not in sys.path:
    sys.path.insert(0, str(AZURE_FUNCTIONS))
