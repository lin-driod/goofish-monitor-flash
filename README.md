# goodfish-monitor-flash

**闲鱼商品监控 · 轻量增强版** —— 基于 [Usagi-org/ai-goofish-monitor](https://github.com/Usagi-org/ai-goofish-monitor) 的个人自用 fork。

Playwright + AI 的闲鱼多任务实时监控，带完整 Web 管理界面。

[中文](README.md) | [English](README_EN.md) | [全部改动记录](CHANGES.md)

---

## ✨ 相比 ai-goofish-monitor 的优势

> 上游项目本身非常优秀，这个分支是把「日常自用」中踩过的坑都修了一遍、顺手加了几个实用功能。
> 完整差异见 [CHANGES.md](CHANGES.md)。

### 🔍 监控体验

- **价格自动刷新**：已收录商品再次被扫到时，如果价格变了，卡片价自动同步更新（原版停在首次收录的价格）。
- **一键失效扫描**：结果页点「扫描失效」，逐个检查商品是否已售出/下架 → 失效的卡片**变灰 + 「卖掉了」印章 + 自动沉底**，列表不再躺尸。
- **发布时间窗口过滤**：抓取时按「新发布」窗口（默认 12 小时，可配置）先过滤，超窗的商品不再打开详情页，省下大量请求与时间。

### 👤 账号与风控

- **账号登录状态检测**：账号管理页一键「检测登录」，🟢 有效 / 🔴 失效 / 🟡 未知，不用盲跑。
- **更合理的轮换规则**（可在设置里调）：
  - 登录失效 → **立即切号**，同号不再重试；
  - 风控 / 限流 → 同一账号试 2 次仍失败才切号，两次之间有短暂冷却。
- **修复「风控异常被吞」的 bug**：原版遇到风控后异常被内层 `except` 吃掉，同一个号会连续撞多次风控；本版风控立即中断并交给轮换逻辑。
- **修复轮换开关保存后弹回**：设置页「账号轮换」开关之前打不开（`v-model:checked` 写错）。

### 📱 通知推送

- **链接超链接化**：「手机端链接 / 电脑端链接」显示为 **点击跳转**（手机点开直接唤起闲鱼 App，电脑点开是商品网页）。
- **推荐指数**：推送价格旁边带上 AI 的推荐指数，例如 `价格: ¥504  推荐指数: 75%`。
- 电脑端链接自动截短为 `https://www.goofish.com/item?id=xxx`（去掉一长串追踪参数）。

### 🖥️ 低配机器也能跑

- Playwright 各类操作超时 **20–60s → 200s**，低配服务器 + 慢网络不轻易超时。
- 支持 `BROWSER_CHANNEL=headless-shell`：使用 Playwright 轻量 headless shell，比完整 Chromium 更省内存、启动更快。

### 🧩 其他小打磨

- 结果卡片：移动端使用 sharexy 链接（唤起闲鱼 App）、新增「复制链接」按钮、显示发布时间。
- 所有差异持续记录在 [CHANGES.md](CHANGES.md)。

---

## 🚀 快速开始

### Docker 部署

```bash
git clone https://github.com/lin-driod/goodfish-monitor-flash && cd goodfish-monitor-flash
cp .env.example .env
vim .env
docker compose up -d
docker compose logs -f app
```

### 本地 / 开发

环境要求：Python 3.10+、Node.js + npm、Playwright CLI 与 Chromium。

```bash
git clone https://github.com/lin-driod/goodfish-monitor-flash && cd goodfish-monitor-flash
cp .env.example .env
vim .env
./start.sh
# 或手动：python -m src.app
```

- 默认 Web UI：`http://127.0.0.1:8000`
- 详细配置项、Web UI 说明、Windows 一键部署等完整文档：见 [上游 README](https://github.com/Usagi-org/ai-goofish-monitor/blob/master/README.md)

### 常用配置（节选）

| 变量 | 说明 |
|---|---|
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL_NAME` | AI 模型接入（必填） |
| `WEB_USERNAME` / `WEB_PASSWORD` | Web UI 登录账号密码（默认 `admin/admin123`，请修改） |
| `PUSHPLUS_TOKEN` / `PUSHPLUS_TOPIC` | PushPlus 推送（本版支持超链接样式） |
| `ACCOUNT_ROTATION_ENABLED` / `ACCOUNT_ROTATION_MODE` | 账号轮换（`on_failure` = 失败后轮换） |
| `ACCOUNT_ROTATION_RETRY_LIMIT` | 同一账号风控重试次数（默认 2） |
| `BROWSER_CHANNEL` | `headless-shell` = 使用轻量 headless shell |
| `RUN_HEADLESS` | 是否无头运行 |

---

## 🔄 与上游同步

```bash
git fetch upstream                                  # 上游仓库已添加为 upstream remote
git log --oneline HEAD..upstream/master             # 看上游有没有新提交
git rebase upstream/master                          # 或 git merge upstream/master
```

如果 clone 的是本仓库而没有 `upstream` remote：

```bash
git remote add upstream https://github.com/Usagi-org/ai-goofish-monitor.git
```

---

## 📄 许可证

- 本分支的修改与新增：**Apache License 2.0** → [LICENSE](LICENSE)
- 上游 ai-goofish-monitor：**MIT License**（Copyright (c) 2025 dingyufei615）→ 原文保留在 [LICENSE-MIT](LICENSE-MIT)
- 署名信息 → [NOTICE](NOTICE)

---

## 💛 致谢

**特别感谢原作者 [dingyufei615](https://github.com/dingyufei615) 与 [Usagi-org/ai-goofish-monitor](https://github.com/Usagi-org/ai-goofish-monitor)** ——
这个优秀的开源项目是所有改动的基础。

也感谢上游 README 中提到的参考项目与社区：

- [superboyyy/xianyu_spider](https://github.com/superboyyy/xianyu_spider)
- [LinuxDo](https://linux.do/) 社区
- ClaudeCode / Gemini / Codex 等模型工具

---

## ⚠️ 免责声明

本项目仅供学习和技术研究使用，请遵守闲鱼的用户协议，不要进行过于频繁的请求。
详见 [DISCLAIMER.md](DISCLAIMER.md)。

---

## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=lin-driod/goodfish-monitor-flash&type=Date)](https://www.star-history.com/#lin-driod/goodfish-monitor-flash&Date)
