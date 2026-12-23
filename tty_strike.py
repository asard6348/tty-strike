import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tts.engine import require

if __name__ == '__main__':
    require()
    from tts.app import run
    run()
