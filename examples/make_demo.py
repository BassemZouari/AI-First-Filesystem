"""Create a new, fictional Git workspace for the preview. Never overwrites an existing directory."""
import argparse
import json
import os
import pathlib
import stat
import subprocess
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("directory",type=pathlib.Path);args=parser.parse_args();root=args.directory
    if os.name!="nt" or not root.is_absolute() or ".." in root.parts or root.exists() or not root.parent.is_dir():parser.error("new absolute Windows directory with existing parent required")
    for path in root.parents:
        st=path.lstat()
        if stat.S_ISLNK(st.st_mode) or getattr(st,"st_file_attributes",0)&1024:parser.error("reparse/symlink ancestor")
    root.mkdir();repo=root/"sample";repo.mkdir();template=root/"empty-template";template.mkdir();gitconfig=root/"demo.gitconfig";gitconfig.touch()
    env={k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")};env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=str(gitconfig),GIT_TERMINAL_PROMPT="0")
    def git(*args):return subprocess.check_output(["git","-C",str(repo),*args],env=env,stderr=subprocess.STDOUT,timeout=20).decode("utf-8").strip()
    git("init","--initial-branch=main","--template="+str(template));git("config","user.name","Synthetic Test");git("config","user.email","synthetic@example.invalid");(repo/"README.md").write_text("# Fictional sample workspace\n",encoding="utf-8");git("add","README.md");git("commit","-m","Initial sample");task=root/"task";git("worktree","add","-b","demo-task",str(task),git("rev-parse","HEAD"));docs=root/"docs";docs.mkdir();(docs/"reference").mkdir()
    common=git("rev-parse","--path-format=absolute","--git-common-dir");group={"id":"git.sample","primary_path":str(repo),"common_git_dir":common,"authority":"unverified","worktrees":[{"path":str(p),"role":role,"state":"present","locked":False,"prunable":False} for p,role in ((repo,"primary-registration"),(task,"linked-worktree"))]};data={"schema_version":1,"roots":[{"id":"docs","path":str(docs),"kind":"documents","placement":"candidate"}],"groups":[group],"policies":[{"id":"docs","categories":{"reference":"reference"}}]};(root/"registry.json").write_text(json.dumps(data,indent=2),encoding="utf-8");print(root/"registry.json")

if __name__=="__main__":main()