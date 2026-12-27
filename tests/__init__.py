"""Only for `python -m unittest tests.test_x`: puts this folder on the path
so `import _isolated` resolves the way it does under `discover -s tests`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
