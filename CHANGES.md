# 改动说明（相对上游 ai-goofish-monitor）

本仓库基于上游 [Usagi-org/ai-goofish-monitor](https://github.com/Usagi-org/ai-goofish-monitor) 的 `e38aacf`（Remove cloud platform announcement from README）继续修改。

上游更新可用 `git fetch upstream` 拉取（原 origin 已改名为 upstream）；本分支自有改动集中列在下面的 commit 中。

---

## 改动一览（按提交顺序）

| # | Commit | 一句话 |
|---|---|---|
| 1 | `chore: 忽略本地临时备份文件（*.bak.*）` | `.gitignore` 增加 `*.bak.*` / `*.bak` 规则 |
| 2 | `feat: 去重命中时同步刷新已存在商品价格（价格刷新 A 方案）` | 已存在商品价格变了会同步更新展示价 |
| 3 | `feat: 结果页一键失效扫描（手动触发）` | 手动「扫描失效」按钮，失效商品变灰+印章+沉底 |
| 4 | `feat: 账号管理页登录状态检测（红绿灯）` | 每个账号可点「检测登录」看绿/红灯 |
| 5 | `feat: 账号轮换规则改造 + 修风控异常被吞的 bug` | 登录失效立即切号；风控/限流两次后再切号 |
| 6 | `feat: 推送消息超链接化 + 标注推荐指数` | 推送里链接显示「点击跳转」，价格旁标推荐指数 |
| 7 | `fix: 轮换设置面板的 Switch 绑定写错，保存后开关弹回` | 开关保存后不再弹回 |
| 8 | `feat: 发布时长过滤 + 超时放宽 + 卡片链接/复制按钮等杂项打磨` | 时间窗过滤、超时放宽、移动端分享链接、复制按钮等 |
| 9 | `fix: 413 图片过大 + 502 max_tokens 过小` | 送 AI 前压缩图片（长边 1280 / JPEG q80）；max_tokens 4000/8192 → 128K |
| 10 | `feat: Cookie 自动续期 + 登录失效微信提醒` | 每轮任务回写 state cookies；登录失效即推 PushPlus |

---

## 各功能详述

### 1. 价格刷新 A 方案（commit `957f623`）

**问题**：去重命中（商品已存在）时只 `continue` 跳过，列表页价格虽变了但卡片价不会更新。

**做法**：
- `src/services/result_storage_service.py` 新增 `refresh_result_item_price(keyword, link_unique_key, price_display)`
  - 按 `link_unique_key` 找到已有记录；价格变化时更新 `price` / `price_display`
  - 同步更新 `raw_json` 中 `商品信息.当前售价` 与 `price_insight.current_price`
- `src/scraper.py` 去重分支调用它，`try/except` 包裹（刷新失败不影响主抓取流程）

**优点**：卡片价始终跟列表页最新价一致，不容易误判「捡漏」。

---

### 2. 结果页一键失效扫描（commit `31286dc`）

**需求**：手动触发一次扫描，把「卖掉了 / 下架」的商品标为失效——**变灰 + 贴「卖掉了」印章 + 自动沉底**。做成手动是用户特意要求的（每次任务都扫容易触发风控）。

**后端**：
- 新增 `src/services/item_status_scan_service.py`
  - 逐个调用 `mtop.taobao.idle.pc.detail`，读 `itemDO.itemStatus`：
    - `0` = 在线；`1` = 卖掉了；其他 = 失效
  - 请求间隔约 1 秒（+0~0.4s 抖动）
  - 遇到风控（`FAIL_SYS_USER_VALIDATE` / `RGV587_ERROR`）或登录失效 → **立刻中止本轮**，不做任何标记
  - `FAIL_SYS_TOKEN_EXOIRED` → 刷新 token 后重试（最多 3 次）
  - 用 `SCAN_STATE` 单例记录进度，供前端轮询
- `src/api/routes/results.py` 新增：
  - `POST /api/results/{filename}/check-status`（后台任务启动，`begin_scan` 防并发）
  - `GET /api/results/{filename}/check-status`（读进度/结果）
- `src/services/result_storage_service.py`：
  - `_decorate_record_visibility`：`expired` 不再算 hidden（`hidden_reason=None`，新增 `_expired` 字段）
  - `load_visible_result_item_ids` 排除 expired（不污染均价）

**前端**：
- `ResultsFilterBar.vue`：加「扫描失效」按钮（扫描中显示 `扫描中 3/17`）
- `useResults.ts`：`startStatusScan` + 1 秒轮询；页面刷新后若扫描还在跑会恢复轮询
- `ResultCard.vue`：
  - `isExpired` 计算属性 → 卡片 `grayscale opacity-70`
  - SVG 圆形印章（双圆环 + 上下弧形 SOLD OUT + 中间「卖掉了」-12° 倾斜）
  - 眼睛按钮对 expired 也能点（可还原）
  - 沉底：复用既有排序 `CASE WHEN status='active' THEN 0 ELSE 1 END`

---

### 3. 账号登录状态检测（commit `a550cfc`）

**需求**：闲鱼登录态可能几小时就掉；账号管理页加按钮检测，有效亮绿灯、失效亮红灯。

**后端**：
- 新增 `src/services/account_login_check_service.py`
  - 调 `mtop.taobao.idlemessage.pc.loginuser.get`
  - `SUCCESS` + userId → `valid`；`FAIL_SYS_SESSION_EXPIRED` → `expired`；其他 → `unknown`
- `src/api/routes/accounts.py` 新增 `POST /api/accounts/{name}/check-login`

**前端**：
- 账号卡片 / 表格每行加「检测登录」按钮
- 状态圆点：⚪ 未测 / 🟢 valid / 🔴 expired / 🟡 unknown
- 点一下显示「检测中…」，回来出结果 + toast

---

### 4. 账号轮换规则改造（commit `233b7fe`）

**新规则（用户拍板）**：
- **登录失效 → 立即切号**（同号不再重试）
- **风控 / 限流 → 同一账号最多尝试 `account_retry_limit` 次（默认 2），两次都失败才切号**
  - 两次尝试之间随机等 5~15 秒
- 轮换预算 = 账号数 × 重试次数（2 个号 × 2 次 = 4 次尝试），用尽即停

**同时修复了一个 bug**：`RiskControlError` 之前被内层 `except Exception` 吞掉（打日志「处理商品详情时发生未知错误」后继续），轮换循环根本看不到风控异常，导致同一个号连续撞 8 次风控。
- 现在 `except (RiskControlError, LoginRequiredError): raise` 直接冒泡
- 补齐错误码：`RGV587`、`FAIL_SYS_TRAFFIC_LIMIT`、`FAIL_SYS_FLOW_CONTROL`、`TOO_FREQUENT`、`FAIL_SYS_FREQUENT`
- 登录失效类：`FAIL_SYS_SESSION_EXPIRED`、`FAIL_SYS_LOGIN`、`SESSION_EXPIRED`

---

### 5. 推送消息超链接化 + 推荐指数（commit `beda6ec`）

**问题**：推送里「手机端链接」「电脑端链接」都是一长串明文 URL，且不能点击。

**做法**：
- `pushplus_client.py` 改用 **html 模板**（原来是 `txt`，txt 不能有超链接）：
  - `<a href="...">点击跳转</a>`（手机端链接 = sharexy 可唤起闲鱼 App；电脑端 = goofish 网页）
  - 原因文本里的 `\n` 转 `<br/>`
- `base.py` 新增 `_shorten_goofish_link()`：把电脑端长链接（带 `referPageArgs` / `trackParamsJson` 等追踪参数）截成 `https://www.goofish.com/item?id=xxx`
- `base.py` `NotificationMessage` 新增 `value_score` 字段
- `item_analysis_dispatcher.py` 把 AI 的 `value_score` 注入通知数据（`推荐指数`），价格行显示 `价格: ¥500  推荐指数: 75%`

**示例**（现在的推送）：
```
价格: ¥504  推荐指数: 75%
原因: 有条件推荐，商品成色如新……
手机端链接: 点击跳转
电脑端链接: 点击跳转
```

---

### 6. 轮换设置开关修复（commit `d25e6b3`）

`RotationSettingsPanel.vue` 里两个 `<Switch>` 原来写成 `v-model:checked`，但项目的 Switch（reka-ui `SwitchRoot`）只认 `modelValue / update:modelValue` → 点击只动了动画、settings 字段没变，保存时提交的还是 `false`，页面一刷新开关就弹回。

改为 `v-model` 后正常。

---

### 7. 杂项打磨（commit `bb54130`）

- **新发布时长过滤** `publish_time_filter.py`：按「新发布」窗口过滤（「最新」= 12 小时，可配置）；过滤前的全量列表仍作为市场行情样本
- **超时放宽**：Playwright 各类操作 20~60s 一律放宽到 200s（服务器低配 + 网络慢时容易超时）
- **headless-shell 支持**：`BROWSER_CHANNEL=headless-shell` → 不指定 channel，用 Playwright 自带轻量 headless shell（低配机器启动快）
- **卡片链接**：移动端用 sharexy 链接唤起闲鱼 App，电脑端保持原详情页；新增「复制链接」按钮；footer 加发布时间
- **i18n** 中英文文案

---

---
### 9. 413 图片过大 + 502 max_tokens 过小
**问题（2026-12-20 日志取证）**：
- **413**：某商品带 8 张图（原图 5760x4320），base64 后请求体 28.9MB / 57.7MB，被上游 SenseNova / 商汤小浣熊网关拒（`inference request payload too large`）。同一商品 13:10、16:14 两轮各 413 四次，AI 分析直接落 `is_recommended=0`。
- **502**：上游返回空回复，报 `the whole output spent on reasoning (the request's limit was 4000/8192 tokens: raise max_tokens ...)`。代码里写死 `ai_handler.py` 4000、`prompt_utils.py` 8192，思考模型 reasoning 吃光额度 → 空回复。

**做法**：
- 新增 `src/services/image_compress.py`：`encode_image_file()` 读图 → 长边缩到 1280 → JPEG q80 → base64；Pillow 缺失 / 压缩失败 / 压完反而更大 时回退原图直传。
  - `.env` 可调：`IMAGE_COMPRESS_ENABLED`（默认 true）、`IMAGE_COMPRESS_MAX_SIDE`（1280）、`IMAGE_COMPRESS_QUALITY`（80）
  - 小图（<250KB）不压，避免越压越大
- `src/ai_handler.py` `encode_image_to_base64()` 与 `src/infrastructure/external/ai_client.py` `AIClient.encode_image()` 都改走压缩
- `src/ai_handler.py` `get_ai_analysis` 加一行日志：`图片已压缩就绪: N 张, base64 共 xxx KB`
- **max_tokens**：`ai_handler.py` 商品分析 4000 → `MAX_ANALYSIS_OUTPUT_TOKENS`（默认 131072，可用 `.env` `AI_ANALYSIS_MAX_OUTPUT_TOKENS` 覆盖）；`ai_client.py` `_call_ai` 默认 4000 → 131072；`prompt_utils.py` `CRITERIA_MAX_OUTPUT_TOKENS` 8192 → 131072
**实测（2026-12-20）**：
- 同款 8 张图：原合计 28.9MB → 压后合计 1.9MB（base64 2.48MB），体积降 93%
- 压后 8 张图直接打 Magpie：**200 OK**，模型正确回答「一件 Lululemon Scuba 杂色骨白半拉链卫衣的实拍及订单图」，证明清晰度够用
- Magpie usage 日志：`in 6062 out 648 up 2.48 MB status 200`
**注意事项**：压缩只作用于「发给 AI 的那份」，磁盘上的原图不动；`IMAGE_COMPRESS_ENABLED=false` 可一键退回原图直传。


---
### 10. Cookie 自动续期 + 登录失效微信提醒

**问题（2026-12-20 定性）**：
- `state/<账号>.json` 是「导出那一刻」的静态快照——`scraper.py` 只把它读进 `storage_state`，**从不回写**。
- 闲鱼在响应里给的 `Set-Cookie`（续期后的 `_m_h5_tk` 等）全被丢掉 → 快照永远停在导出时刻；
  `_m_h5_tk` 本身寿命只有 ~6-9 小时，一过期就掉登录（「隔一天多就得重新导出」的根因）。
- 另外：登录失效时没有任何推送提醒，要等自己去点「检测登录」才知道。

**做法**：
- 新增 `src/services/cookie_sync_service.py`
  - `merge_cookies_into_state()`：把 fresh cookies 写回 state 文件的 `cookies` 数组，**其它字段（env/headers/storage/meta/page）原样保留**；写前备份 `<file>.bak.cookieSync`，原子写（tmp + `os.replace`）。
  - 安全阀：浏览器返回的 cookie 数明显少于旧值（< 旧值的 1/2）时跳过写回，避免趁火打劫把好文件覆盖。
  - `sync_cookies_from_context(state_file, context)`：`context.cookies()` → 写回。
- `src/scraper.py`：`_run_scrape_attempt` 里加 `_attempt_ok` 标志，**只有这一轮正常跑完**（没抛 LoginRequiredError 等）才在 `finally` 里（`browser.close()` 之前）写回；
  成功时打印 `[cookie写回] 已更新 state 文件: <变化的cookie名>`。
- `src/services/account_login_check_service.py`：登录检测返回 valid 时，把 session 里续期后的 cookies 也写回
  （返回里多一个 `cookies_updated` 字段）。
- 新增 `src/services/login_expiry_notifier.py`：登录失效 → 走现有通知渠道（PushPlus 微信）推一条提醒；
  **同账号同一天只推一次**（去重状态存 `logs/login_expiry_notify_state.json`）。
  触发点两处：`POST /api/accounts/{name}/check-login` 返回 expired 时；`scraper.py` 任务循环 `except LoginRequiredError` 时。
- `src/services/scheduler_service.py`：新增每 **60 分钟** 一次的登录状态自动巡检 job
  （`account_login_patrol`），任一账号 expired 立即推通知（不等其它账号）。

**实测（2026-12-20）**：
- `merge_cookies_into_state`：改 `_m_h5_tk` 值 → 返回 `changed=['_m_h5_tk']`，`env/headers/storage` 全保留；再跑一次返回 `changed=[]`（幂等）。
- `POST /api/accounts/13705033295/check-login` → valid，返回 `cookies_updated: 0`。
- 三个账号 check-login 全 valid（13705033295 / 1550590078 / 18259042799）。
- 服务重启后日志：`已注册账号登录状态巡检: 每 60 分钟一次`。

**频率选择理由**：任务约 20 分钟一轮，巡检 60 分钟一次（≈每 3 轮一次），足够发现失效又不频繁打接口。
`_m_h5_tk` 6-9 小时寿命 → 每轮任务回写一次就足够维持滚动续期。

### 10.1 后续修复（commit `acf1568`）
**问题**：登录检测走 requests.Session，只能拿到 name/value/domain/path，
`httpOnly` / `sameSite` / `expires` 会丢；原实现还把 `httpOnly` 强制写成 False。
多次巡检写回后会把 state 文件的 cookie 属性逐步抹掉。

**修复**：`merge_cookies_into_state` 现在会按 cookie 名从旧 state 继承缺失的属性；
`_persist_session_cookies` 不再伪造 `httpOnly`。
实测：模拟登录检测写回后，5 个 httpOnly=True 的 cookie 与 17 个 sameSite 字段全部保留；
再次写回无变化时不落盘，mtime 不动。


---
### 11. 审计修复批次 + 账号自动续期（2026-12-20）

**修复（审计发现）**：
- **expired 商品不再参与去重**：`result_storage_service.load_processed_link_keys`
  SQL 加 `AND status != 'expired'`。以前一键扫描标失效后，商品重新上架也会被永久跳过。
  实测：把一条改成 expired → processed keys 8 → 7（该商品不再被跳过）。
- **AI 思考开关语义写反修复 + 思考强度支持**：
  `src/config.py` 的 `get_ai_request_params` 与 `ai_client.py` 的 `_call_ai` 原来都是
  `if ENABLE_THINKING: enable_thinking=False`（打开思考反而关掉）。
  现在：`ENABLE_THINKING=true` → `enable_thinking: true`；`false` → `false`。
  新增 `AI_THINKING_LEVEL`（`auto` 默认 / `low` / `medium` / `high` / `max`）：
  非 auto 时在 `extra_body.reasoning.effort` 传强度（网关 `group/goodfish-monitor`
  支持 reasoning levels，实测 medium 也 200）。
  `.env` 已把 `ENABLE_THINKING=true`、`AI_THINKING_LEVEL=auto`。
  注：SDK 3.72.0 的 chat.completions.create 不接受顶层 enable_thinking/reasoning，
  必须走 `extra_body`（已实测确认生效、reasoning_tokens 有值）。

**新功能：账号自动续期（账号管理页按钮）**：
- 新增 `src/services/cookie_auto_renew_service.py`：按账号存开关状态
  `logs/cookie_auto_renew.json`；`renew_account_now(name)` 复用 `check_account_login`
  （调 loginuser 接口 + `_persist_session_cookies` 写回 cookie）。
- `scheduler_service.py`：新增 `account_cookie_auto_renew` job，
  `IntervalTrigger(minutes=60)`，只跑「开启了自动续期」的账号，与任务完全脱钩。
- `src/api/routes/accounts.py`：
  - `GET /api/accounts` 每项多返回 `auto_renew` 状态
  - 新增 `POST /api/accounts/{name}/auto-renew` body `{"enabled": true/false}`；
    开启时会立即跑一次续期并返回结果。
- 前端 `AccountsView.vue`（移动端卡片 + 桌面表格都加了）：
  - 按钮「账号自动续期」（点击切换开/关，开启后按钮变高亮）
  - 状态灯：enabled=false 不亮灯；enabled + last_ok=true → 绿灯；last_ok=false → 红灯；
    enabled 且还没跑过 → 黄灯
  - 列表账号名旁也加了同样的灯（仅开启时显示）
- i18n：zh-CN-extra / en-US-extra 新增 `accounts.autoRenew.*`。

**实测**：开 1550590078 → 立即续期 ok（valid，changed 0）→ 灯绿；关 → 灯灭；
伪造不存在账号 → last_ok=false → 红；手动跑调度任务 → `[自动续期] 本轮检查 1 个开启账号` 正常。
测试后状态已清空（logs/cookie_auto_renew.json 恢复 {}）。

## 与上游同步


> **不要**把上游文件直接拷过来覆盖——那会把我们 13 个 commit 的改动全部抹掉。
> 正确做法是 git 三方合并（`git merge upstream/master`）：以分叉基点 `e38aacf` 为基准，
> 上游改的采纳、我们改的保留；只有「同一文件同一行两边都改」才冲突，逐处解即可。

```bash
cd /root/web/ai-goofish

# 1) 拉上游、看差异
git fetch upstream
git log --oneline HEAD..upstream/master      # 上游新增了哪些 commit
git rev-list --count HEAD..upstream/master   # 落后几条
git diff --name-only HEAD upstream/master    # 上游动了哪些文件（和我们 34 个改动文件交叉看冲突风险）

# 2) 先备份（不可省）：tar 打包 + 给当前 HEAD 打 tag
tar czf /root/ai-goofish_backup_preSyncUpstream_<ts>.tar.gz \
  --exclude=ai-goofish/.venv --exclude=ai-goofish/web-ui/node_modules \
  --exclude=ai-goofish/.git --exclude=ai-goofish/logs --exclude=ai-goofish/state ai-goofish
md5sum /root/ai-goofish_backup_preSyncUpstream_<ts>.tar.gz
git tag pre-sync-upstream-<ts>

# 3) 合并（推荐 merge，不用 rebase：我们改得散，rebase 会逐个 commit 撞冲突）
git merge upstream/master          # 冲突就逐处解 -> git add -> git commit；可 git merge --abort 反悔
# 若上游是大改（重写 UI / 改 DB schema / 改接口格式）：先停下评估，必要时只 cherry-pick 某些 commit

# 4) 验证
.venv/bin/python -m py_compile <改过的 py 文件>
systemctl restart ai-goofish && systemctl is-active ai-goofish
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/   # 应 200
# 上游若改了 requirements.txt：.venv/bin/pip install -r requirements.txt
# 上游若改了 web-ui：cd web-ui && npm install && npm run build

# 5) 推送
git push origin master
```

**合并后要回归验证的我们的功能**：价格刷新、结果页失效扫描、登录状态检测、账号轮换规则、
推送超链接+推荐指数、轮换开关修复、发布时长过滤、图片压缩、max_tokens 128K。

## 一些部署侧的设定（不在 git 内）

- `.env`（已被 gitignore）：`PUSHPLUS_TOKEN`、`PUSHPLUS_TOPIC=yykkyytt`、`ACCOUNT_ROTATION_ENABLED=true`、`ACCOUNT_ROTATION_MODE=on_failure`、
  `ACCOUNT_ROTATION_RETRY_LIMIT=2`、`ACCOUNT_BLACKLIST_TTL=300`、`ACCOUNT_STATE_DIR=state`、`BROWSER_CHANNEL=headless-shell`
- `state/` 两个账号登录态文件（已被 gitignore）
- 系统侧：systemd `ai-goofish.service` + drop-in 限流（CPUQuota=160% / MemoryMax=1280M / MemorySwapMax=0 / IO 限速）
