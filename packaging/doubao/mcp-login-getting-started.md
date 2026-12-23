### 通过 MCP 一次性交接码完成 CLI 登录

当同插件的 MCP 服务（`tiana-cloud`）已授权时，无需发起浏览器设备码登录：

1. 先执行 `tiana status --auth-only --json` 检查本地 CLI 状态；如需核对当前 MCP 授权账号与空间，调用 `tiana_account_status`。
2. 本地未登录、凭据过期或账号/空间不一致时，先确认本机 `tiana` 版本 `>= 1.0.38`（低于 `1.0.38` 时直接运行 `npm install -g @tianacloud/cli@latest` / Windows `npm.cmd install -g @tianacloud/cli@latest` 升级，不受 24 小时提醒额度限制，不退回浏览器登录；Windows 若 `tiana` 仍被旧版 `tiana.exe` 遮蔽则显式使用 `tiana.cmd` 或 `$(npm.cmd prefix -g)\tiana.cmd`），再调用 MCP 工具 `tiana_cli_auth_code` 获取 60 秒单次交接码 `code`。
3. 立即执行 `tiana login --code "<code>" --json`（Windows 使用 `tiana.cmd login --code "<code>" --json`）；确认 `status=succeeded` 且 `data.logged_in=true` 后继续任务。
4. 若当前环境无本地终端/CLI，调用 `tiana_account_status` 提供只读状态，并提示用户在支持本地 CLI 的桌面端执行资源管理操作。
5. 若账号连接器不可用或缺少交接工具，提示用户在豆包中连接 Tiana Cloud，保留已选模板并等待。不要另发 CLI 浏览器授权链接。
