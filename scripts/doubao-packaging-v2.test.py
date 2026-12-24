import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parent.parent


class DoubaoPluginPackagingTest(unittest.TestCase):
    def test_open_platform_plugin_has_connector_and_complete_source_skills(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = subprocess.run(
                [str(ROOT / 'scripts/doubao_packaging_v2'), '--output', temporary],
                cwd=temporary, capture_output=True, text=True, check=True,
            )
            manifest = json.loads((ROOT / 'plugin.json').read_text())
            output = Path(temporary) / f"tiana-doubao-plugin-{manifest['version']}.zip"
            self.assertEqual(result.stdout.strip(), str(output))
            with zipfile.ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                packaged_manifest = json.loads(archive.read('plugin.json'))
                display = packaged_manifest.pop('extensions')['com.doubao']
                self.assertEqual(packaged_manifest, manifest)
                self.assertEqual(display['displayDescription']['zh'],
                                 '一站式开发部署平台，提供代码、数据库、前后端服务、密钥托管等全套能力')
                icon = display['icon'].removeprefix('./')
                self.assertEqual(display['chatIcon'], display['icon'])
                self.assertEqual(display['isMinorIncluded'], 'true')
                self.assertEqual(display['privacyPolicyUrl'], 'https://console.tianacloud.com/docs/terms-of-use')
                mcp_display = display['mcpServers']
                self.assertEqual(list(mcp_display), ['tiana-cloud'])
                self.assertEqual(mcp_display['tiana-cloud']['displayName'], {'zh': 'Tiana Cloud'})
                self.assertTrue(mcp_display['tiana-cloud']['displayDescription']['zh'])
                self.assertEqual(mcp_display['tiana-cloud']['icon'], display['icon'])

                mcp_manifest = json.loads(archive.read('mcp.json'))
                self.assertEqual(list(mcp_manifest['mcpServers']), ['tiana-cloud'])
                self.assertEqual(mcp_manifest['mcpServers']['tiana-cloud'], {
                    'type': 'streamable-http',
                    'url': 'https://console.tianacloud.com/mcp/doubao',
                })

                icon_content = archive.read(icon)
                self.assertEqual(icon_content, (ROOT / 'packaging/doubao/assets/icon.png').read_bytes())
                self.assertEqual(struct.unpack('>II', icon_content[16:24]), (512, 512))

                connectors = json.loads(archive.read('com.doubao/cli.json'))['connectors']
                self.assertEqual(list(connectors), ['tiana'])
                self.assertNotIn('tiana', mcp_manifest['mcpServers'])
                cli = connectors['tiana']
                self.assertEqual(cli['install']['default'], ['npm install -g @tianacloud/cli@latest'])
                self.assertEqual(cli['install']['win32'], ['npm.cmd install -g @tianacloud/cli@latest'])
                for platform, command in [('default', 'tiana'), ('win32', 'tiana.cmd')]:
                    self.assertEqual(cli['versionCheck'][platform], [f'{command} version'])
                    self.assertEqual(cli['help'][platform], [f'{command} help'])
                for removed in ('auth', 'status', 'unAuth', 'statusMatchRegex'):
                    self.assertNotIn(removed, cli)

                skill_names = {
                    'tiana': 'tianacloud',
                    'tiana-function': 'tianacloud-function',
                    'tiana-git': 'tianacloud-git',
                    'tiana-sqlite': 'tianacloud-sqlite',
                    'tiana-web': 'tianacloud-web',
                }
                source_files = {
                    f'skills/{skill_names[skill.parent.name]}/{p.relative_to(skill.parent).as_posix()}': p
                    for skill in (ROOT / 'skills').glob('*/SKILL.md')
                    for p in skill.parent.rglob('*')
                    if p.is_file() and not {'__pycache__', '__MACOSX'}.intersection(p.parts)
                    and p.name != '.DS_Store' and not p.name.startswith('._') and p.suffix not in ('.pyc', '.pyo')
                }
                expected_files = [
                    'plugin.json', 'mcp.json', 'com.doubao/cli.json', icon, 'LICENSE', *source_files,
                ]
                main_skill = archive.read('skills/tianacloud/SKILL.md')
                studio = (ROOT / 'packaging/doubao/mcp-studio-skill.md').read_bytes().strip()
                self.assertIn(b'tiana_open_studio', main_skill.split(b'\n---\n')[0])
                self.assertIn('@Tiana Cloud-测试版'.encode(), studio)
                self.assertLess(main_skill.index(studio), main_skill.index(b'tiana_search_templates'))
                self.assertIn(b'tiana_cli_auth_code', main_skill)
                self.assertIn(b'tiana_account_status', main_skill)
                self.assertIn(b'tiana login --code', main_skill)
                getting_started = archive.read('skills/tianacloud/references/getting-started.md')
                self.assertIn(b'tiana_cli_auth_code', getting_started)
                self.assertIn(b'npx --yes @tianacloud/agent-skills@VERSION install --dir', getting_started)
                skill_snippet = (ROOT / 'packaging/doubao/mcp-login-skill.md').read_text(encoding='utf-8').strip().encode()
                gs_snippet = (ROOT / 'packaging/doubao/mcp-login-getting-started.md').read_text(encoding='utf-8').strip().encode()
                for alias in list(skill_names.values())[1:]:
                    self.assertIn(f'`{alias}` 技能'.encode(), main_skill)
                git_guide = archive.read('skills/tianacloud-git/references/source-releases.md')
                self.assertIn('`tianacloud` 技能'.encode(), git_guide)
                self.assertIn(b'`git fetch tiana`', git_guide)
                for name, source in source_files.items():
                    actual = archive.read(name)
                    if name.endswith('/SKILL.md'):
                        old_check = '**本会话首次使用任一 Tiana 技能时，先完成以下步骤，再开始登录、查询模板或操作应用：**'.encode()
                        if old_check in source.read_bytes():
                            self.assertNotIn(old_check, actual)
                            self.assertIn('选定模板或决定从零制作后执行本检查'.encode(), actual)
                            actual = actual.replace('**新建 Web 应用在选定模板或决定从零制作后执行本检查。其他任务在首次使用 CLI 前执行。各技能共享本会话的检查结果。**'.encode(), old_check, 1)
                        header, delimiter, body = actual.partition(b'\n---\n')
                        original_name = source.parent.name
                        self.assertIn(f'\nname: {skill_names[original_name]}\n'.encode(), header)
                        self.assertIn(f'/agent-skills/tree/main/skills/{original_name}'.encode(), header)
                        if original_name != 'tiana':
                            self.assertIn(b'\n  parent: tianacloud\n', header)
                            header = header.replace(b'\n  parent: tianacloud\n', b'\n  parent: tiana\n')
                        header = header.replace(f'\nname: {skill_names[original_name]}\n'.encode(),
                                                f'\nname: {original_name}\n'.encode())
                        self.assertIn(b'\n  display_name: "', header)
                        self.assertIn(b'\n  display_description: "', header)
                        path_match = re.search(rb'^  icon: "(\./[^"]+)"$', header, flags=re.M)
                        self.assertIsNotNone(path_match)
                        skill_icon = Path(name).parent / path_match[1].decode()
                        self.assertEqual(archive.read(skill_icon.as_posix()), icon_content)
                        expected_files.append(skill_icon.as_posix())
                        header = re.sub(rb'^  (?:display_name|display_description|icon):.*\n', b'', header, flags=re.M)
                        actual = header + delimiter + body
                    if source.suffix == '.md':
                        if name == 'skills/tianacloud/SKILL.md':
                            actual = actual.replace(studio + b'\n\n', b'', 1)
                            actual = actual.replace('仅 @Tiana Cloud 或其测试版且没有其他文字时，立即调用 tiana_open_studio 展示应用创建指南卡片。'.encode(), b'', 1)
                            self.assertNotIn('展示浏览器授权链接'.encode(), actual)
                            actual = actual.replace('通过 MCP 一次性交接码登录'.encode(), '展示浏览器授权链接'.encode())
                            actual = actual.replace(b'\n' + skill_snippet + b'\n\n', b'\n', 1)
                        elif name == 'skills/tianacloud/references/getting-started.md':
                            self.assertNotIn(b'login --start', actual)
                            self.assertIn(gs_snippet, actual)
                            marker = '## 对话中的登录'.encode()
                            actual = actual.split(marker)[0] + marker + source.read_bytes().split(marker)[1]
                        elif name == 'skills/tianacloud/references/cloud-cli.md':
                            self.assertNotIn(b'login --start', actual)
                            actual = actual.replace('MCP 工具 `tiana_cli_auth_code` 交接'.encode(), b'`login --start --no-open --json` ' + '和'.encode() + b' `login --resume --json`')
                        actual = actual.replace(b'`tianacloud`', b'`tiana`')
                        actual = actual.replace('使用 tianacloud；'.encode(), '使用 tiana；'.encode())
                        actual = actual.replace(b'tianacloud-', b'tiana-')
                    if name in ('skills/tianacloud/SKILL.md', 'skills/tianacloud-web/SKILL.md'):
                        snippet = (ROOT / 'packaging/doubao/mcp-search-first.md').read_bytes().strip()
                        self.assertLess(actual.index(b'tiana_search_templates'), actual.index('## 每个会话一次的更新检查'.encode()))
                        self.assertIn('即使只匹配 1 个'.encode(), actual)
                        self.assertIn('不得用普通问答框替代卡片'.encode(), actual)
                        actual = actual.replace(snippet + b'\n\n', b'', 1)
                    if name == 'skills/tianacloud-web/SKILL.md':
                        self.assertIn(b'tiana_search_templates', actual)
                        self.assertIn('先用 MCP 搜索并展示模板选择卡片'.encode(), actual)
                        actual = actual.replace('新建应用时，除非用户已指定模板或要求从零制作，先用 MCP 搜索并展示模板选择卡片，等待用户选择'.encode(),
                                                '站内和公网应用都先查询实时模板目录，根据需求决定是否复用模板源码'.encode(), 1)
                        self.assertIn(b'quality_score', actual)
                        self.assertIn(b'tiana_select_template', actual)
                        self.assertIn(b'search_query', actual)
                        self.assertNotIn('无需用户选模板'.encode(), actual)
                        section = rb'## ' + '先查询并参考模板'.encode() + rb'.*?(?=\n## )'
                        actual = re.sub(section, lambda _: re.search(section, source.read_bytes(), re.S)[0], actual, flags=re.S)
                    self.assertEqual(actual, source.read_bytes(), name)
                self.assertCountEqual(archive.namelist(), expected_files)

    def test_mcp_url_override_and_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            subprocess.run(
                [
                    str(ROOT / 'scripts/doubao_packaging_v2'),
                    '--output', temporary,
                    '--mcp-url', 'https://console.stage.tianacloud.com/mcp/doubao',
                ],
                cwd=temporary, capture_output=True, text=True, check=True,
            )
            manifest = json.loads((ROOT / 'plugin.json').read_text())
            output = Path(temporary) / f"tiana-doubao-plugin-{manifest['version']}.zip"
            with zipfile.ZipFile(output) as archive:
                mcp = json.loads(archive.read('mcp.json'))
                self.assertEqual(mcp['mcpServers']['tiana-cloud']['url'], 'https://console.stage.tianacloud.com/mcp/doubao')

            bad = subprocess.run(
                [str(ROOT / 'scripts/doubao_packaging_v2'), '--output', temporary, '--mcp-url', 'http://localhost:8080/mcp'],
                cwd=temporary, capture_output=True, text=True,
            )
            self.assertNotEqual(bad.returncode, 0)


if __name__ == '__main__':
    unittest.main()
