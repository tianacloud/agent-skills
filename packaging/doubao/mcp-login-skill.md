## MCP 授权与 CLI 免登衔接

本插件已通过远程 MCP 服务（`tiana-cloud`）提供标准 OAuth 账号与空间授权。执行任何需要登录的 CLI 操作前，按以下顺序衔接本地 CLI 登录态：

1. 在本地终端运行 `tiana status --auth-only --json`（Windows 使用 `tiana.cmd status --auth-only --json`）。需要确认本地 CLI 当前账号或空间是否与 MCP 授权一致时，可调用只读 MCP 工具 `tiana_account_status` 核对 `user_id`、`tenant_id` 与 `origin`。
2. 当本地 CLI 未登录（`logged_in` 不为 `true`）、本地凭据已过期、业务命令报认证失效，或 CLI 账号/空间与当前 MCP 授权不一致时：
   - 一次性交接码免登依赖 `@tianacloud/cli >= 1.0.38`；若本机 `tiana` 版本低于 `1.0.38` 或 `tiana login --code` 报错不支持 `--code`，直接执行 `npm install -g @tianacloud/cli@latest`（Windows 使用 `npm.cmd install -g @tianacloud/cli@latest`）升级至最新正式版（不受 24 小时更新提醒额度限制），不要退回浏览器设备码登录；Windows 若因 `PATH` 前序存在旧版 `tiana.exe`（如连接器缓存目录）导致 `tiana` 仍解析到 `< 1.0.38`，改用 `tiana.cmd` 或 `$(npm.cmd prefix -g)\tiana.cmd` 执行登录与后续命令；
   - 调用 MCP 工具 `tiana_cli_auth_code` 取得 60 秒有效、单次消费的一次性交接码 `code`；
   - 立即在本地终端执行 `tiana login --code "<code>" --json`（Windows 使用 `tiana.cmd login --code "<code>" --json`）完成免浏览器登录；
   - 确认返回 `status=succeeded` 且 `data.logged_in=true` 后，直接继续原业务任务。
3. 严禁手动读取或编辑 `credentials.json`，也严禁在对话中回显任何访问令牌或刷新令牌；一次性 `code` 用完即废，若过期或被拒绝则重新调用 `tiana_cli_auth_code`。
4. 若找不到 `tiana_cli_auth_code` 或 MCP 尚未授权，提示用户在豆包中连接 Tiana Cloud 并等待，不发起 CLI 浏览器登录。保留已选模板和原始需求，连接后继续。
5. 若当前对话环境不支持本地终端/CLI（例如移动端），可通过 `tiana_account_status` 查询账号、空间与配额状态，并向用户说明创建或发布资源需在支持本地 CLI 的桌面端执行。
