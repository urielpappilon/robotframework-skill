import subprocess, sys, tempfile, textwrap, unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("validate_tags.py")

def run(robot_text):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "s.robot"
        f.write_text(textwrap.dedent(robot_text))
        r = subprocess.run([sys.executable, str(SCRIPT), str(f)],
                           capture_output=True, text=True)
        return r.returncode, r.stderr

class CoPresence(unittest.TestCase):
    def test_flaky_and_expected_fail_conflict(self):
        code, err = run('''
            *** Test Cases ***
            Known Bug
                [Tags]    id:1    state:active    expected:fail    flaky:true    defect:x    owner:y
                No Operation
        ''')
        self.assertEqual(code, 1)
        self.assertIn("expected:fail", err)
        self.assertIn("flaky:true", err)

    def test_expected_fail_alone_is_clean(self):
        code, err = run('''
            *** Test Cases ***
            Known Bug
                [Tags]    id:1    state:active    expected:fail    defect:x    owner:y
                No Operation
        ''')
        self.assertEqual(code, 0)

if __name__ == "__main__":
    unittest.main()
