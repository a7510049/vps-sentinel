import importlib.util, json, shutil, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('guard',ROOT/'tools/check_motion.py')
guard=importlib.util.module_from_spec(spec); spec.loader.exec_module(guard)
class GuardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        shutil.copytree(ROOT/'design-system', self.root/'design-system')
        (self.root/'tools').mkdir(); shutil.copy(ROOT/'tools/check_motion.py', self.root/'tools/check_motion.py')
        (self.root/'tests').mkdir(); shutil.copy(ROOT/'tests/test_motion_guard.py', self.root/'tests/test_motion_guard.py')
        self.lock=json.loads((self.root/'design-system/motion.lock.json').read_text())
        for rel in self.lock:
            target=self.root/rel
            if not target.exists():
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy(ROOT/rel,target)
    def findings(self, body, name='app.css'):
        (self.root/name).write_text(body); return guard.scan(self.root,self.lock)
    def test_clean(self): self.assertEqual(self.findings('.btn { color: red; }'),[])
    def test_approved_usage(self): self.assertEqual(self.findings('<button class="sm-feedback">OK</button>','app.html'),[])
    def test_raw_css(self): self.assertTrue(self.findings('.a { transition: all 300ms; }'))
    def test_keyframes(self): self.assertTrue(self.findings('@keyframes wobble { to { opacity: 0; } }'))
    def test_js(self): self.assertTrue(self.findings('el.animate([], 300);','app.ts'))
    def test_tailwind(self): self.assertTrue(self.findings('<div class="animate-bounce duration-300"></div>','app.html'))
    def test_lock(self):
        (self.root/'design-system/motion.tokens.css').write_text(':root {}')
        self.assertTrue(guard.scan(self.root,self.lock))
    def test_skill_lock(self):
        (self.root/'.claude/skills/sentinel-motion/SKILL.md').write_text('changed')
        self.assertTrue(any('SKILL.md' in x for x in guard.scan(self.root,self.lock)))
if __name__=='__main__': unittest.main()
