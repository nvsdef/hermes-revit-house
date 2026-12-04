import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from install import deploy
class InstallTest(unittest.TestCase):
    def test_sandbox_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'extensions'; profile=Path(tmp)/'profile';profile.mkdir()
            deploy(root,profile);deploy(root,profile)
            for p in [root/'HouseRevitBridge.extension/house_customize.py',root/'revit-mcp-python.extension/revit_mcp/session.py',profile/'skills/devops/two-bedroom-house-revit/scripts/trees_revit.py',profile/'skills/devops/revit-mcp-pyrevit/SKILL.md']:self.assertTrue(p.is_file())
            f=root/'HouseRevitBridge.extension/startup.py';f.write_text('custom')
            with self.assertRaises(SystemExit):deploy(root,profile)
            self.assertEqual(f.read_text(),'custom')
