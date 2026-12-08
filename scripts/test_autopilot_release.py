import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def git(repo, *args):
    env = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0')
    proc = subprocess.run(
        ['git', '-C', str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return proc.stdout.strip()


def write_fake_clis(bin_dir, home, repo_dir, version):
    claude = bin_dir / 'claude'
    claude.write_text(
        f"""#!{sys.executable}
import json, shutil, sys
from pathlib import Path

args = sys.argv[1:]
home = Path({str(home)!r})
repo = Path({str(repo_dir)!r})
version = {version!r}
if args[:3] == ['plugin', 'marketplace', 'update']:
    raise SystemExit(0)
if args[:2] == ['plugin', 'update'] and 'spec-guard@spec-guard-marketplace' in args:
    install_dir = home / '.claude' / 'plugins' / 'cache' / 'spec-guard-marketplace' / 'spec-guard' / version
    if install_dir.exists():
        shutil.rmtree(install_dir)
    shutil.copytree(repo / 'plugins' / 'spec-guard', install_dir)
    reg = home / '.claude' / 'plugins' / 'installed_plugins.json'
    data = json.loads(reg.read_text(encoding='utf-8'))
    data['plugins']['spec-guard@spec-guard-marketplace'][0]['version'] = version
    data['plugins']['spec-guard@spec-guard-marketplace'][0]['installPath'] = str(install_dir)
    reg.write_text(json.dumps(data), encoding='utf-8')
    raise SystemExit(0)
raise SystemExit(f'unexpected claude args: {{args}}')
""",
        encoding='utf-8',
    )
    codex = bin_dir / 'codex'
    codex.write_text(
        f"""#!{sys.executable}
import shutil, sys
from pathlib import Path

args = sys.argv[1:]
home = Path({str(home)!r})
repo = Path({str(repo_dir)!r})
version = {version!r}
if args == ['plugin', 'marketplace', 'upgrade', 'spec-guard-marketplace']:
    raise SystemExit(0)
if args == ['plugin', 'add', 'spec-guard@spec-guard-marketplace']:
    cache_dir = home / '.codex' / 'plugins' / 'cache' / 'spec-guard-marketplace' / 'spec-guard' / version
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    shutil.copytree(repo / 'plugins' / 'spec-guard', cache_dir)
    raise SystemExit(0)
raise SystemExit(f'unexpected codex args: {{args}}')
""",
        encoding='utf-8',
    )
    agy = bin_dir / 'agy'
    agy.write_text(
        f"""#!{sys.executable}
import shutil, sys
from pathlib import Path

args = sys.argv[1:]
home = Path({str(home)!r})
if args == ['plugin', 'uninstall', 'spec-guard']:
    target = home / '.gemini' / 'config' / 'plugins' / 'spec-guard'
    if target.exists():
        shutil.rmtree(target)
    raise SystemExit(0)
if len(args) == 3 and args[:2] == ['plugin', 'install']:
    target = home / '.gemini' / 'config' / 'plugins' / 'spec-guard'
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(Path(args[2]), target)
    raise SystemExit(0)
raise SystemExit(f'unexpected agy args: {{args}}')
""",
        encoding='utf-8',
    )
    for script in (claude, codex, agy):
        script.chmod(script.stat().st_mode | stat.S_IXUSR)


class SpecGuardAutopilotReleaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.repo = self.base / 'spec-guard-plugin'
        shutil.copytree(ROOT / '.claude-plugin', self.repo / '.claude-plugin')
        plugin_dst = self.repo / 'plugins' / 'spec-guard'
        for rel in ('.claude-plugin', '.codex-plugin', '.antigravity-plugin'):
            shutil.copytree(ROOT / 'plugins' / 'spec-guard' / rel, plugin_dst / rel)
        shutil.copy2(ROOT / 'plugins' / 'spec-guard' / 'interface.json', plugin_dst / 'interface.json')
        shutil.copytree(
            ROOT / 'plugins' / 'spec-guard' / 'hooks',
            plugin_dst / 'hooks',
            ignore=shutil.ignore_patterns('__pycache__'),
        )
        shutil.copy2(ROOT / 'CHANGELOG.md', self.repo / 'CHANGELOG.md')
        (self.repo / 'scripts').mkdir(parents=True)
        shutil.copy2(ROOT / 'scripts' / 'autopilot_release.py', self.repo / 'scripts' / 'autopilot_release.py')
        shutil.copy2(ROOT / 'scripts' / 'release-package.py', self.repo / 'scripts' / 'release-package.py')

        git(self.repo, 'init', '-b', 'main')
        git(self.repo, 'config', 'user.name', 'Example User')
        git(self.repo, 'config', 'user.email', 'example@example.invalid')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-m', 'init')
        self.sha = git(self.repo, 'rev-parse', 'HEAD')
        self.version = json.loads(
            (ROOT / 'plugins' / 'spec-guard' / '.claude-plugin' / 'plugin.json').read_text(encoding='utf-8')
        )['version']

        self.home = self.base / 'home'
        self.bin_dir = self.base / 'bin'
        self.record_dir = self.base / 'records'
        self.bin_dir.mkdir(parents=True)
        (self.home / '.claude' / 'plugins').mkdir(parents=True)
        (self.home / '.codex').mkdir(parents=True)
        (self.home / '.gemini' / 'config' / 'plugins').mkdir(parents=True)

        (self.home / '.claude' / 'plugins' / 'installed_plugins.json').write_text(
            json.dumps({
                'plugins': {
                    'spec-guard@spec-guard-marketplace': [
                        {'scope': 'user', 'version': '0.0.1', 'installPath': '/Users/example/old'}
                    ]
                }
            }),
            encoding='utf-8',
        )
        write_fake_clis(self.bin_dir, self.home, self.repo, self.version)

    def run_cmd(self, subcmd, *, extra_env=None):
        env = dict(
            os.environ,
            AUTOPILOT_RELEASE_VERSION=self.version,
            AUTOPILOT_RELEASE_TARGET=self.sha,
            SPEC_GUARD_RELEASE_HOME=str(self.home),
            SPEC_GUARD_RELEASE_RECORD_DIR=str(self.record_dir),
            PATH=f'{self.bin_dir}:{os.environ.get("PATH", "")}',
        )
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, '-B', str(self.repo / 'scripts' / 'autopilot_release.py'), subcmd],
            cwd=str(self.repo),
            env=env,
            capture_output=True,
            text=True,
        )

    def test_prepare_validates_changelog_and_release_package(self):
        ok = self.run_cmd('prepare')
        self.assertEqual(ok.returncode, 0, ok.stderr)
        payload = json.loads(ok.stdout)
        self.assertEqual(payload['version'], self.version)
        self.assertEqual(payload['tag'], f'v{self.version}')
        self.assertTrue(payload['packageValidated'])

        missing = self.run_cmd('prepare', extra_env={'AUTOPILOT_RELEASE_VERSION': '9.9.9'})
        self.assertEqual(missing.returncode, 1)

    def test_tag_creates_annotated_tag_on_target(self):
        proc = self.run_cmd('tag')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        tag = f'v{self.version}'
        self.assertEqual(git(self.repo, 'cat-file', '-t', f'refs/tags/{tag}'), 'tag')
        self.assertEqual(git(self.repo, 'rev-parse', '--verify', f'refs/tags/{tag}^{{commit}}'), self.sha)

    def test_install_verify_and_record_with_git_codex_marketplace(self):
        (self.home / '.codex' / 'config.toml').write_text(
            '[marketplaces.spec-guard-marketplace]\n'
            'source_type = "git"\n'
            'source = "https://github.com/haigeerlab/spec-guard-plugin.git"\n'
            'ref = "v0.0.1"\n',
            encoding='utf-8',
        )
        for cmd in ('install', 'verify', 'record'):
            proc = self.run_cmd(cmd)
            self.assertEqual(proc.returncode, 0, f'{cmd} failed: {proc.stderr}\n{proc.stdout}')

        toml = (self.home / '.codex' / 'config.toml').read_text(encoding='utf-8')
        self.assertIn(f'ref = "v{self.version}"', toml)
        record = json.loads((self.record_dir / f'v{self.version}.json').read_text(encoding='utf-8'))
        self.assertEqual(record['version'], self.version)
        self.assertEqual(set(record['hosts']), {'claude', 'codex', 'agy'})
        self.assertTrue(all(host['selftest'] is True for host in record['hosts'].values()))

    def test_install_and_verify_support_local_marketplaces(self):
        (self.home / '.claude' / 'plugins' / 'known_marketplaces.json').write_text(
            json.dumps({
                'spec-guard-marketplace': {
                    'source': {'source': 'directory', 'path': str(self.repo)},
                }
            }),
            encoding='utf-8',
        )
        (self.home / '.codex' / 'config.toml').write_text(
            '[marketplaces.spec-guard-marketplace]\n'
            'source_type = "local"\n'
            f'source = "{self.repo}"\n',
            encoding='utf-8',
        )
        for cmd in ('install', 'verify', 'record'):
            proc = self.run_cmd(cmd)
            self.assertEqual(proc.returncode, 0, f'{cmd} failed: {proc.stderr}\n{proc.stdout}')
        record = json.loads((self.record_dir / f'v{self.version}.json').read_text(encoding='utf-8'))
        self.assertEqual(record['hosts']['codex']['sourceType'], 'local')


if __name__ == '__main__':
    unittest.main()
