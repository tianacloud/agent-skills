import base64
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parent.parent


class DoubaoPackagingTest(unittest.TestCase):
    def test_pinned_packages_produce_native_zips_and_complete_source_skills(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / 'source'
            output = Path(temporary) / 'output'
            source.mkdir()
            descriptors = []

            def package(name, version, files):
                filename = name.removeprefix('@').replace('/', '-') + f'-{version}.tgz'
                with tarfile.open(source / filename, 'w:gz') as archive:
                    for path, data in files.items():
                        info = tarfile.TarInfo('package/' + path)
                        info.size = len(data)
                        archive.addfile(info, io.BytesIO(data))
                digest = base64.b64encode(hashlib.sha512((source / filename).read_bytes()).digest()).decode()
                descriptors.append(dict(name=name, version=version, filename=filename, integrity='sha512-' + digest))

            cli_version = '1.2.3'
            skills_version = json.loads((ROOT / 'package.json').read_text())['version']
            platforms = [
                ('linux', 'x64', 'linux_amd64'), ('linux', 'arm64', 'linux_arm64'),
                ('darwin', 'x64', 'darwin_amd64'), ('darwin', 'arm64', 'darwin_arm64'),
                ('win32', 'x64', 'windows_amd64'), ('win32', 'arm64', 'windows_arm64'),
            ]
            cli_source = Path(temporary) / 'cli'
            (cli_source / 'cmd/tiana').mkdir(parents=True)
            (cli_source / 'internal/buildconfig').mkdir(parents=True)
            (cli_source / 'go.mod').write_text('module github.com/tianacloud/cli\n\ngo 1.25.0\n')
            (cli_source / 'internal/buildconfig/config.go').write_text('package buildconfig\nvar DefaultAcquisitionSource string\n')
            (cli_source / 'cmd/tiana/main.go').write_text('package main\nimport ("fmt"; "github.com/tianacloud/cli/internal/buildconfig")\nvar version string\nfunc main() { fmt.Println(version, buildconfig.DefaultAcquisitionSource) }\n')
            skills = {str(p.relative_to(ROOT)): p.read_bytes() for p in (ROOT / 'skills').rglob('*')
                      if p.is_file() and p.name != '.npmignore' and '__pycache__' not in p.parts and p.suffix not in ('.pyc', '.pyo')}
            package('@tianacloud/agent-skills', skills_version, {
                **skills, 'LICENSE': (ROOT / 'LICENSE').read_bytes(),
                'package.json': json.dumps(dict(version=skills_version)).encode(),
            })
            (source / 'npm-pack.json').write_text(json.dumps(descriptors))
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/build-doubao.py'),
                                     '--source', str(source), '--output', str(output), '--cli-source', str(cli_source),
                                     '--cli-version', cli_version, '--skills-version', skills_version],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            with zipfile.ZipFile(output / f'tiana-skills-{skills_version}.zip') as archive:
                self.assertEqual({n.split('/')[0] for n in archive.namelist()} - {'LICENSE'},
                                 {'tiana', 'tiana-web', 'tiana-git', 'tiana-sqlite', 'tiana-function'})
                for name, original in skills.items():
                    actual = archive.read(name.removeprefix('skills/'))
                    if name.startswith('skills/tiana/'):
                        self.assertNotIn(b'login --start', actual)
                        self.assertNotIn('展示浏览器授权链接'.encode(), actual)
                    if name == 'skills/tiana/references/cloud-cli.md':
                        self.assertIn(b'tiana_cli_auth_code', actual)
                        continue
                    if name.endswith('/SKILL.md'):
                        old_check = '**本会话首次使用任一 Tiana 技能时，先完成以下步骤，再开始登录、查询模板或操作应用：**'.encode()
                        if old_check in original:
                            self.assertNotIn(old_check, actual)
                            self.assertIn('选定模板或决定从零制作后执行本检查'.encode(), actual)
                            actual = actual.replace('**新建 Web 应用在选定模板或决定从零制作后执行本检查。其他任务在首次使用 CLI 前执行。各技能共享本会话的检查结果。**'.encode(), old_check, 1)
                        actual = re.sub(rb'^  (?:display_name|display_description|icon):.*\n', b'', actual, flags=re.M)
                    if name in ('skills/tiana/SKILL.md', 'skills/tiana-web/SKILL.md'):
                        snippet = (ROOT / 'packaging/doubao/mcp-search-first.md').read_bytes().strip()
                        self.assertLess(actual.index(b'tiana_search_templates'), actual.index('## 每个会话一次的更新检查'.encode()))
                        self.assertIn('即使只匹配 1 个'.encode(), actual)
                        self.assertIn('不得用普通问答框替代卡片'.encode(), actual)
                        if name == 'skills/tiana/SKILL.md':
                            studio = (ROOT / 'packaging/doubao/mcp-studio-skill.md').read_bytes().strip()
                            self.assertLess(actual.index(studio), actual.index(snippet))
                        actual = actual.replace(snippet + b'\n\n', b'', 1)
                    if name == 'skills/tiana/SKILL.md':
                        text = actual.decode()
                        self.assertIn('tiana_open_studio', text)
                        self.assertIn('@Tiana Cloud-测试版', text)
                        self.assertLess(text.index('tiana_open_studio'), text.index('## 每个会话一次的更新检查'))
                        self.assertIn('tiana_cli_auth_code', text)
                        self.assertIn('tiana.exe status --auth-only --json', text)
                        self.assertIn('tiana.exe login --code', text)
                        self.assertIn(r'$(npm.cmd prefix -g)\tiana.cmd', text)
                        self.assertNotIn(r'$(npm.cmd prefix -g)\tiana.exe', text)
                        continue
                    if name == 'skills/tiana/references/getting-started.md':
                        text = actual.decode()
                        self.assertIn('tiana_cli_auth_code', text)
                        self.assertIn('tiana.exe login --code', text)
                        self.assertIn(r'$(npm.cmd prefix -g)\tiana.cmd', text)
                        self.assertNotIn(r'$(npm.cmd prefix -g)\tiana.exe', text)
                        continue
                    if name == 'skills/tiana-web/SKILL.md':
                        self.assertIn(b'tiana_search_templates', actual)
                        self.assertIn('先用 MCP 搜索并展示模板选择卡片'.encode(), actual)
                        actual = actual.replace('新建应用时，除非用户已指定模板或要求从零制作，先用 MCP 搜索并展示模板选择卡片，等待用户选择'.encode(),
                                                '站内和公网应用都先查询实时模板目录，根据需求决定是否复用模板源码'.encode(), 1)
                        self.assertIn(b'quality_score', actual)
                        self.assertIn(b'tiana_select_template', actual)
                        self.assertIn(b'search_query', actual)
                        self.assertNotIn('无需用户选模板'.encode(), actual)
                        section = rb'## ' + '先查询并参考模板'.encode() + rb'.*?(?=\n## )'
                        actual = re.sub(section, lambda _: re.search(section, original, re.S)[0], actual, flags=re.S)
                    self.assertEqual(actual, original, name)
                for skill in ['tiana', 'tiana-web', 'tiana-git', 'tiana-sqlite', 'tiana-function']:
                    self.assertEqual(archive.read(f'{skill}/assets/icon.png'),
                                     (ROOT / 'packaging/doubao/assets/icon.png').read_bytes())
                    frontmatter = archive.read(f'{skill}/SKILL.md').decode().split('\n---\n', 1)[0]
                    for field in ['display_name', 'display_description', 'icon']:
                        self.assertIn(f'\n  {field}:', frontmatter)
            for os_name, cpu, suffix in platforms:
                with zipfile.ZipFile(output / f'tiana_{suffix}.zip') as archive:
                    binary = 'tiana.exe' if os_name == 'win32' else 'tiana'
                    self.assertEqual(archive.namelist(), [binary])
                    self.assertGreater(len(archive.read(binary)), 1000)
                    if os_name == 'win32' and cpu == 'arm64':
                        executable_bytes = archive.read(binary)
                        pe_offset = int.from_bytes(executable_bytes[0x3c:0x40], 'little')
                        self.assertEqual(executable_bytes[pe_offset:pe_offset + 4], b'PE\0\0')
                        self.assertEqual(int.from_bytes(executable_bytes[pe_offset + 4:pe_offset + 6], 'little'), 0xaa64)
                    if os_name == 'linux' and cpu == 'x64':
                        executable = Path(temporary) / 'tiana'
                        executable.write_bytes(archive.read(binary))
                        executable.chmod(0o755)
                        self.assertEqual(subprocess.check_output([str(executable)], text=True).strip(), f'{cli_version} doubao')
                    self.assertEqual((archive.getinfo(binary).external_attr >> 16) & 0o777, 0o755)
            mcp_json = json.loads((output / 'mcp.json').read_text())
            self.assertEqual(mcp_json['mcpServers']['tiana-cloud']['type'], 'streamable-http')
            self.assertEqual(mcp_json['mcpServers']['tiana-cloud']['url'], 'https://console.tianacloud.com/mcp/doubao')
            manual=(output / 'CLI-接入配置与技术手册.md').read_text()
            self.assertIn('https://console.tianacloud.com/mcp/doubao', manual)
            self.assertIn('tiana_open_studio', manual)
            self.assertIn('`tiana login --code "<code>" --json`', manual)
            self.assertIn('`tiana.exe login --code "<code>" --json`', manual)
            self.assertTrue((output / 'TEST-RESULTS.md').is_file())
            for line in (output / 'SHA256SUMS').read_text().splitlines():
                digest, name = line.split('  ', 1)
                self.assertEqual(hashlib.sha256((output / name).read_bytes()).hexdigest(), digest)
            delivery_name = f'tiana-doubao-manual-skills-{skills_version}-cli-{cli_version}'
            delivery = output.parent / f'{delivery_name}.zip'
            self.assertTrue(delivery.is_file())
            with zipfile.ZipFile(delivery) as archive:
                self.assertIsNone(archive.testzip())
                files = {name: archive.read(name) for name in archive.namelist()}
            self.assertEqual(files, {f'{delivery_name}/{p.name}': p.read_bytes() for p in output.iterdir()})
            self.assertEqual(Path(str(delivery) + '.sha256').read_text(),
                             f'{hashlib.sha256(delivery.read_bytes()).hexdigest()}  {delivery.name}\n')
            self.assertEqual(result.stdout.splitlines()[-1], str(delivery.resolve()))


if __name__ == '__main__':
    unittest.main()
