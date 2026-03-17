# 🎬 NoteBookLM Video Factory / NoteBookLM 短视频工厂

<div align="center">

**🚀 One-Click Batch Short Video Generation Powered by Google NotebookLM AI**

**🚀 基于 Google NotebookLM AI 的一键批量短视频生成工具**

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![NotebookLM](https://img.shields.io/badge/NotebookLM-Enabled-green.svg)](https://notebooklm.google.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](#license)

</div>

---

## 📖 Overview / 简介

**English:**

NoteBookLM Video Factory is an automated tool that transforms your source materials into viral short videos using Google NotebookLM's AI capabilities. Simply drop your PDF files into the VideoTopic folder, and watch as the AI analyzes, generates engaging topics, creates videos, and downloads them automatically.

**中文:**

NoteBookLM 短视频工厂是一个自动化工具，利用 Google NotebookLM 的 AI 能力将您的来源资料转化为爆款短视频。只需将 PDF 文件放入 VideoTopic 文件夹，即可观看 AI 分析、生成吸引人的主题、创建视频并自动下载。

---

## ✨ Features / 功能特性

| Feature | Description |
|---------|-------------|
| 🔄 **One-Click Automation** | Drop files → Get videos |
| 🧠 **AI Topic Analysis** | Expert-level content extraction with thinking models |
| 📊 **Batch Processing** | Multiple notebooks, multiple videos |
| ⬇️ **Auto Download** | Completed videos download automatically |
| 🔔 **WeChat Notifications** | Real-time progress updates |
| 🔁 **Resume Support** | Continue from where you left off |
| 🌐 **US Network Detection** | Ensures optimal connectivity |

| 功能 | 描述 |
|------|------|
| 🔄 **一键自动化** | 放入文件 → 获取视频 |
| 🧠 **AI 主题分析** | 专家级内容提取，包含思维模型分析 |
| 📊 **批量处理** | 多个笔记本，多个视频 |
| ⬇️ **自动下载** | 完成的视频自动下载 |
| 🔔 **微信通知** | 实时进度更新 |
| 🔁 **断点续传** | 从中断处继续 |
| 🌐 **美国网络检测** | 确保最佳连接 |

---

## 🚀 Quick Start / 快速开始

### Prerequisites / 前置条件

- Python 3.11+
- Google Account with NotebookLM access
- US network connection (required for optimal performance)

### Installation / 安装

```bash
# Clone the repository
git clone https://github.com/your-username/notebooklm-video-factory.git
cd notebooklm-video-factory

# Install dependencies
pip install rich notebooklm-py playwright

# Install Playwright browser
playwright install chromium
```

### Configuration / 配置

Copy `config.ini.example` to `config.ini` and edit:

```ini
[视频生成]
# Maximum videos per notebook (1-50)
每笔记本最大视频数 = 10

# Video generation timeout (seconds)
生成超时 = 3600

# Check interval (seconds)
检查间隔 = 30

# Default language (zh=Chinese, en=English)
默认语言 = zh

# Default format (EXPLAINER/BRIEF)
默认格式 = EXPLAINER

[主题分析]
# Expert thinking models to extract
专家思维模型 = 第一性原理,逆向思维,系统思考,MECE原则,金字塔原理

# Divergence analysis method
分歧分析方法 = 最强论据,根源分析,假设对比

# Keywords for topic selection
关键词过滤 = EPC,总承包,工程
```

### Authentication / 认证

```bash
# First-time setup: Authenticate with NotebookLM
python quick_auth.py
```

This opens a browser for Google login. After authentication, the session is saved for future use.

### Run / 运行

```bash
# Normal run (with resume support)
python main.py

# Fresh start (ignore previous state)
python main.py --no-resume
```

---

## 📁 Project Structure / 项目结构

```
notebooklm-video-factory/
├── main.py                 # Main entry point / 主入口
├── quick_auth.py           # Authentication helper / 认证助手
├── config.ini              # Configuration file / 配置文件
├── src/
│   ├── video_orchestrator.py   # Core video generation logic / 核心视频生成逻辑
│   ├── notebook_client.py     # NotebookLM API wrapper / NotebookLM API 封装
│   ├── config.py              # Configuration management / 配置管理
│   ├── notify.py              # Notification system / 通知系统
│   └── utils.py               # Utility functions / 工具函数
├── VideoTopic/              # Source materials folder / 来源资料文件夹
│   └── YourTopic/            # Each subfolder = one notebook / 每个子文件夹 = 一个笔记本
│       └── *.pdf              # Source PDF files / 来源 PDF 文件
├── Downloads/               # Output videos folder / 输出视频文件夹
└── .auth/                   # Authentication data / 认证数据
    └── storage_state.json    # Browser session / 浏览器会话
```

---

## ⚙️ Configuration Options / 配置选项

### Video Generation / 视频生成

| Option | Description | Default |
|--------|-------------|---------|
| `每笔记本最大视频数` | Max videos per notebook | 10 |
| `生成超时` | Generation timeout (seconds) | 3600 |
| `检查间隔` | Status check interval (seconds) | 30 |
| `默认语言` | Video language | zh |
| `默认格式` | Video format (EXPLAINER/BRIEF) | EXPLAINER |

### Topic Analysis / 主题分析

| Option | Description | Default |
|--------|-------------|---------|
| `专家思维模型` | Thinking models to extract | 第一性原理,逆向思维... |
| `分歧分析方法` | Divergence analysis method | 最强论据,根源分析 |
| `关键词过滤` | Keywords for topic selection | EPC,总承包,工程 |

### Network Detection / 网络检测

| Option | Description | Default |
|--------|-------------|---------|
| `网络检测超时` | Network check timeout (seconds) | 10 |
| `美国网络检测URL` | URL to check for US network | https://www.google.com |

---

## 🎯 Video Generation Flow / 视频生成流程

```
┌─────────────────┐
│   Step 0: US    │
│   Network Check  │──────────► STOP if not US network
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Step 1: Auth  │
│   Verification  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Step 2: Create│
│   Notebooks      │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Step 3: Upload│
│   Sources        │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Step 4: Monitor│
│   Processing      │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Step 5: Config │
│   AI Chat         │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Step 6: Analyze│
│   Expert Thinking│
│   & Divergences   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Step 7: Generate│
│   Videos          │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Step 8: Download│
│   Videos          │
└─────────────────┘
```

---

## 🧠 AI Topic Analysis / AI 主题分析

The tool extracts **expert thinking models** and **divergence points** from your source materials:

### Thinking Models Extracted / 提取的思维模型

- **First Principles / 第一性原理**: Break down complex problems
- **Reverse Thinking / 逆向思维**: Challenge assumptions
- **Systems Thinking / 系统思考**: See interconnected parts
- **MECE Principle / MECE原则**: Mutually exclusive, collectively exhaustive
- **Pyramid Principle / 金字塔原理**: Structure from top-down

### Divergence Analysis / 分歧分析

- **Strongest Arguments / 最强论据**: Each expert's best evidence
- **Root Cause Analysis / 根源分析**: Why experts disagree
- **Assumption Comparison / 假设对比**: Different underlying assumptions

---

## 🔔 Notifications / 通知

Configure WeChat webhook for real-time progress updates:

```ini
[通知设置]
企业微信Webhook = https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=YOUR_KEY
```

---

## 🤝 Contributing / 贡献

Contributions are welcome! Please feel free to submit a Pull Request.

欢迎贡献！ 请随时提交 Pull Request。

1. Fork the repository
2. Create feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Open Pull Request

---

## 📄 License / 许可证

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

本项目采用 MIT 许可证 - 详情请参阅 [LICENSE](LICENSE) 文件。

---

## 🙏 Acknowledgments / 致谢

- [Google NotebookLM](https://notebooklm.google.com/) - AI-powered research assistant
- [notebooklm-py](https://github.com/nickcabatista/notebooklm-py) - Python client library
- [Rich](https://github.com/Textualize/rich) - Beautiful terminal formatting

---

## ⚠️ Disclaimer / 免责声明

This tool uses unofficial NotebookLM APIs for educational and productivity purposes. Please ensure you have the right to use and distribute any content generated from your source materials.

此工具使用非官方 NotebookLM API 用于教育和生产力目的。 请确保您有权使用和分发从来源材料生成的任何内容。

**Note: US network connection is required for optimal performance. The tool will check network connectivity at startup and may stop if not connected to US network.**

**注意： 需要美国网络连接以获得最佳性能。 工具将在启动时检查网络连接，如果未连接到美国网络可能会停止运行。**

---

<div align="center">
Made with ❤️ by NoteBookLM Video Factory Team

如有问题或建议，欢迎提交 Issue / For issues or suggestions, please submit an Issue
</div>
