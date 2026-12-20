import sys
import traceback
from pathlib import Path

try:
    import app
    app.main()
except Exception:
    if '--selftest' in sys.argv:
        Path(r'E:\Freefall\error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        sys.exit(1)
    raise
