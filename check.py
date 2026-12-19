"""Run the same offline checks locally and on GitHub Actions."""
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


def check_python():
    suite = unittest.defaultTestLoader.discover('tests')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped:
        print('Python checks require a nonempty suite and zero skipped tests.', file=sys.stderr)
        return False
    return result.wasSuccessful()


def find_node():
    """Prefer the system or CI runtime. A local path can point to a portable Node."""
    node = shutil.which('node')
    if node:
        return node
    config = Path(__file__).with_name('node-path.local')
    if config.is_file():
        path = Path(config.read_text(encoding='utf-8-sig').strip())
        if path.is_absolute() and path.is_file():
            return str(path)
        print('The Node.js path in node-path.local is invalid or outdated.', file=sys.stderr)
    return None


def check_javascript():
    files = sorted(Path('tests').glob('*.test.js'))
    if not files:
        print('No JavaScript tests found in tests/*.test.js.', file=sys.stderr)
        return False
    node = find_node()
    if not node:
        print('Node.js not found. Install Node.js 24 or set its absolute executable path in node-path.local.',
              file=sys.stderr)
        return False
    result = subprocess.run([node, '--test', '--test-reporter=tap', *files],
                            stdout=subprocess.PIPE, encoding='utf-8')
    print(result.stdout, end='')
    # Node normally exits successfully even if a test is marked skip or todo.
    summary = result.stdout.splitlines()
    if '# skipped 0' not in summary or '# todo 0' not in summary or '# tests 0' in summary:
        print('JavaScript checks require tests without skips or TODOs.', file=sys.stderr)
        return False
    return result.returncode == 0


if __name__ == '__main__':
    backend = check_python()
    frontend = check_javascript()
    passed = backend and frontend
    print('All checks passed.' if passed else 'Checks failed. See the errors above.')
    sys.exit(0 if passed else 1)
