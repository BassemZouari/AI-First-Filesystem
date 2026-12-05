import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch

P=pathlib.Path(__file__).parent
spec=importlib.util.spec_from_file_location("workspace_discovery",P.parent/"src"/"workspace_discovery.py")
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)

class Routing(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=P)
        self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)
        (self.root/"docs").mkdir()
        self.roots=[dict(id="fixture",path=str(self.root),placement="candidate",kind="fixture")]
        self.policies=[dict(id="fixture",categories={"document":"docs"})]
    def route(self,filename="hello.pdf",category="document"):
        return w.route(self.roots,self.policies,"fixture",category,filename)
    def test_preview(self):
        self.assertEqual(self.route()["destination"],str(self.root/"docs"/"hello.pdf"))
        self.assertFalse(self.route()["authorized"])
        self.assertFalse((self.root/"docs"/"hello.pdf").exists())
    def test_collision(self):
        (self.root/"docs"/"hello.pdf").write_text("original")
        with self.assertRaises(w.Refusal):self.route()
        self.assertEqual((self.root/"docs"/"hello.pdf").read_text(),"original")
    def test_nested_non_candidate_root(self):
        self.roots.append(dict(id="protected",path=str(self.root/"docs"),placement="protected",kind="private"))
        with self.assertRaises(w.Refusal):self.route()
    def test_protected_ancestor_root(self):
        self.roots.append(dict(id="protected",path=str(self.root.parent),placement="restricted",kind="private"))
        with self.assertRaises(w.Refusal):self.route()
    def test_registered_checkout_route_refused(self):
        groups = [dict(id="git.fixture", common_git_dir=str(self.root / "meta"), worktrees=[dict(path=str(self.root / "docs"), role="linked-worktree")])]
        with self.assertRaises(w.Refusal):
            w.route(self.roots,self.policies,"fixture","document","hello.pdf",groups=groups)
    def test_git_metadata_route_refused(self):
        (self.root / "docs" / ".git").mkdir()
        self.policies[0]["categories"]["document"] = "docs/.GIT"
        with self.assertRaises(w.Refusal):self.route()
    def test_describe_git_metadata(self):
        groups = [dict(id="git.fixture", common_git_dir=str(self.root / "meta"), worktrees=[dict(path=str(self.root / "docs"), role="linked-worktree")])]
        for path in (self.root/"docs"/".git"/"config", self.root/"meta"/"config"):
            match = w.describe(self.roots,groups,str(path))["matches"][0]
            self.assertEqual(match["kind"],"git-metadata")
            self.assertEqual(match["placement"],"protected")
    def test_unknown_category(self):
        with self.assertRaises(w.Refusal):self.route(category="unknown")
    def test_bad_names(self):
        for name in ("..","../x","a/b","a\\b","C:\\x","a:stream","CON","NUL.txt","COM1","LPT².doc","x.","x ","x?","\\x",""):
            with self.subTest(name=name),self.assertRaises(w.Refusal):self.route(name)
    def test_missing_parent(self):
        self.policies[0]["categories"]["document"]="missing"
        with self.assertRaises(w.Refusal):self.route()
    def test_protected(self):
        self.roots[0]["placement"]="protected"
        with self.assertRaises(w.Refusal):self.route()
    def test_ambiguous(self):
        self.roots.append(dict(self.roots[0]))
        with self.assertRaises(w.Refusal):self.route()
    def test_policy_escape(self):
        self.policies[0]["categories"]["document"]="..\\elsewhere"
        with self.assertRaises(w.Refusal):self.route()
    def test_reparse_guard(self):
        original=pathlib.Path.lstat
        target=self.root/"docs"
        def mock(path):
            if path==target:
                class Meta: st_file_attributes=0x400; st_mode=0
                return Meta()
            return original(path)
        with patch.object(pathlib.Path,"lstat",mock),self.assertRaises(w.Refusal):self.route()
    def test_resolve(self):
        self.assertEqual(w.resolve(self.roots,[],"FIXTURE")["path"],str(self.root))
    def test_stale(self):
        self.roots[0]["path"]=str(self.root/"not-present")
        with self.assertRaises(w.Refusal):w.resolve(self.roots,[],"fixture")
    def test_unknown_identity(self):
        with self.assertRaises(w.Refusal):w.resolve(self.roots,[],"wrong")
    def test_longest_match(self):
        groups=[dict(id="git.fixture",worktrees=[dict(path=str(self.root/"docs"),role="linked-worktree")])]
        result=w.describe(self.roots,groups,str(self.root/"docs"/"x"))
        self.assertEqual(result["matches"][0]["id"],"git.fixture")
        self.assertFalse(result["authorized"])
    def test_path_boundary(self):
        self.assertFalse(w.within("C:\\Example2\\x","C:\\Example"))
    def test_relative_describe(self):
        with self.assertRaises(w.Refusal):w.describe(self.roots,[],"relative\\x")

if __name__=="__main__":unittest.main(verbosity=2)
