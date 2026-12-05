import copy
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipapp

SRC=pathlib.Path(__file__).resolve().parents[1]/"src"
sys.path.insert(0,str(SRC))
import cli

class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.group={"id":"git.sample","primary_path":"C:/Example/repo","common_git_dir":"C:/Example/repo/.git","worktrees":[{"path":"C:/Example/repo","role":"primary-registration","state":"present","locked":False,"prunable":False}]}
        self.data={"schema_version":1,"roots":[{"id":"docs","path":"C:/Example/docs","kind":"documents","placement":"candidate"}],"groups":[self.group],"policies":[{"id":"docs","categories":{"reference":"reference"}}]}
    def test_valid(self): self.assertEqual(len(cli.validate_config(self.data)[1]),1)
    def test_schema(self):
        for val in (True,2,"1",None):
            with self.subTest(val=val),self.assertRaises(ValueError):cli.validate_config(dict(self.data,schema_version=val))
    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):json.loads('{"schema_version":1,"schema_version":1}',object_pairs_hook=cli.no_duplicate_keys)
    def test_bad_path(self):
        for val in ("relative","C:relative","\\\\server\\share","C:/x/../y","C:/a:stream","C:/CON","C:/x.",None):
            with self.subTest(val=val),self.assertRaises(ValueError):cli.local_path(val)
    def test_identity_collision(self):
        self.data["roots"][0]["id"]="git.sample"
        with self.assertRaises(ValueError):cli.validate_config(self.data)
    def test_owner_collision(self):
        g=copy.deepcopy(self.group);g["id"]="git.other";self.data["groups"].append(g)
        with self.assertRaises(ValueError):cli.validate_config(self.data)
    def test_role_mismatch(self):
        self.group["worktrees"][0]["role"]="linked-worktree"
        with self.assertRaises(ValueError):cli.validate_config(self.data)
    def test_bad_flags(self):
        self.group["worktrees"][0]["locked"]="false"
        with self.assertRaises(ValueError):cli.validate_config(self.data)
    def test_policy_escape(self):
        self.data["policies"][0]["categories"]["reference"]="../escape"
        with self.assertRaises(ValueError):cli.validate_config(self.data)
    def test_required_collections(self):
        for name in ("roots", "groups", "policies"):
            data=copy.deepcopy(self.data);del data[name]
            with self.subTest(name=name),self.assertRaises(ValueError):cli.validate_config(data)
    def test_unknown_fields(self):
        data=copy.deepcopy(self.data);data["roots"][0]["unexpected"]="not part of schema"
        with self.assertRaises(ValueError):cli.validate_config(data)
    def test_empty_registry(self):
        with self.assertRaises(ValueError):cli.validate_config(dict(schema_version=1,roots=[],groups=[],policies=[]))
    def test_root_alias(self):
        root=copy.deepcopy(self.data["roots"][0]);root.update(id="alias",path="c:/example/DOCS/");self.data["roots"].append(root)
        with self.assertRaises(ValueError):cli.validate_config(self.data)
    def test_bare_unsupported(self):
        with self.assertRaises(ValueError):cli.native_rows("worktree C:/Example/bare.git\0bare\0\0")
    def test_deep_json_refused(self):
        import contextlib, io
        with tempfile.TemporaryDirectory() as td:
            path=pathlib.Path(td)/"deep.json";path.write_text("["*2000+"]"*2000,encoding="utf-8")
            output=io.StringIO()
            with contextlib.redirect_stdout(output):code=cli.main(["--config",str(path),"audit"])
            self.assertEqual(code,2);self.assertEqual(json.loads(output.getvalue())["status"],"refused")
    def test_native_rows(self):
        rows=cli.native_rows("worktree C:/Example/repo\0HEAD 123\0branch refs/heads/main\0\0worktree C:/Example/task\0locked reason\0\0")
        self.assertEqual(len(rows),2);self.assertTrue(rows[1]["locked"])
    def test_native_malformed(self):
        for raw in ("", "worktree C:/a\0", "worktree C:/a\0\0worktree c:/A\0\0"):
            with self.subTest(raw=raw),self.assertRaises(ValueError):cli.native_rows(raw)

class PackagedIntegration(unittest.TestCase):
    def test_real_git_lifecycle(self):
        with tempfile.TemporaryDirectory() as td:
            # Hosted runners expose TEMP through 8.3 short names; 8.3 aliases are outside the supported path forms.
            root=pathlib.Path(os.path.realpath(td));repo=root/"sample";repo.mkdir();app=root/"workspace.pyz";zipapp.create_archive(SRC,app,compressed=True)
            env=dict(__import__("os").environ);env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=str(root/"empty.gitconfig"),GIT_TERMINAL_PROMPT="0",GIT_OPTIONAL_LOCKS="0");(root/"empty.gitconfig").touch()
            def git(*args,cwd=repo):return subprocess.check_output(["git","-C",str(cwd),*args],env=env,stderr=subprocess.STDOUT,timeout=20).decode("utf-8").strip()
            def cmd(*args,code=0):
                r=subprocess.run([sys.executable,"-I","-B",str(app),*map(str,args)],capture_output=True,timeout=45)
                self.assertEqual(r.returncode,code,r.stderr.decode(errors="replace")+r.stdout.decode(errors="replace"));return json.loads(r.stdout)
            git("init","--initial-branch=main");git("config","user.name","Synthetic Test");git("config","user.email","synthetic@example.invalid");(repo/"README.md").write_text("fixture",encoding="utf-8");git("add","README.md");git("commit","-m","Initial")
            head=git("rev-parse","HEAD");task=root/"task";git("worktree","add","-b","task",str(task),head);(task/"STATUS.md").write_text("untracked",encoding="utf-8");docs=root/"docs";docs.mkdir();(docs/"reference").mkdir()
            group=cmd("inspect","git.sample",task)["group"];self.assertEqual(len(group["worktrees"]),2)
            config=root/"registry.json";config.write_text(json.dumps({"schema_version":1,"groups":[group],"roots":[{"id":"docs","path":str(docs),"kind":"documents","placement":"candidate"}],"policies":[{"id":"docs","categories":{"reference":"reference"}}]}),encoding="utf-8");before=config.read_bytes();c=("--config",config)
            self.assertEqual(cmd(*c,"projects")[0]["id"],"git.sample");self.assertEqual(cmd(*c,"resolve","git.sample")["status"],"candidate-discovery-only")
            context=cmd(*c,"context","git.sample","--checkout",task);self.assertEqual(context["head"],head);self.assertEqual(context["entry_points"],["README.md"]);self.assertFalse(context["authorized"]);self.assertEqual(context["branch"],"task")
            self.assertEqual(cmd(*c,"describe",task/"README.md")["matches"][0]["id"],"git.sample")
            self.assertEqual(cmd(*c,"route","docs","reference","demo.pdf")["status"],"preview-only");self.assertFalse((docs/"reference"/"demo.pdf").exists())
            self.assertEqual(cmd(*c,"audit")["status"],"no_new_drift_observed");git("worktree","lock","--reason","synthetic",str(task));self.assertEqual(cmd(*c,"context","git.sample","--checkout",task,code=2)["status"],"refused");self.assertEqual(cmd(*c,"audit",code=1)["findings"][0]["code"],"registration_flags_changed");git("worktree","unlock",str(task));extra=root/"extra";git("worktree","add","-b","extra",str(extra),head);self.assertIn("native_registration_missing_from_catalog",[x["code"] for x in cmd(*c,"audit",code=1)["findings"]]);self.assertEqual(config.read_bytes(),before);self.assertEqual(git("rev-parse","HEAD"),head);self.assertEqual((task/"STATUS.md").read_text(),"untracked")
            held=root/"held-task";task.rename(held);task.mkdir();(task/"sentinel.txt").write_text("replacement",encoding="utf8")
            drift=cmd(*c,"audit",code=2);self.assertEqual(drift["status"],"incomplete");self.assertIn("checkout_identity_unverified",[x["code"] for x in drift["errors"]]);self.assertEqual((held/"STATUS.md").read_text(),"untracked");self.assertEqual((task/"sentinel.txt").read_text(),"replacement")
            self.assertEqual(cmd("inspect","git.sample",repo,code=2)["status"],"refused")
            git("init","--initial-branch=main",cwd=task)
            drift=cmd(*c,"audit",code=2);self.assertIn("checkout_identity_unverified",[x["code"] for x in drift["errors"]]);self.assertEqual(config.read_bytes(),before);self.assertEqual(cmd("inspect","git.sample",repo,code=2)["status"],"refused")

    def test_short_name_alias_refused(self):
        with tempfile.TemporaryDirectory() as td:
            repo=pathlib.Path(os.path.realpath(td))/"LongCheckoutDirectoryName";repo.mkdir()
            env=dict(os.environ);env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,GIT_TERMINAL_PROMPT="0")
            subprocess.check_output(["git","-C",str(repo),"init","--initial-branch=main"],env=env,stderr=subprocess.STDOUT,timeout=20)
            buffer=ctypes.create_unicode_buffer(1024)
            if not ctypes.windll.kernel32.GetShortPathNameW(str(repo),buffer,len(buffer)) or buffer.value==str(repo):
                self.skipTest("8.3 short names unavailable on this volume")
            r=subprocess.run([sys.executable,"-B",str(SRC/"__main__.py"),"inspect","git.sample",str(repo)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stdout)
            r=subprocess.run([sys.executable,"-B",str(SRC/"__main__.py"),"inspect","git.sample",buffer.value],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,2,r.stdout);self.assertEqual(json.loads(r.stdout)["status"],"refused")


if __name__=="__main__":unittest.main(verbosity=2)