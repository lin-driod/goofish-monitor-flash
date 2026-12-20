# goodfish-monitor-flash

**Xianyu (闲鱼) product monitor · lightweight enhanced fork** — based on [Usagi-org/ai-goofish-monitor](https://github.com/Usagi-org/ai-goofish-monitor).

Playwright + AI multi-task real-time Xianyu monitoring with a full web management interface.

[中文](README.md) | [English] | [Full changelog](CHANGES.md)

---

## ✨ Why this fork (vs. ai-goofish-monitor)

> The upstream project is excellent. This fork fixes the issues I hit in daily use and adds a few practical features.
> See [CHANGES.md](CHANGES.md) for the full diff.

### 🔍 Monitoring experience

- **Automatic price refresh** — when an already-seen item shows up again with a new price, the card price is updated (upstream keeps the first-seen price).
- **One-click expired-item scan** — a 「扫描失效」 button checks each active item (sold / delisted) and marks it expired: **grayscale card + "卖掉了" stamp + auto-sink to the bottom**.
- **Publish-time window filter** — items outside the "new publish" window (default 12h, configurable) are filtered before opening detail pages, saving requests and time.

### 👤 Accounts & risk control

- **Account login status check** — one button per account: 🟢 valid / 🔴 expired / 🟡 unknown.
- **Better rotation rules** (configurable in settings):
  - login expired → **switch account immediately**, no retry with the same account;
  - risk control / rate limit → retry the same account up to 2 times, then switch.
- **Fixed swallowed risk-control error** — upstream caught `RiskControlError` in an inner `except Exception`, so the same account kept hitting risk control repeatedly; this fork re-raises it to the rotation loop.
- **Fixed rotation switch bouncing back** — the settings toggle didn't persist (`v-model:checked` was wrong).

### 📱 Notifications

- **Clickable links** — both "mobile / desktop link" lines render as **点击跳转** hyperlinks (mobile opens Xianyu app, desktop opens the web page).
- **Value score** — the push shows the AI value score next to the price, e.g. `价格: ¥504  推荐指数: 75%`.
- Desktop links are shortened to `https://www.goofish.com/item?id=xxx` (tracking params stripped).

### 🖥️ Runs on low-spec machines

- Playwright operation timeouts raised **20–60s → 200s**.
- `BROWSER_CHANNEL=headless-shell` support: use Playwright's lightweight headless shell (less memory, faster start).

### 🧩 Other polish

- Result card: mobile uses sharexy link (opens Xianyu app), added "copy link" button, shows publish time.
- All differences tracked in [CHANGES.md](CHANGES.md).

---

## 🚀 Quick start

### Docker

```bash
git clone https://github.com/lin-driod/goodfish-monitor-flash && cd goodfish-monitor-flash
cp .env.example .env
vim .env
docker compose up -d
docker compose logs -f app
```

### Local / development

Requirements: Python 3.10+, Node.js + npm, Playwright CLI + Chromium.

```bash
git clone https://github.com/lin-driod/goodfish-monitor-flash && cd goodfish-monitor-flash
cp .env.example .env
vim .env
./start.sh
# or: python -m src.app
```

- Default web UI: `http://127.0.0.1:8000`
- For full documentation (configuration, Web UI guide, Windows one-click deploy), see the [upstream README](https://github.com/Usagi-org/ai-goofish-monitor/blob/master/README_EN.md).

### Key configuration (excerpt)

| Variable | Description |
|---|---|
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL_NAME` | AI model access (required) |
| `WEB_USERNAME` / `WEB_PASSWORD` | Web UI login (default `admin/admin123`, change it) |
| `PUSHPLUS_TOKEN` / `PUSHPLUS_TOPIC` | PushPlus push (supports the new hyperlink style) |
| `ACCOUNT_ROTATION_ENABLED` / `ACCOUNT_ROTATION_MODE` | Account rotation (`on_failure` = rotate after failure) |
| `ACCOUNT_ROTATION_RETRY_LIMIT` | Retries per account on risk control (default 2) |
| `BROWSER_CHANNEL` | `headless-shell` = lightweight headless shell |
| `RUN_HEADLESS` | Run headless |

---

## 🔄 Syncing with upstream

```bash
git fetch upstream
git log --oneline HEAD..upstream/master
git rebase upstream/master    # or: git merge upstream/master
```

If you cloned this repo without an `upstream` remote:

```bash
git remote add upstream https://github.com/Usagi-org/ai-goofish-monitor.git
```

---

## 📄 License

- Modifications and additions in this fork: **Apache License 2.0** → [LICENSE](LICENSE)
- Upstream ai-goofish-monitor: **MIT License** (Copyright (c) 2025 dingyufei615) → preserved in [LICENSE-MIT](LICENSE-MIT)
- Attribution → [NOTICE](NOTICE)

---

## 💛 Credits

**Special thanks to the original author [dingyufei615](https://github.com/dingyufei615) and [Usagi-org/ai-goofish-monitor](https://github.com/Usagi-org/ai-goofish-monitor)** — this excellent open-source project is the foundation of everything here.

Also thanks to the projects and community mentioned in the upstream README:

- [superboyyy/xianyu_spider](https://github.com/superboyyy/xianyu_spider)
- [LinuxDo](https://linux.do/) community
- ClaudeCode / Gemini / Codex and other model tools

---

## ⚠️ Disclaimer

For learning and technical research only. Respect Xianyu's terms of service and avoid excessively frequent requests.
See [DISCLAIMER.md](DISCLAIMER.md).

---

## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=lin-driod/goodfish-monitor-flash&type=Date)](https://www.star-history.com/#lin-driod/goodfish-monitor-flash&Date)