"""The Innioasis Y1's S90y1-reborn: the Y2's session daemon keeps Reborn in front, as on the Y2. The power daemon
takes a shutdown acknowledgement only from the program that daemon recorded, and stops it with S90y2-session, so both
scripts name one pid file."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
S90 = ROOT / 'initramfs/y1-reborn/etc/init.d/S90y1-reborn'
Y2 = ROOT / 'buildroot/package/y2-session/S90y2-session'


def daemon_lines(script):
    """The script's start-stop-daemon commands, without redirections."""
    return [line.split('2>')[0].strip() for line in script.read_text().splitlines()
            if line.strip().startswith('start-stop-daemon')]


def run(action, schema='1'):
    """S90y1-reborn on a root with a mounted Y2DATA; what it called and its result."""
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name in ('bin', 'proc', 'data', 'run'):
            (base / name).mkdir()
        (base / 'proc/mounts').write_text(f'/dev/mmcblk0p7 {base}/data ext4 rw 0 0\n')
        (base / 'data/.y2data-schema').write_text(schema + '\n')
        tap = base / 'sys/bus/platform/drivers/mtk-pmic-keys/keys/tap_power_ms'
        tap.parent.mkdir(parents=True)
        tap.write_text('0\n')
        for name in ('start-stop-daemon', 'amixer', 'mount', 'killall'):
            stub = base / 'bin' / name
            stub.write_text(f'#!/bin/sh\necho "{name} $*" >> {base}/calls\n[ {name} != mount ]\n')
            stub.chmod(0o755)
        text = S90.read_text()
        for path in ('/run/', '/proc/', '/data/', '/data ', '/sys/'):
            text = text.replace(path, str(base) + path)
        result = subprocess.run(['sh', '-c', text, S90.name, action], capture_output=True, text=True,
                                env={'PATH': f'{base}/bin:/usr/bin:/bin'})
        calls = (base / 'calls').read_text().replace(str(base), '') if (base / 'calls').exists() else ''
        return result, calls.splitlines(), tap.read_text()


class Y1Session(unittest.TestCase):
    def test_start_and_stop_are_the_y2s(self):
        self.assertEqual(len(daemon_lines(Y2)), 2)
        self.assertEqual(daemon_lines(S90), daemon_lines(Y2))

    def test_start_prepares_the_y1_then_starts_the_session(self):
        result, calls, tap = run('start')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(calls, ['amixer -q -c Y2Audio sset Speaker off', daemon_lines(Y2)[0]])
        self.assertEqual(tap, '1000\n')

    def test_without_data_nothing_starts(self):
        result, calls, _ = run('start', schema='2')
        self.assertEqual(result.returncode, 1)
        self.assertFalse([call for call in calls if call.startswith('start-stop-daemon')])

    def test_stop_ends_the_session(self):
        result, calls, _ = run('stop')
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(calls, [daemon_lines(Y2)[1]])


if __name__ == '__main__':
    unittest.main()
