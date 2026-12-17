#!/usr/bin/env python3
"""Build channel-specific native binaries and package published Skills for Doubao."""
import base64
import hashlib
import json
from pathlib import Path
import re
import stat
import tarfile
import zipfile
import subprocess
import tempfile

import argparse
import posixpath

from channel_build import CLI_MODULE, build_binary, resolve_source

ROOT = Path(__file__).resolve().parent.parent
ACQUISITION_SOURCE = "doubao"


def build(SOURCE, OUT, CLI, SKILLS, cli_source, source_info):
    OUT.mkdir(parents=True, exist_ok=True)
    pack_info = json.loads((SOURCE / 'npm-pack.json').read_text())
    for pkg in pack_info:
        raw = (SOURCE / pkg['filename']).read_bytes()
        assert pkg['integrity'] == 'sha512-' + base64.b64encode(hashlib.sha512(raw).digest()).decode(), pkg['name']

    def read_package(filename):
        with tarfile.open(SOURCE / filename) as archive:
            return {m.name.removeprefix('package/'): archive.extractfile(m).read()
                    for m in archive.getmembers() if m.isfile()}

    def write_zip(filename, entries, executable=False):
        with zipfile.ZipFile(OUT / filename, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name, content in sorted(entries.items()):
                info = zipfile.ZipInfo(name, (2026, 11, 2, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, content, compresslevel=9)

    platforms = ['linux-amd64', 'linux-arm64', 'darwin-amd64', 'darwin-arm64', 'windows-amd64', 'windows-arm64']
    items = []
    for platform in platforms:
        executable = 'tiana.exe' if platform.startswith('windows-') else 'tiana'
        goos, goarch = platform.split('-')
        binary = build_binary(cli_source, CLI, ACQUISITION_SOURCE, goos, goarch)
        filename = f'tiana_{platform.replace("-", "_")}.zip'
        write_zip(filename, {executable: binary}, executable=True)
        raw = (OUT / filename).read_bytes()
        items.append(dict(platform=platform, file_name=filename, exec_name=executable,
                          file_size=len(raw), md5=hashlib.md5(raw).hexdigest(),
                          sha256=hashlib.sha256(raw).hexdigest(),
                          binary_sha256=hashlib.sha256(binary).hexdigest(), source=f'{CLI_MODULE}@v{CLI}'))

    source_skills = read_package(f'tianacloud-agent-skills-{SKILLS}.tgz')
    assert json.loads(source_skills['package.json'])['version'] == SKILLS
    entries = {name: value for name, value in source_skills.items() if name.startswith('skills/')}
    labels = {
        'tiana': ('Tiana Cloud', '账号登录、CLI 使用及实例管理。'),
        'tiana-sqlite': ('Tiana SQLite', '管理云端数据库、SQL 与数据库分支。'),
        'tiana-git': ('Tiana Git', '管理 Git 仓库、同步源码与应用版本。'),
        'tiana-web': ('Tiana Web', '让 AI 创建、修改和部署 Web 应用。'),
        'tiana-function': ('Tiana Function', '创建 Go 后端服务、管理源码、参数、用户密钥及编译发布。'),
    }
    assert {name.split('/')[1] for name in entries} == set(labels)

    for name, raw in list(entries.items()):
        if not name.endswith('.md'):
            continue
        text = raw.decode()
        if name.endswith('/SKILL.md'):
            skill = name.split('/')[1]
            label, description = labels[skill]
            text = text.replace('metadata:\n', 'metadata:\n  icon: \"./assets/icon.png\"\n  display_name: ' + json.dumps(label, ensure_ascii=False) + '\n  display_description: ' + json.dumps(description, ensure_ascii=False) + '\n', 1)
        if name == 'skills/tiana/SKILL.md':
            studio_snippet = (ROOT / 'packaging/doubao/mcp-studio-skill.md').read_text(encoding='utf-8').strip()
            studio_marker = '\n## 每个会话一次的更新检查\n'
            assert studio_marker in text, 'tiana/SKILL.md missing section marker for MCP studio injection'
            text = text.replace(studio_marker, '\n' + studio_snippet + '\n' + studio_marker, 1)

            snippet = (
                (ROOT / 'packaging/doubao/mcp-login-skill.md')
                .read_text(encoding='utf-8')
                .strip()
                .replace('tiana.cmd status', 'tiana.exe status')
                .replace('tiana.cmd login', 'tiana.exe login')
            )
            marker = '\n## 凭据与结果\n'
            assert marker in text, 'tiana/SKILL.md missing section marker for MCP login injection'
            text = text.replace(marker, '\n' + snippet + '\n' + marker, 1)
        elif name == 'skills/tiana/references/getting-started.md':
            snippet = (
                (ROOT / 'packaging/doubao/mcp-login-getting-started.md')
                .read_text(encoding='utf-8')
                .strip()
                .replace('tiana.cmd status', 'tiana.exe status')
                .replace('tiana.cmd login', 'tiana.exe login')
            )
            marker = '\n## 对话中的登录\n'
            assert marker in text, 'tiana/references/getting-started.md missing section marker for MCP login injection'
            text = text.replace(marker, marker + '\n' + snippet + '\n', 1)
        entries[name] = text.encode()

    def render(text):
        return text.replace('{{CLI_VERSION}}', CLI).replace('{{SKILLS_VERSION}}', SKILLS).replace('{{SKILL_COUNT}}', str(len(labels)))

    icon = (ROOT / 'packaging/doubao/assets/icon.png').read_bytes()
    for skill in labels:
        entries[f'skills/{skill}/assets/icon.png'] = icon
    entries = {name.removeprefix('skills/'): value for name, value in entries.items()}
    entries['LICENSE'] = source_skills['LICENSE']
    for name, raw in entries.items():
        if not name.endswith('.md'):
            continue
        text = raw.decode()
        for link in re.findall(r'\]\(([^)]+)\)', text):
            target = link.split('#')[0]
            if target and '://' not in target:
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
                assert resolved.startswith(name.split('/')[0] + '/'), (name, target, 'outside skill directory')
                assert resolved in entries, (name, target)
        if name.endswith('/SKILL.md'):
            assert f'version: "{SKILLS}"' in text
            for key in ['display_name:', 'display_description:', 'icon:']:
                assert key in text
    skills_file = f'tiana-skills-{SKILLS}.zip'
    write_zip(skills_file, entries)
    mcp_config = json.loads((ROOT / 'packaging/doubao/mcp.json').read_text(encoding='utf-8'))
    (OUT / 'mcp.json').write_text(json.dumps(mcp_config, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (OUT / 'CLI-接入配置与技术手册.md').write_text(render((ROOT / 'packaging/doubao/manual.md').read_text()))
    (OUT / 'packages.json').write_text(json.dumps(dict(cli_version=CLI, skills_version=SKILLS, skills=list(labels), mcp_server=mcp_config['mcpServers']['tiana-cloud'], packages=items), ensure_ascii=False, indent=2) + '\n')
    (OUT / 'cli-source.json').write_text(json.dumps({**source_info, 'default_acquisition_source': ACQUISITION_SOURCE}, ensure_ascii=False, indent=2) + '\n')
    (OUT / 'source-integrities.json').write_text(json.dumps(pack_info, ensure_ascii=False, indent=2) + '\n')
    (OUT / 'README.md').write_text(f"""# TianaCloud 豆包人工接入材料（远程 MCP OAuth DCR + 分平台原生 CLI）

固定 CLI {CLI} / Skills {SKILLS}。

1. 按 `mcp.json` 与 `CLI-接入配置与技术手册.md` 配置远程 MCP（`https://console.tianacloud.com/mcp/doubao`，Streamable HTTP + 标准 MCP OAuth 2.1 DCR）作为唯一用户授权入口；CLI 不再配置独立登录/状态入口，避免双授权入口。
2. 分平台提交六个 `tiana_<os>_<arch>.zip`，根目录仅一个原生可执行文件（Linux/macOS 为 `tiana`，Windows 为 `tiana.exe`，内置 `tiana login --code` 一次性交接码免登能力）。
3. 提供 `{skills_file}`，包含 {len(labels)} 个技能、引用资料及各自图标，入口技能副本已注入「本期精选」卡片引导（`tiana_open_studio`）与 MCP 一次性交接码衔接 CLI 指引，由豆包接入团队加载。
4. `packages.json` 为附件清单。CLI 源码版本与构建来源见 `cli-source.json`，Skills npm 包完整性见 `source-integrities.json`；附件摘要见 `SHA256SUMS`。运行与联调范围见 `TEST-RESULTS.md`。

依据：https://bytedance.larkoffice.com/docx/J5o2dZK8hoJItxxNQyocHgRzncb。本材料用于豆包工作人员人工配置与上架流程。
""")
    for item in items:
        with zipfile.ZipFile(OUT / item['file_name']) as archive:
            assert archive.namelist() == [item['exec_name']]
            assert archive.testzip() is None
            assert hashlib.sha256(archive.read(item['exec_name'])).hexdigest() == item['binary_sha256']
    (OUT / 'TEST-RESULTS.md').write_text(f"""# 打包检查结果

CLI {CLI} / Skills {SKILLS}。

- 已校验输入 Skills npm 包 SHA-512 和版本；CLI 从 cli-source.json 记录的源码构建六个平台版本。
- 已校验六个平台 ZIP 的唯一根目录入口、CRC 和构建二进制 SHA-256；Linux/macOS 执行权限为 0755。
- 已校验五个技能目录、展示字段、版本及本技能内的 Markdown 文件引用。
- 技能来自指定 npm 正式版，补充展示元数据、图标以及仅面向豆包副本的「本期精选」卡片引导（`tiana_open_studio`）与 MCP 一次性交接码衔接 CLI 指引；其余业务正文、参考资料及脚本保持来源内容。
- 已生成远程 MCP 配置 `mcp.json`（`https://console.tianacloud.com/mcp/doubao`，Streamable HTTP + OAuth DCR）。
- 附件摘要见 SHA256SUMS。

本脚本不执行 CLI、不登录账号。各操作系统运行、授权和豆包客户端验收未由本次打包执行。
""")
    (OUT / 'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in sorted(OUT.iterdir()) if p.is_file() and p.name != 'SHA256SUMS'))
    delivery_name = f'tiana-doubao-manual-skills-{SKILLS}-cli-{CLI}'
    delivery = OUT.parent / f'{delivery_name}.zip'
    with zipfile.ZipFile(delivery, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(OUT.rglob('*')):
            if file.is_file():
                archive.write(file, f'{delivery_name}/{file.relative_to(OUT).as_posix()}')
    Path(str(delivery) + '.sha256').write_text(f'{hashlib.sha256(delivery.read_bytes()).hexdigest()}  {delivery.name}\n')
    print(f'Verified 6 platform ZIPs and {len(labels)} Skills, CLI {CLI}, Skills {SKILLS}')
    print(f'\n豆包打包完成，输出目录：{OUT.resolve()}')
    print('生成的包：')
    for filename in [item['file_name'] for item in items] + [skills_file]:
        print((OUT / filename).resolve())
    print(f'接入手册：{(OUT / "CLI-接入配置与技术手册.md").resolve()}')
    print('\n可直接交付豆包的完整压缩包：')
    print(delivery.resolve())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='reuse npm packs with npm-pack.json; otherwise download exact versions')
    parser.add_argument('--output', type=Path, help='output directory (default: dist/doubao/cli-VERSION-skills-VERSION)')
    parser.add_argument('--cli-version', required=True)
    parser.add_argument('--skills-version', required=True)
    parser.add_argument('--cli-source', type=Path, help='use a local CLI source checkout for build verification')
    args = parser.parse_args()
    if not all(re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', v) for v in (args.cli_version, args.skills_version)):
        parser.error('CLI and Skills require exact stable versions')
    output = args.output or ROOT / 'dist/doubao' / f'cli-{args.cli_version}-skills-{args.skills_version}'
    with tempfile.TemporaryDirectory(prefix='tiana-doubao-source-') as temporary:
        source = args.source or Path(temporary)
        if args.source is None:
            packages = [f'@tianacloud/agent-skills@{args.skills_version}']
            print(f'Downloading CLI {args.cli_version} / Skills {args.skills_version}', flush=True)
            result = subprocess.run(['npm', 'pack', '--json', '--ignore-scripts',
                                     '--registry=https://registry.npmjs.org/', '--pack-destination', str(source),
                                     *packages], check=True, stdout=subprocess.PIPE, text=True)
            (source / 'npm-pack.json').write_text(result.stdout)
        cli_source, source_info = resolve_source(args.cli_version, args.cli_source)
        build(source, output, args.cli_version, args.skills_version, cli_source, source_info)


if __name__ == '__main__':
    main()
