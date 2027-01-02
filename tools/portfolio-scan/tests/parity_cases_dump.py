import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parity_cases import build
json.dump(build(), sys.stdout)
