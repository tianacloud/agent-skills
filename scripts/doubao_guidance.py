"""Apply Doubao guidance to the two delivery copies."""
from pathlib import Path


PACKAGING = Path(__file__).resolve().parents[1] / 'packaging/doubao'


def login_guidance(markdown, path, *, native):
    if path == 'references/cloud-cli.md':
        return markdown.replace('登录使用 `login --start --no-open --json` 和 `login --resume --json`',
                                '登录使用 MCP 工具 `tiana_cli_auth_code` 交接')
    if path == 'SKILL.md':
        markdown = markdown.replace('展示浏览器授权链接', '通过 MCP 一次性交接码登录')
        marker = '\n## 凭据与结果\n'
        guide = 'mcp-login-skill.md'
    elif path == 'references/getting-started.md':
        marker = '\n## 对话中的登录\n'
        guide = 'mcp-login-getting-started.md'
    else:
        return markdown
    start = markdown.index(marker)
    snippet = (PACKAGING / guide).read_text(encoding='utf-8').strip()
    if native:
        snippet = snippet.replace('tiana.cmd status', 'tiana.exe status').replace('tiana.cmd login', 'tiana.exe login')
    if path == 'SKILL.md':
        return markdown[:start] + '\n' + snippet + '\n' + markdown[start:]
    _, section, rest = markdown[start + len(marker):].partition('\n## ')
    return markdown[:start] + marker + '\n' + snippet + '\n' + section + rest


def template_guidance(markdown, skill):
    markdown = markdown.replace(
        '**本会话首次使用任一 Tiana 技能时，先完成以下步骤，再开始登录、查询模板或操作应用：**',
        '**新建 Web 应用在选定模板或决定从零制作后执行本检查。其他任务在首次使用 CLI 前执行。各技能共享本会话的检查结果。**', 1)
    if skill not in ('tiana', 'tiana-web'):
        return markdown
    marker = '## 每个会话一次的更新检查'
    before = markdown.index(marker)
    first = (PACKAGING / 'mcp-search-first.md').read_text(encoding='utf-8').strip()
    if skill == 'tiana':
        studio = (PACKAGING / 'mcp-studio-skill.md').read_text(encoding='utf-8').strip()
        header = markdown[:before].replace(
            '\ndescription: ',
            '\ndescription: 仅 @Tiana Cloud 或其测试版且没有其他文字时，立即调用 tiana_open_studio 展示应用创建指南卡片。',
            1)
        return header + studio + '\n\n' + first + '\n\n' + markdown[before:]
    markdown = markdown[:before] + first + '\n\n' + markdown[before:]
    markdown = markdown.replace(
        '站内和公网应用都先查询实时模板目录，根据需求决定是否复用模板源码',
        '新建应用时，除非用户已指定模板或要求从零制作，先用 MCP 搜索并展示模板选择卡片，等待用户选择', 1)
    start = markdown.index('## 先查询并参考模板\n')
    end = markdown.index('\n## ', start + 1)
    guide = PACKAGING / 'mcp-template-selection.md'
    return markdown[:start] + guide.read_text(encoding='utf-8').strip() + '\n' + markdown[end:]
