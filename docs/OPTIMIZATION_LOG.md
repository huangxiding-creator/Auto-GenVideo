# Auto-WriteBook 优化日志

## 优化日期：2026-03-03

## 一、需求概述

根据用户要求，对 Auto-WriteBook 项目进行以下优化：

### 第一轮优化
1. **BookPlan 与 NotebookLM 双向同步**
2. **专著生成两种模式**
3. **Deep Research 优化**
4. **章节撰写前清空 Studio**

### 第二轮优化
1. **报告语言统一为中文（简体）**
2. **章节下载与补全机制**
3. **按目录框架顺序合并所有章节**

### 第三轮优化 - GUI开发
1. **科技感GUI界面**
2. **可视化参数配置**
3. **运行控制和进度显示**
4. **支持脚本模式和GUI模式**

### 第四轮优化 - 成果文件标题规范化
1. **Studio 成果文件标题统一采用目录框架节标题**
2. **修复 Deep Research API 兼容性问题**

### 第五轮优化 - 长时间运行稳定性（v1.5.0）
1. **认证自动刷新机制**
2. **RPC错误重试优化**
3. **断点续传功能**
4. **长时间运行稳定性优化**

### 第六轮优化 - 智能配额管理（v1.6.0）
1. **API配额保护机制**
2. **智能冷却系统**
3. **自适应延迟策略**
4. **增强型错误检测**
5. **实时进度保存**

---

## 二、第一轮优化详情（v1.1.0）

### 1.1 双向同步
新增 `sync_sources()` 方法实现：
- 本地 BookPlan 子文件夹与 NotebookLM 笔记本对应
- 支持三种同步方向：bidirectional/local_to_remote/remote_to_local
- 自动删除孤立文件（远程有但本地没有）
- 基于文件名匹配，跳过已存在的文件

### 1.2 两种生成模式
- **用户命题模式 (user_defined)**: 笔记本名=专著书名
- **自主选题模式 (auto_topic)**: NotebookLM 根据来源自动确定书名

### 1.3 Deep Research 优化
- 只导入研究成果到笔记本来源
- 不导入引用的来源（默认）
- 来源文件总数限制300个
- 达到限制后自动停止补全

### 1.4 清空 Studio
- 章节撰写前清空所有 Studio 成果文件
- 包括目录框架等

---

## 三、第二轮优化详情（v1.2.0）

### 3.1 章节语言设置
- 所有章节生成时明确指定 `language="zh"`
- 提示词中增加"使用中文（简体）撰写"要求

### 3.2 章节下载与补全 (Step 8.5)
新增 `_verify_and_complete_chapters()` 方法：
- 检查每个章节文件是否存在
- 检查章节内容是否过短（< 500字符）
- 自动重新生成遗漏或过短的章节
- 最多重试 3 次

### 3.3 章节合并导出 (Step 9)
更新 `step9_merge_export()` 和 `_create_docx()`：
- 按目录框架顺序合并所有章节
- 统计章节完成情况
- 显示缺失章节警告
- 输出文件大小统计

---

## 四、第三轮优化详情（v1.3.0 - GUI开发）

### 4.1 GUI 架构设计
- 使用 tkinter 构建跨平台 GUI
- 自定义 TechTheme 赛博朋克风格主题
- 笔记本式标签页布局

### 4.2 功能模块
| 模块 | 功能 |
|------|------|
| 基础设置 | 项目目录、NotebookLM配置、生成模式 |
| 内容生成 | 时间设置、字数设置、专著格式 |
| 同步&研究 | 双向同步、Deep Research、文件处理 |
| 通知设置 | 企业微信、QQ邮箱通知 |

### 4.3 控制面板
- 运行/停止按钮
- 实时进度显示
- 统计信息面板
- 日志查看器

### 4.4 新增文件

| 文件 | 说明 |
|------|------|
| `gui/__init__.py` | GUI 模块初始化 |
| `gui/main_window.py` | 主窗口实现（800+ 行） |
| `main.py` | 统一入口，支持脚本/GUI模式 |
| `run_gui.bat` | Windows GUI 启动脚本 |

### 4.5 使用方式
```bash
# 脚本模式（默认）
python main.py
run.bat

# GUI 模式
python main.py --gui
run_gui.bat
```

---

## 五、第四轮优化详情（v1.4.0 - 成果文件标题规范化）

### 5.1 Studio 成果文件标题规范化
修改 `generate_report()` 方法：
- 新增 `title` 参数，支持自定义成果文件标题
- 在提示词中嵌入标题指令，确保 NotebookLM 使用正确的标题
- 标题格式：`{章节序号}.{节标题}` (例如: "4.2.投资决策模式")

### 5.2 orchestrator.py 调用更新
更新 `step8_write_chapters()` 和 `_verify_and_complete_chapters()`：
- 传递 `artifact_title` 参数，使用目录框架节标题
- 同时传递 `language="zh"` 确保中文生成

### 5.3 Deep Research API 兼容性修复
更新 `step7_deep_research()`：
- 添加 API 可用性检查
- 优雅处理 `start_deep` 方法不存在的情况
- 输出友好的提示信息

### 5.4 修改的文件

| 文件 | 变更 |
|------|------|
| `src/notebook_client.py` | `generate_report()` 新增 `title` 参数 |
| `src/orchestrator.py` | 章节撰写时传递规范化的标题 |
| `main.py` | 修复入口方法调用，版本更新至 v1.3.0 |

---

## 六、第五轮优化详情（v1.5.0 - 长时间运行稳定性）

### 6.1 问题分析

对运行日志进行分析后发现以下问题：

1. **认证过期问题**: 运行约7小时后Google认证过期，导致后续操作失败
2. **RPC错误**: "No result found for RPC ID: rLM1Ne" 错误反复出现
3. **章节生成不完整**: 项目只完成48/75章节(64%)，第11-15章未生成

### 6.2 认证自动刷新机制

修改 `notebook_client.py`：
- 新增 `_is_auth_expired_error()` 方法检测认证过期
- 新增 `_check_and_refresh_auth()` 方法定期检查认证状态
- 新增 `_refresh_auth()` 方法自动重新登录
- 设置30分钟检查一次认证状态
- 连续失败5次后自动触发重新认证

```python
# 认证过期检测模式
AUTH_EXPIRED_PATTERNS = [
    "accounts.google.com",
    "ServiceLogin",
    "InteractiveLogin",
    "authentication",
    "expired",
    "unauthorized",
    "re-authenticate",
]
```

### 6.3 RPC错误重试优化

修改 `generate_report()` 方法：
- 新增 `max_retries` 参数，默认3次重试
- 实现指数退避机制（60s, 120s, 180s）
- 对不同类型错误采用不同的等待时间：
  - RPC响应异常: 60秒
  - API速率限制: 120秒
  - API配额错误: 180秒
  - 请求超时: 30秒

### 6.4 断点续传功能

修改 `orchestrator.py`：
- 新增 `_save_state()` 方法保存运行状态到 `.run_state.json`
- 新增 `_load_state()` 方法加载保存的状态
- 新增 `_clear_state()` 方法清除状态文件
- 每个步骤完成后自动保存状态
- 支持用户中断时保存进度
- 新增 `--no-resume` 命令行参数禁用断点续传

状态文件包含：
- 当前步骤
- 已完成步骤
- 所有项目的状态（notebook_id、章节进度等）
- 每个章节的生成状态

### 6.5 修改的文件

| 文件 | 变更 |
|------|------|
| `src/notebook_client.py` | 添加认证自动刷新、RPC错误重试优化 |
| `src/orchestrator.py` | 添加断点续传功能、优化长时间运行稳定性 |
| `main.py` | 添加 `--no-resume` 参数，版本更新至 v1.5.0 |

---

## 六(b)、第六轮优化详情（v1.6.0 - 智能配额管理）

### 6b.1 问题深度分析

基于 Super-Skill 的深度日志分析，发现以下关键问题：

1. **API配额耗尽**: 运行4小时后开始出现大规模RPC失败
2. **错误检测不完整**: 未识别 `GET_NOTEBOOK failed`、`HTTP 502` 等错误模式
3. **连续失败处理不足**: 连续失败后未进入冷却期
4. **重试策略不够智能**: 所有错误使用相同的延迟策略

### 6b.2 API配额保护机制

新增 `QuotaManager` 类：
```python
class QuotaManager:
    def __init__(self, hourly_limit: int = 50, cooldown_minutes: int = 5):
        self.hourly_limit = hourly_limit
        self.cooldown_minutes = cooldown_minutes
        self.requests = []  # 存储请求时间戳

    def record_request(self):  # 记录API请求
    def is_approaching_limit(self) -> bool:  # 检查是否接近限制
    async def wait_if_needed(self):  # 如果需要，等待到下一小时
```

功能：
- 跟踪每小时API调用次数
- 达到80%限制时发出警告
- 达到100%限制时自动等待到下一小时

### 6b.3 智能冷却系统

新增 `_enter_cooldown()` 方法：
- 触发条件：连续失败3次以上、配额错误、429错误
- 冷却时长：3-10分钟（根据错误类型动态调整）
- 冷却期间暂停所有API调用

```python
async def _enter_cooldown(self, reason: str = "", minutes: int = 5):
    """进入冷却期"""
    cooldown_seconds = minutes * 60
    self._global_cooldown_until = time.time() + cooldown_seconds
    logger.warning(f"进入冷却期: {reason}，等待 {minutes} 分钟...")
    await asyncio.sleep(cooldown_seconds)
```

### 6b.4 自适应延迟策略

修改 `step8_write_chapters()` 方法：
- 连续成功5次：减少间隔（最多减少30秒）
- 连续失败3次：增加间隔（最多增加60秒）
- 最大间隔限制：5分钟

```python
# 自适应延迟参数
adaptive_interval = interval
consecutive_success = 0
consecutive_failure = 0
max_interval = 300  # 最大间隔5分钟

# 成功时
if consecutive_success >= 5:
    adaptive_interval = max(interval, adaptive_interval - 30)

# 失败时
if consecutive_failure >= 3:
    adaptive_interval = min(max_interval, adaptive_interval + 60)
```

### 6b.5 增强型错误检测

扩展 `RPC_ERROR_PATTERNS`：
```python
RPC_ERROR_PATTERNS = [
    "No result found for RPC ID",
    "rate limit",
    "RateLimitError",
    "timeout",
    "USER_DISPLAYABLE_ERROR",
    "GET_NOTEBOOK failed",  # 新增
    "LIST_ARTIFACTS failed",  # 新增
    "GENERATE_ARTIFACT failed",  # 新增
    "HTTP 502",  # 新增
    "HTTP 503",  # 新增
    "HTTP 429",  # 新增
    "Service Unavailable",  # 新增
    "Bad Gateway",  # 新增
]
```

### 6b.6 实时进度保存

改进 `step8_write_chapters()` 方法：
- 每完成一个章节立即保存状态
- 失败时也保存状态以便恢复
- 支持从任意章节恢复

### 6b.7 修改的文件

| 文件 | 变更 |
|------|------|
| `src/notebook_client.py` | 添加 QuotaManager、智能冷却、增强错误检测 |
| `src/orchestrator.py` | 添加自适应延迟、实时进度保存 |
| `main.py` | 版本更新至 v1.6.0 |

---

## 七、完整工作流程

```
Step 1: 登录认证
Step 2: 创建笔记本（支持两种模式）
Step 3: 双向同步原始资料
Step 4: 监控文件处理进度
Step 5: 配置对话设置
Step 6: 生成目录框架
Step 7: Deep Research 补全
Step 8: 章节内容撰写
    ↓
Step 8.5: 验证章节完整性
    - 检查遗漏章节
    - 自动补全
    ↓
Step 9: 合并导出
    - 按目录顺序合并
    - 生成 DOCX
    - 统计完成情况
```

---

## 八、配置参数说明

| 参数 | 默认值 | 说明 |
|------|--------|------|
| 启用同步 | true | 是否启用双向同步 |
| 同步方向 | bidirectional | 同步方向 |
| 删除孤立文件 | true | 删除远程有但本地没有的文件 |
| 模式 | user_defined | 专著生成模式 |
| 导入引用来源 | false | Deep Research 是否导入引用来源 |
| 来源总数限制 | 300 | 最大来源文件数量 |
| 清空Studio | true | 章节撰写前是否清空 Studio |
| 章节生成间隔 | 180 | 章节之间的生成间隔（秒）|
| 章节生成超时 | 600 | 单个章节生成超时（秒）|

---

## 九、版本记录

- **v2.0.0** (2026-03-03): 麦肯锡级咨询报告质量标准、8模块提示词模板、质量检查器、洞察性标题规范。**核心理念：通过优化提示词让 NotebookLM 直接生成高质量内容，而非后处理**
- **v1.6.0** (2026-03-03): 配额保护机制、智能冷却系统、自适应延迟策略、增强型错误检测、实时进度保存
- **v1.5.0** (2026-03-03): 认证自动刷新、RPC错误重试优化、断点续传功能、长时间运行稳定性优化
- **v1.4.0** (2026-03-02): Studio成果文件标题规范化，Deep Research API兼容性修复
- **v1.3.0** (2026-03-02): 新增科技感 GUI 界面，可视化参数配置，双模式支持
- **v1.2.0** (2026-03-02): 新增章节语言统一、遗漏补全、按顺序合并功能
- **v1.1.0** (2026-03-02): 新增双向同步、两种生成模式、Deep Research 优化
- **v1.0.0** (2026-02-28): 初始版本，12 步工作流

