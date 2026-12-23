import io
import os
import re


def _read_version():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'pyproject.toml')
    try:
        with io.open(path, encoding='utf-8') as handle:
            text = handle.read()
    except (OSError, IOError):
        return '0+unknown'
    match = re.search(r'^\[project\][^\[]*?^version\s*=\s*["\']([^"\']+)["\']', text, re.M)
    return match.group(1) if match else '0+unknown'


__version__ = _read_version()
