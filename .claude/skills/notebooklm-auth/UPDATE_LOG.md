# notebooklm-auth Skill 更新说明

## 更新日期
2026-01-20

## 版本
v2.0

## 更新内容

### 核心改进

1. **使用 `launch_persistent_context()` 代替 `launch()` + `new_context()`**
   - 正确保存所有 cookie 属性（Secure、HttpOnly 等）
   - 避免 "Client not initialized" 错误
   - 与 notebooklm-py 完全兼容

2. **改进用户交互方式**
   - 旧版本：需要按 Enter 键触发保存
   - 新版本：等待用户关闭浏览器窗口（更自然）

3. **增加验证功能**
   - 自动检查 SID cookie 是否成功获取
   - 立即反馈认证结果

### 文件更新

| 文件 | 状态 | 说明 |
|------|------|------|
| `scripts/auth_login.py` | ✅ 已更新 | 使用持久化上下文的新认证脚本 |
| `SKILL.md` | ✅ 已更新 | 更新了技术说明和使用方法 |
| `README.md` | ✅ 已更新 | 添加了版本更新说明 |

### 使用方法

```bash
# 切换到 Skill 目录
cd C:\Users\huang\.claude\skills\skills\notebooklm-auth

# 运行认证脚本
python scripts/auth_login.py

# 在浏览器中：
# 1. 登录 Google 账号
# 2. 等待跳转到 NotebookLM 主界面
# 3. 确认看到笔记本列表
# 4. 停留 10-15 秒
# 5. 关闭浏览器窗口

# 验证认证
cd d:\AutoNoteBookLM
python run.py --test-auth
```

### 技术细节

**旧版本 (v1.0) 问题：**
```python
# 旧方法 - 使用 launch() + new_context()
browser = await p.chromium.launch(headless=False)
context = await browser.new_context()
cookies = await context.cookies()  # 可能丢失 Secure/HttpOnly 属性
```

**新版本 (v2.0) 解决方案：**
```python
# 新方法 - 使用 launch_persistent_context()
browser = await p.chromium.launch_persistent_context(
    user_data_dir=str(Path.home() / ".notebooklm" / "browser_profile"),
    headless=False,
    args=['--disable-blink-features=AutomationControlled']
)
await context.storage_state(path=storage_path)  # 完整保存所有属性
```

### 测试结果

✅ 认证成功（找到 4 个笔记本）
✅ 项目成功运行（创建 2 个笔记本，开始上传文件）
✅ 无 "Client not initialized" 错误
✅ Cookie 属性完整保存

### 兼容性

- ✅ Windows 10/11
- ✅ Python 3.14
- ✅ notebooklm-py 0.2.1
- ✅ Playwright 最新版

### 已知限制

1. **Google "不安全浏览器" 警告**
   - 可以安全忽略
   - 不影响登录功能

2. **Cookie 有效期**
   - 通常 1-2 周
   - 过期后需要重新运行认证脚本

### 后续改进建议

1. 添加自动刷新 token 功能
2. 支持多账号管理
3. 添加图形界面选项
