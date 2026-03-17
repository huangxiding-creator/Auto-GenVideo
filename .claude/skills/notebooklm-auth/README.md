# NotebookLM Auto-Auth Skill

自动登录 Google NotebookLM 并提取认证 cookies 的工具。

## 快速使用

```bash
cd C:\Users\huang\.claude\skills\skills\notebooklm-auth
python scripts/auth_login.py
```

## 功能特点

- ✅ 自动打开浏览器（使用持久化上下文）
- ✅ 自动访问 NotebookLM
- ✅ 等待用户完成 Google 登录
- ✅ 自动提取并保存 cookies（包含完整属性）
- ✅ 全程自动化，只需输入账号密码

## 使用步骤

1. **运行脚本**
   ```bash
   cd C:\Users\huang\.claude\skills\skills\notebooklm-auth
   python scripts/auth_login.py
   ```

2. **在浏览器中登录**
   - 输入 Google 账号和密码
   - 完成 2FA 验证（如需要）
   - 等待跳转到 NotebookLM 主界面
   - 确认看到笔记本列表
   - 停留 10-15 秒

3. **关闭浏览器窗口**
   - 脚本自动保存 cookies

4. **验证认证**
   ```bash
   cd d:\AutoNoteBookLM
   python run.py --test-auth
   ```

## 输出文件

认证信息保存到：
- Windows: `C:\Users\{用户名}\.notebooklm\storage_state.json`
- Linux/Mac: `~/.notebooklm/storage_state.json`

## 依赖安装

```bash
pip install playwright
playwright install chromium
```

## 版本更新

### v2.0 - 最新版本
- **使用 `launch_persistent_context()`** - 正确保存所有 cookie 属性
- **等待浏览器关闭** - 更自然的用户体验
- **自动验证 cookies** - 确认 SID cookie 已获取

### v1.0 - 旧版本
- 使用 `launch()` + `new_context()`
- 需要按 Enter 键
- 部分情况下 cookie 属性不完整

## 故障排除

### 浏览器无法启动

```bash
playwright install chromium
```

### Google 显示"不安全浏览器"警告

可以忽略此警告，登录仍然可以正常工作。

### 认证失败

确保：
1. 在浏览器中完成了完整登录
2. 看到了 NotebookLM 主界面
3. 在主界面停留了 10-15 秒
4. 关闭了浏览器窗口

## 相关文件

- [SKILL.md](SKILL.md) - 完整文档
- [scripts/auth_login.py](scripts/auth_login.py) - 主脚本

## 技术说明

此版本使用 Playwright 的 `launch_persistent_context()` 方法，这是最可靠的方式：
- 创建持久化浏览器配置文件
- 正确保存所有 cookie 属性（Secure、HttpOnly 等）
- 避免 "Client not initialized" 错误
- 与 notebooklm-py 完全兼容
