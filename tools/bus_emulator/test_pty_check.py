import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pty_check


class PortOverrideTest(unittest.TestCase):
    def run_main(self, *passthrough):
        argv = ["pty_check.py", "--bin", "color_sort", "--", *passthrough]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(pty_check.pty, "openpty") as openpty, \
                mock.patch.object(pty_check.subprocess, "Popen") as popen, \
                mock.patch.object(pty_check, "run", return_value=(0, "", "", [], None)) as run, \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as stderr:
            try:
                code = pty_check.main()
            except SystemExit as exc:
                code = exc.code
        return code, stderr.getvalue(), openpty, popen, run

    def test_port_override_is_rejected_before_any_launch(self):
        for option in ("--p", "--po", "--por", "--port"):
            for passthrough in ([option], [option, "/dev/ttyUSB0"],
                                [f"{option}=/dev/ttyUSB0"], [f"{option}="],
                                ["--cycles", "1", option, "/dev/ttyUSB0"]):
                with self.subTest(passthrough=passthrough):
                    code, stderr, openpty, popen, run = self.run_main(*passthrough)
                    self.assertEqual(code, 2)
                    self.assertIn("--port is set by the checker", stderr)
                    run.assert_not_called()
                    openpty.assert_not_called()
                    popen.assert_not_called()

    def test_other_passthrough_still_reaches_run(self):
        with mock.patch.object(pty_check, "run",
                               return_value=(0, "", "", [], None)) as run, \
                mock.patch.object(sys, "argv",
                                  ["pty_check.py", "--bin", "color_sort", "--",
                                   "--cycles", "1"]), \
                contextlib.redirect_stdout(io.StringIO()):
            pty_check.main()
        self.assertEqual(run.call_args.args[1], ["--cycles", "1"])


if __name__ == "__main__":
    unittest.main()
