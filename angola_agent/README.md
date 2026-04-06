# Angola Newspaper Agent

每日自动读取《安哥拉日报》在线版，筛选石油天然气行业招投标信息，并发送中文简报到指定邮箱。

## 功能

| 步骤 | 说明 |
|------|------|
| 登录 | 自动登录 jornaldeangola.ao，找到"LER O JORNAL"按钮进入当日版面 |
| 抓取 | 逐页截图，提取DOM文本 |
| 预筛选 | 关键词匹配快速过滤（无API费用）|
| OCR+翻译 | 用GPT-4o Vision（或Gemini）对截图做OCR，识别招标广告（图片格式），翻译成中文 |
| 发邮件 | 将截图+中文译文发送至 wen.jing@profundoqfz.com |
| 调度 | 每天北京时间16:00执行，若当天版面未更新则2小时后重试一次 |

## 环境变量

在运行前设置以下环境变量（**切勿硬编码密码**）：

```bash
# 报纸账号密码
export ANGOLA_NEWSPAPER_LOGIN="jade.wenjing@gmail.com"
export ANGOLA_NEWSPAPER_PASSWORD="your_password_here"

# LLM后端 (openai 或 gemini，默认 openai)
export TRANSLATION_BACKEND="openai"
export OPENAI_API_KEY="sk-..."
# 或者 Gemini:
# export TRANSLATION_BACKEND="gemini"
# export GEMINI_API_KEY="AIza..."

# 发件邮箱配置 (建议用 Gmail App Password 或专用邮件服务)
export EMAIL_SENDER="your_sender@gmail.com"
export EMAIL_SENDER_PASSWORD="your_app_password"
export EMAIL_RECIPIENT="wen.jing@profundoqfz.com"   # 默认值，可覆盖
export SMTP_HOST="smtp.gmail.com"                    # 默认值
export SMTP_PORT="587"                               # 默认值

# (可选) 额外关键词，逗号分隔
export KEYWORDS_EXTRA="BLOCK 15,BLOCK 17,Cabinda"
```

## 安装

```bash
cd angola_agent
pip install -r requirements.txt
playwright install chromium
```

## 运行

```bash
# 启动调度器（长期运行，推荐用 systemd / Docker / PM2 管理）
python -m angola_agent.main

# 立即执行一次（测试用）
python -m angola_agent.main --now

# 立即执行一次（以"重试"模式）
python -m angola_agent.main --now --retry
```

## Docker 快速启动

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY angola_agent/ ./angola_agent/
RUN pip install -r angola_agent/requirements.txt && \
    playwright install --with-deps chromium
CMD ["python", "-m", "angola_agent.main"]
```

```bash
docker build -t angola-agent .
docker run -d \
  -e ANGOLA_NEWSPAPER_PASSWORD="..." \
  -e OPENAI_API_KEY="..." \
  -e EMAIL_SENDER="..." \
  -e EMAIL_SENDER_PASSWORD="..." \
  angola-agent
```

## 架构说明

```
angola_agent/
├── config.py          # 所有配置，从环境变量读取
├── scraper.py         # Playwright登录+截图
├── keyword_filter.py  # 关键词快速预筛选
├── ocr_translate.py   # GPT-4o/Gemini OCR+翻译
├── email_sender.py    # SMTP发送HTML简报
├── scheduler.py       # APScheduler调度
├── main.py            # 命令行入口
└── requirements.txt
```

## 关键词列表

内置关键词涵盖：
- 行业词汇：petróleo, gás, hidrocarbonetos, perfuração, plataforma, FPSO, LNG…
- 采购词汇：concurso público, licitação, contratação, prestação de serviços…
- 重点公司：Sonangol, TotalEnergies, BP Angola, ENI, Chevron, ANPG…

可通过 `KEYWORDS_EXTRA` 环境变量追加自定义关键词。

## 注意事项

- 报纸网站结构可能随时更新，若登录失败或找不到"LER O JORNAL"按钮，请检查 `scraper.py` 中的选择器。
- 建议使用专用发件邮箱（Gmail需开启"应用专用密码"）。
- GPT-4o Vision 每页约消耗 1000-2000 tokens，成本约 $0.005-0.01/页，请留意用量。
