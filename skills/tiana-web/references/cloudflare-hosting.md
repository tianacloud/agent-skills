# 发布到公网：Cloudflare 托管、WebApp 改造与按需接入认证

当用户要求“部署到公网”“让外部人/公网可访问”“发布到 Cloudflare Pages”或“公网站点需要用户登录”时，Agent 应主动执行下列**架构检查与改造 → 连接 Cloudflare → 构建发布与安装 Pages 入口**全链路工作流。

## 托管模式说明

| 模式 | 适用场景 | 小程序入口 |
| --- | --- | --- |
| `tiana_site`（默认） | 标准 Tiana 托管（浏览器、管理后台、微信小程序） | 支持 |
| `cloudflare` | 发布到当前空间的 Cloudflare Pages（Worker Shell 经 Gateway 回源 Tiana） | 不支持 |

- 切换到 `cloudflare` 后，微信小程序侧会隐藏该应用和以其为来源的模板。
- 业务页面仍然由 `tiana web publish WEB_ID --dir DIST_DIR` 发布至 Tiana 存储；日常前端改版无需再次调用 Cloudflare API，刷新页面即生效。

### Site App vs 公网 App 对照禁区表

凡要求“部署到公网 / Cloudflare Pages 托管”，严格按右两列实现，**禁止混用左侧 `tiana_site` 站内规范**（未明确要求公网发布时，默认走 `tiana_site` 站内托管，即使当前空间已连接 Cloudflare 也不要擅自切换为 `cloudflare`）：

| 维度 | Site App（`tiana_site`） | 公网 App（`cloudflare` 正确写法） | 公网托管禁区（严禁使用） |
| --- | --- | --- | --- |
| 入口 HTML | `references/index.html` 宿主壳 | 标准浏览器根目录 `index.html`（含完整 `<head>` / `<div id="root">` / script） | 禁套用 `references/index.html` |
| 前端打包模式 | `csr-apps.md` Vite 库模式 + `export function mount()` | 标准 Vite SPA / 静态站点打包（正常挂载 `#root`/`#app`） | 禁用 `build.lib` 库模式或依赖宿主调用 `mount()` |
| 调用后端接口 | `backend-apps.md` 的 `context.functions.fetch` / `window.tiana.*` | 标准浏览器同源 `fetch('/api/...')`；`--proxy-route /api=FN_ID` **不剥离 `/api` 前缀**，Go 后端直接注册 `/api/...` | 禁用 `context.functions.fetch`、`window.tiana.*` 或假设前缀被剥离 |
| 前端登录与登出 | `./_tiana/session` / `window.tiana.*` | `GET /_tiana/auth/me`、`GET /_tiana/auth/login?next=...`、`POST /_tiana/auth/logout`（自动写入 `__Host-app_session` Cookie） | 禁用 `./_tiana/session` 或手写控制台登录跳转 |
| 后端用户鉴权 | `function.CallerFromRequest(r)` / `caller.IsAppOwner()` | 请求内 `function.ReadConfig()` 读 `TIANA_WEB_ID`（**短 `data.id`，不含 `web-` 前缀**）+ `sdk-go/tianaauth` 离线验签 | 禁用 `function.CallerFromRequest(r)`、`web-` 前缀 `instance_id` 或只在 `main()` 缓存配置 |
| 直连 SQLite（无 Function） | `window.tiana.connection()` | 同源 `POST /_tiana/db/v3/pipeline`（Worker Secret 注入 `TIANA_DB_TOKEN`） | 禁把 SQLite Token 写入前端源码或只依赖 `window.tiana.connection()` |

---

## 第一步：WebApp 公网适配与按需认证改造

准备把已有（或新建）的 WebApp 部署到公网时，先核对以下三项改造，不要原封不动直接上公网：

### 1. 静态 / SPA 入口改造
- 确认构建产物是独立静态目录（根目录必须有真实 `index.html`），资源引用使用相对路径或标准绝对路径，路由推荐 Hash 路由或标准 History SPA 路由（Cloudflare Worker Shell 对无扩展名路径自动 fallback 到 `/index.html`）。
- 清除对 Tiana Console/Site 专属内置登录态、小程序桥或仅空间内部可见 API 的强依赖。

### 2. 数据与接口层选择（不强制改 Function）
- **纯静态/无状态页面**：无需后端 Function，也无需 SQLite 代理。
- **原本直连 SQLite 的轻量应用（无需后端 Function 改造）**：Edge Worker Shell 会自动为当前 WebApp 绑定的 SQLite 实例（`database_instance_id`）挂载同源代理 **`/_tiana/db`**（Endpoint Token 保存在 Cloudflare Secret `TIANA_DB_TOKEN`，严禁将数据库凭据写进前端源码）：
  - 前端直接向同源 `POST /_tiana/db/v3/pipeline` 发送标准 Hrana v3 JSON 请求即可，也可同时保留 `window.tiana?.connection()` 分支以便随时切回 Tiana Site 托管；
  - 执行 `tiana web hosting set WEB_ID --mode cloudflare` 或 `tiana web cf install-entry WEB_ID` 时会自动刷新绑定数据库代理配置，无需额外新建 Function。
  - **边界提示**：直连代理 `/_tiana/db` 面向全站点共享同一套数据库凭据，不包含按用户行级隔离或写入权限校验。
  - **最小 `/_tiana/db/v3/pipeline` 请求示例**（Hrana v3 JSON；注意 `integer` 绑定值的 `value` 为十进制字符串）：
    ```json
    POST /_tiana/db/v3/pipeline
    Content-Type: application/json

    {
      "requests": [
        {
          "type": "execute",
          "stmt": {
            "sql": "SELECT id, title FROM items WHERE id = ?",
            "args": [{ "type": "integer", "value": "1" }]
          }
        },
        { "type": "close" }
      ]
    }
    ```
- **需要用户数据隔离、服务端写鉴权或私有业务逻辑的应用**：严禁依赖直连代理承担多租户隔离，应使用 `tiana-function` 创建并发布 Go 后端服务（在后端通过 `tianaauth` + `tiana-sqlite` 校验身份后读写 SQLite），将 Function 绑定到 WebApp，并把前端请求改为同源 `/api/...`，再通过 `tiana web cf install-entry WEB_ID --proxy-route /api=FUNCTION_ID` 配置反代。

### 3. 按需接入内置 Tiana 登录（Built-In Tiana Login）

内置 Tiana 登录在部署到 Cloudflare 托管时**默认开启**（`tiana_login_enabled = true`），按业务需要选择是否接入登录校验，避免全站强加登录门禁或全站裸奔写接口：
- **公开只读展示站点 / 无需区分用户的公共工具**：前端不调用 `/_tiana/auth/login`、后端不启用 `tianaauth.RequireUser` 即可保持公开访问（如需在网关层禁用 `/_tiana/auth/login`，可显式传 `--tiana-login=false`）。
- **需要用户身份、个人数据隔离、后台管理或受限写操作**：直接使用默认开启的内置登录，按下面前后端约定接入：

#### 前端接入（标准浏览器 `fetch`，同源 zero-config）
Worker Shell 在同源下挂有内置认证接口：
- `GET /__tiana_runtime.json`：返回 `{ web_id, mgr_base_url, tiana_login_enabled, auth_token_export, auth_endpoints }`，据此判断是否开启登录与登录入口。
- `GET /_tiana/auth/me`：返回 `200 JSON`，未登录为 `{ "logged_in": false }`，已登录为 `{ "logged_in": true, "principal_id": "...", "exp": 173... }`。
- `GET /_tiana/auth/login?next=<path>`：整页跳转发起 PKCE 登录确认（`/oauth/cf-web-consent`）；回调后在当前 `*.pages.dev`（或自定义域）种下 `HttpOnly; Secure; SameSite=Lax` 的 Host-Only Cookie `__Host-app_session`。
- `POST /_tiana/auth/logout`：退出登录并清理会话 Cookie。
- 调用同源 `/api/...` 时浏览器**自动携带 `__Host-app_session` Cookie**；只有在**前端需要跨域直连 Function URL** 的特殊场景才打开 `--auth-token-export`，再通过 `GET /_tiana/auth/token` 取回 compact token 并放入 `Authorization` 之外的 `X-App-Session` 请求头。

#### 后端 Go Function 验签（`github.com/tianacloud/sdk-go/tianaauth`）
- 在 Function 参数配置中写入明文参数 `TIANA_WEB_ID`，值**必须是 `web create` 返回的短 `data.id`（例如 `g5o4ufp3iwde`，不含 `web-` 前缀）**；**严禁填写 `instance_id`（`web-xxx`）**，否则 `tianaauth` 会因 `web_id` 不匹配返回 `401`。
- Function 运行时请在 HTTP handler / middleware **每次请求内**通过 `function.ReadConfig()` + `params.Get("TIANA_WEB_ID")` 读取该参数（不要只在 `main()` 启动时读取一次并缓存，这样参数更新无需重新编译即可生效；也不要用 `os.Getenv("TIANA_WEB_ID")`），再使用 `tianaauth.RequireUser(webID, mux)` 或 `tianaauth.New` + `Middleware` 离线验证签名、过期与 `web_id` 归属，并从 `tianaauth.PrincipalID(r.Context())` / `tianaauth.FromContext(r.Context())` 读取已认证 `principal_id` 作为数据归属键。具体代码见 `tiana-function` 的 `go-backend.md`。

---

## 第二步：引导用户连接 Cloudflare 账号（AI 主动编排）

Cloudflare 账号连接归属于当前 Tiana 空间（同空间多个 WebApp 复用，可在 Console「空间管理 → 托管配置」（`/console/spaces?tab=cloudflare`）或 WebApp 详情页「分享 → 公网部署」（`/console/web/{web_id}?tab=templates`）管理）。Agent 执行发布前后需主动检查并引导连接，不要在遇到未绑定错误时直接退出：

1. 先检查绑定状态：
   ```sh
   tiana cf status --json
   ```
2. 若 `connected: false` 或 `needs_reauth: true`（或后续执行 `tiana web hosting set ... --mode cloudflare --json` 返回 **退出码 `3` 且错误码 `CF_NOT_CONNECTED`**）：
   - `tiana web hosting set WEB_ID --mode cloudflare --json` 会**自动发起 CLI OAuth 交接事务**并返回：
     - `data.handoff_url`（浏览器授权链接）
     - `data.tx_id`（交接事务 ID）
   - 若尚未进入部署阶段、需要提前发起绑定，可执行 `tiana cf connect --start --no-open --json` 获取同样结构；
   - **把 `handoff_url` 直接展示给用户**，请用户在浏览器中打开并登录 Cloudflare 完成 OAuth 授权（如果用户还没有 Cloudflare 账号，直接引导用户在跳转后的 Cloudflare 页面免费注册并同意授权；如包含多个 Account，网页会提示勾选其中一个）；
   - 用户回复授权完成后，轮询确认终态：
     ```sh
     tiana cf connect --tx-id TX_ID --json
     ```
     确认 `status == "bound"`（退出码 `0`）后继续执行部署；若仍为 `pending` 或 `needs_selection`（退出码 `3`），提示用户完成页面最后一步确认后重试查询。
3. 也可随时管理连接：
   ```sh
   tiana cf disconnect --json
   ```

---

## 第三步：构建、发布并部署 Cloudflare Pages 入口

按顺序执行：

```sh
# 1. 创建（若尚未创建）并发布构建目录 DIST_DIR（确保包含 index.html）
# - 纯静态 / 仅后端 Function（Web 不直连 SQLite）：
tiana web create "我的站点" --json
# - 新建直连 SQLite 的公网应用（传 --database-instance-id 时服务端要求同步指定 .js/.mjs --entry，
#   并在 Vite/构建配置中保留 assets/app.js 产物与 index.html 共存）：
tiana web create "我的站点" --entry assets/app.js --database-instance-id SQLITE_ID --json

tiana web publish WEB_ID --dir DIST_DIR --json
tiana web status WEB_ID --json   # 确认已运行且存在可服务的 index.html

# 2. 若有后端 Function：确认已在 WebApp 上绑定 Function（tiana web functions ...）

# 3. 启用 / 部署 Cloudflare Pages 托管（未连 CF 时交互模式自动打开浏览器并等完成后续接，--json 模式按第二步返回 tx_id）
tiana web hosting set WEB_ID --mode cloudflare --json

# 4. 如需绑定后端 Function 反代路由，安装 / 更新 Worker Shell 入口（内置登录默认开启，按需传 --tiana-login=false 关闭）
tiana web cf install-entry WEB_ID \
  --proxy-route /api=FUNCTION_INSTANCE_ID \
  --json
```

常用补充参数与运维命令：

```sh
# 跨域直连场景按需开启前端读取 token 接口 /_tiana/auth/token
tiana web cf install-entry WEB_ID --proxy-route /api=FUNCTION_INSTANCE_ID --auth-token-export --json

# 清空已有反代路由（改为纯静态托管）
tiana web cf install-entry WEB_ID --clear-proxy-routes --json

# 切回 Tiana Site 内部托管
tiana web hosting set WEB_ID --mode tiana_site --json
```

说明：
- `--proxy-route PREFIX=FUNCTION_ID` 可重复传入（如同时传 `/api=fn_1`、`/api/ai=fn_2`，按路径段最长前缀匹配）；省略该参数时保留已有路由配置。
- 安装或更新入口成功后，向用户交付返回的 `production_url`（`https://<subdomain>.pages.dev`），并完成真实访问验收（静态首页返回 `200`、反代 API 正常响应、开启登录时验证匿名访问受保护 API 返回 `401` 而登录后正常）。
