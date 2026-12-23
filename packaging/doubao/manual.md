# TianaCloud 豆包人工接入配置与技术手册（远程 MCP OAuth DCR + 分平台原生 CLI）

交付版本：CLI **{{CLI_VERSION}}** / Skills **{{SKILLS_VERSION}}**。
依据：[豆包接入指南](https://bytedance.larkoffice.com/docx/J5o2dZK8hoJItxxNQyocHgRzncb)。

## 接入方式

本包面向豆包生态团队人工配置与上架流程，组合交付：
1. **远程 MCP Server（唯一用户授权入口）**：标准 MCP OAuth 2.1 动态客户端注册（DCR），提供账号与空间统一授权、只读账号状态查询以及 CLI 一次性交接码签发；
2. **六个分平台原生 CLI ZIP**：由 Go 源码编译，支持 `tiana login --code` 一次性交接码免浏览器登录，用于完整的数据面与资源管理操作；
3. **配套 {{SKILL_COUNT}} 个 Skills ZIP**：已在入口技能的豆包副本中注入 MCP 交接码衔接 CLI 的执行指引。

## 远程 MCP 配置（唯一授权入口）

详见同目录 `mcp.json`：

| 配置项 | 值 |
| --- | --- |
| 服务键 | `tiana-cloud` |
| 传输类型 | `streamable-http` |
| 服务端点 | `https://console.tianacloud.com/mcp/doubao` |
| 鉴权方式 | 标准 MCP OAuth 2.1（RFC 9728 + RFC 8414 + RFC 7591 Public Client DCR，`token_endpoint_auth_method: "none"`，PKCE S256；不使用静态 API Key 或预注册客户端） |
| 发现与注册端点 | `GET /.well-known/oauth-protected-resource/mcp/doubao`、`GET /.well-known/oauth-authorization-server`、`POST /oauth/register` |
| 暴露工具 | `tiana_search_templates`（按关键词查找有源码的市场模板，同类优先质量分高的）、`tiana_preview_template`（仅供卡片弹窗读取交互预览）、`tiana_select_template`（按需求搜索后展示至多四个可编辑模板，支持带主关键词打开官方市场、粘贴模板链接制作，点选或从零制作后在当前会话继续）、 `tiana_open_studio`（只读返回「Tiana 本期精选」MCP Apps 交互式模板卡片，支持用户点击「一键制作」发起新会话）、`tiana_account_status`（只读查询当前授权账号、空间、角色与用量概览）、`tiana_cli_auth_code`（签发 60 秒有效、单次消费的一次性 CLI 交接码，不返回明文 AT/RT） |

## 问卷字段填写单（分平台原生 CLI）

| 字段 | 本次填写内容 |
| --- | --- |
| 产品展示名 | TianaCloud |
| 产品简介 | 一站式开发部署平台，提供代码、数据库、前后端服务、密钥托管等全套能力。 |
| 授权入口 | 由同插件远程 MCP（`tiana-cloud`）提供标准 OAuth DCR 授权，不配置独立 CLI 登录入口，避免双授权入口。 |
| CLI 安装方式 | 包安装（分平台上传） |
| CLI Runtime 及最低版本 | 不需要外部 Runtime。原生 Go 可执行文件，启动不依赖 Node.js/npm。Web 工程构建仍按项目准备运行时；原生 Git 功能需要系统 Git。 |
| CLI 版本 | {{CLI_VERSION}}（支持 `login --code` 一次性交接码免登） |
| 配套 Skills 版本 | {{SKILLS_VERSION}}，共 {{SKILL_COUNT}} 个技能，密钥管理包含在 tiana-function 内 |
| CLI 可执行文件名 | Linux/macOS：`tiana`；Windows：`tiana.exe`。实际文件名与平台槽位的入口一致。 |
| CLI 安装命令 | 不适用，使用下面的分平台 ZIP。 |
| CLI 安装包支持平台 | Linux AMD64、Linux ARM64、macOS AMD64、macOS ARM64、Windows AMD64、Windows ARM64 |
| CLI 是否需要独立登录配置 | **不需要**（已由远程 MCP 统一授权，本地 CLI 通过一次性交接码自动免登） |
| CLI 版本升级方式 | 分平台原生包由豆包生态团队按新版本替换；Agent 亦会按 Skills 检查版本。 |
| CLI 手册 / 命令参考 | 本文件与配套 Skills；CLI 实际命令以 `tiana help` 和各子命令 `--help` 为准。 |

## CLI 命令配置

下表中的 Windows 命令保留 `.exe` 后缀。**宿主仅配置版本与帮助命令，不配置独立的 `auth` / `status` / `unAuth`**（避免界面出现两套登录按钮）。

| 能力 | Linux / macOS | Windows |
| --- | --- | --- |
| 版本检查 | `tiana version` | `tiana.exe version` |
| 帮助 | `tiana help` | `tiana.exe help` |

## 分平台 ZIP

| 平台槽位 | 文件 | 根目录唯一入口 | 执行权限 |
| --- | --- | --- | --- |
| linux-amd64 | tiana_linux_amd64.zip | tiana | 0755 |
| linux-arm64 | tiana_linux_arm64.zip | tiana | 0755 |
| darwin-amd64 | tiana_darwin_amd64.zip | tiana | 0755 |
| darwin-arm64 | tiana_darwin_arm64.zip | tiana | 0755 |
| windows-amd64 | tiana_windows_amd64.zip | tiana.exe | Windows 原生 EXE |
| windows-arm64 | tiana_windows_arm64.zip | tiana.exe | Windows ARM64 原生 EXE |

文件大小、MD5 和 SHA256 见 `packages.json`。

## 安装与版本核验

把目标平台 ZIP 解压到宿主安装目录，保持根目录文件名不变；Linux/macOS 保留 `0755`。用实际安装文件执行 `version`，预期 `tiana {{CLI_VERSION}} (helper-contract 3)`；随后执行 `help` 与 `login --help`（确认支持 `--code`）。

{{SKILL_COUNT}} 个 Skills 位于配套 ZIP 的 {{SKILL_COUNT}} 个顶层目录，各目录内含 `SKILL.md`、引用资料和图标。交接给人工接入团队加载；按实际加载目录核对 {{SKILL_COUNT}} 份 `metadata.version` 均为 {{SKILLS_VERSION}}。

CLI 包已由打包脚本写入默认注册来源 `doubao`（`tiana version --json` 的 `data.default_acquisition_source` 返回 `doubao`）；新用户经远程 MCP `/mcp/doubao` 完成 OAuth 注册开户时，服务端也会将来源记为 `doubao`。

## MCP 授权与 CLI 免登衔接流程

1. 用户在豆包客户端点击 `Tiana Cloud` 连接器（远程 MCP `tiana-cloud`）完成一次标准 OAuth 授权并选择 Tiana 空间。
2. 仅查询账号/空间/额度状态时，模型直接调用只读 MCP 工具 `tiana_account_status`（移动端无本地终端时同样可用）。
3. 需要本地执行 CLI 操作时：
   - 模型先执行 `tiana status --auth-only --json`（Windows 为 `tiana.exe status --auth-only --json`）检查本地登录态；
   - 若未登录、凭据过期或空间不一致，模型调用 MCP 工具 `tiana_cli_auth_code` 获取 60 秒有效、单次消费的一次性交接码 `code`（响应不含任何明文 `access_token` / `refresh_token`）；
   - 模型立即执行 `tiana login --code "<code>" --json`（Windows 为 `tiana.exe login --code "<code>" --json`），由 CLI 直接调用 `POST /api/v1/auth/token`（`grant_type=cli_handover`）兑换并原子写入本地 `credentials.json`，全程无浏览器弹窗；
   - 确认返回 `status=succeeded` 且 `data.logged_in=true` 后直接继续执行原业务 CLI 命令。
   - 若未连接或交接工具不可用，提示在豆包连接 Tiana Cloud，保留选择并等待，不另发 CLI 浏览器授权链接。

4. 用户在豆包撤销 MCP 授权（`POST /oauth/revoke`）或切换空间重新授权时，服务端会级联吊销由原 MCP 会话签发的所有衍生 CLI Session；本地 CLI 再次执行时将自动重新通过 `tiana_cli_auth_code` 切换到最新空间。
5. 凭据保存在用户级配置目录的 `tiana/credentials.json`（文件锁 + 原子写入），技能与工具输出严禁回显任何明文 Token。

## 远程依赖与网络要求

- 生产管理与远程 MCP 入口：`https://console.tianacloud.com`（HTTPS，默认 443），含 `/mcp/doubao`、`/.well-known/oauth-protected-resource/mcp/doubao`、`/.well-known/oauth-authorization-server`、`/oauth/register`、`/oauth/authorize`、`/oauth/token`、`/oauth/revoke` 及 `/api/v1/auth/token`。
- SQLite、Git、Web、Function 数据面地址取资源的实际 Endpoint/回执；模板、素材与文件下载地址取服务端返回地址。
- CLI 使用系统公有 CA 信任；分平台原生 ZIP 启动不依赖 npm 下载平台包。

## 原生 Git 入口

分平台 ZIP 只包含原生 `tiana` 执行文件。原生 Git 的 `tiana://` 地址还需要 `git-remote-tiana` 入口；按配套 Skill 中的指引准备该入口（npm `@tianacloud/cli` 包提供 `tiana` 和 `git-remote-tiana`）。

## 权限说明

按照当前用户及所选空间的权限，执行实例管理、数据库查询与修改、Git 源码同步、Web/Function 部署以及文件上传下载，用于完成用户提出的应用开发任务。实际访问范围由服务端账号与资源权限限定。
