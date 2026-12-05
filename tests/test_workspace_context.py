import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch

P=pathlib.Path(__file__).parent
spec=importlib.util.spec_from_file_location('workspace_discovery',P.parent/'src'/'workspace_discovery.py')
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)

class Context(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=P);self.addCleanup(temp.cleanup)
        self.root=pathlib.Path(temp.name);self.common=self.root/'.git';self.common.mkdir()
        (self.root/'README.md').write_text('fixture only');(self.root/'STATUS.md').write_text('untracked')
        self.head='a'*40;self.branch='main';self.calls=[]
        self.row=dict(path=str(self.root),role='primary-registration',state='present',locked=False,prunable=False)
        self.group=dict(id='git.fixture',primary_path=str(self.root),common_git_dir=str(self.common),authority='unverified',worktrees=[self.row])
        self.entries='100644 '+self.head+' 0\tREADME.md\0'
    def git(self, root, *args):
        self.assertEqual(root,self.root);self.calls.append(args)
        if args[-1]=='--git-common-dir':return str(self.common)+'\n'
        if args[-1]=='--show-toplevel':return str(self.root)+'\n'
        if args==('rev-parse','HEAD'):return self.head+'\n'
        if args==('branch','--show-current'):return self.branch+'\n'
        if args[:2]==('worktree','list'):
            return 'worktree '+str(self.root)+'\0HEAD '+self.head+'\0'+('branch refs/heads/'+self.branch if self.branch else 'detached')+'\0\0'
        if args[:2]==('ls-files','--stage'):return self.entries
        self.fail('unexpected command')
    def context(self, **kw):return w.project_context([self.group],'git.fixture',git_fn=self.git,**kw)
    def test_metadata_only(self):
        result=self.context();self.assertEqual(result['entry_points'],['README.md']);self.assertEqual(result['head'],self.head);self.assertEqual(result['branch'],'main');self.assertFalse(result['authorized']);self.assertEqual(len(self.calls),6)
    def test_exact_identity(self):
        with self.assertRaises(w.Refusal):w.project_context([self.group],'fixture',git_fn=self.git)
    def test_ambiguous(self):
        with self.assertRaises(w.Refusal):w.project_context([self.group,self.group],'git.fixture',git_fn=self.git)
    def test_uncataloged_checkout(self):
        with self.assertRaises(w.Refusal):self.context(checkout=str(self.root/'other'))
    def test_relative_checkout(self):
        with self.assertRaises(w.Refusal):self.context(checkout='other')
    def test_explicit_checkout(self):self.assertEqual(self.context(checkout=str(self.root))['checkout'],str(self.root))
    def test_locked(self):
        self.row['locked']=True
        with self.assertRaises(w.Refusal):self.context()
        self.assertEqual(self.calls,[])
    def test_missing(self):
        self.row['path']=self.group['primary_path']=str(self.root/'missing')
        with self.assertRaises(w.Refusal):self.context()
    def test_wrong_owner(self):
        other=self.root/'different';other.mkdir();self.group['common_git_dir']=str(other)
        with self.assertRaises(w.Refusal):self.context()
    def test_detached(self):self.branch='';self.assertIsNone(self.context()['branch'])
    def test_invalid_head(self):
        self.head='not-a-hash'
        with self.assertRaises(w.Refusal):self.context()
    def test_unmerged_and_symlink_not_returned(self):
        self.entries='120000 '+self.head+' 0\tREADME.md\0'+'100644 '+self.head+' 2\tSTATUS.md\0'
        self.assertEqual(self.context()['entry_points'],[])
    def test_directory_entry_point_is_not_a_file(self):
        self.entries += '100644 '+self.head+' 0\tMakefile/child.txt\0'
        self.assertEqual(self.context()['entry_points'], ['README.md'])
    def test_metadata_command_disables_monitor_and_implicit_search(self):
        from types import SimpleNamespace
        executable = str(self.root / 'trusted' / 'git.exe')
        with patch.object(w, 'git_executable', return_value=executable), patch.object(w.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout=b'')) as run:
            w.git_metadata(self.root, 'ls-files', '--stage', '-z')
        args = run.call_args.args[0]
        self.assertEqual(args[:5], [executable, '-c', 'core.fsmonitor=false', '-c', 'core.untrackedCache=false'])
        self.assertEqual(run.call_args.kwargs['env']['GIT_LITERAL_PATHSPECS'], '1')
    def test_git_executable_ignores_relative_and_current_directory(self):
        import os
        trusted = self.root / 'trusted'; trusted.mkdir()
        (trusted / 'git.exe').touch()
        with patch.object(w.Path, 'cwd', return_value=self.root), patch.dict(w.os.environ, {'PATH':os.pathsep.join(['.', str(self.root), str(trusted)])}):
            self.assertEqual(w.git_executable(), str(trusted / 'git.exe'))
    def test_missing_tracked_file(self):
        (self.root/'README.md').unlink();self.assertEqual(self.context()['entry_points'],[])
    def test_unexpected_index_path(self):
        self.entries='100644 '+self.head+' 0\t../secret\0'
        with self.assertRaises(w.Refusal):self.context()
    def test_reparse_pointer(self):
        original=pathlib.Path.lstat;target=self.root/'.git'
        def mock(path):
            if path==target:
                class Meta:st_file_attributes=0x400;st_mode=0
                return Meta()
            return original(path)
        with patch.object(pathlib.Path,'lstat',mock),self.assertRaises(w.Refusal):self.context()
    def test_reparse_document(self):
        original=pathlib.Path.lstat;target=self.root/'README.md'
        def mock(path):
            if path==target:
                class Meta:st_file_attributes=0x400;st_mode=0
                return Meta()
            return original(path)
        with patch.object(pathlib.Path,'lstat',mock),self.assertRaises(w.Refusal):self.context()
    def test_stale_registration(self):
        real=self.git
        def changed(root,*args):
            result=real(root,*args)
            if args[:2]==('worktree','list'):return result.replace('HEAD '+self.head,'HEAD '+'b'*40)
            return result
        with self.assertRaises(w.Refusal):w.project_context([self.group],'git.fixture',git_fn=changed)
    def test_live_held_registration(self):
        real=self.git
        def changed(root,*args):
            result=real(root,*args)
            if args[:2]==('worktree','list'):return result.replace('\0\0','\0locked reason\0\0')
            return result
        with self.assertRaises(w.Refusal):w.project_context([self.group],'git.fixture',git_fn=changed)

if __name__=='__main__':unittest.main(verbosity=2)
