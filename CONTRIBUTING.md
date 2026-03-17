# 贡献指南

感谢你考虑为 Auto-WriteBook 做出贡献！

## 🌟 贡献方式

- 报告 Bug
- 提出新功能建议
- 改进文档
- 提交代码修复
- 添加新功能

## 📋 开发环境设置

### 1. Fork 并克隆仓库

```bash
git clone https://github.com/your-username/Auto-WriteBook.git
cd Auto-WriteBook
```

### 2. 创建虚拟环境

```bash
python -m venv venv
source venv/bin/activate  # Linux/macOS
# 或
.\venv\Scripts\activate  # Windows
```

### 3. 安装开发依赖

```bash
pip install -e ".[dev]"
pip install pre-commit
pre-commit install
```

## 🔧 代码规范

### Python 代码风格

- 遵循 PEP 8 规范
- 使用 ruff 进行代码格式化和检查
- 最大行长度：100 字符
- 使用类型提示

### 代码质量检查

```bash
# 运行 ruff 检查
ruff check src/

# 自动修复
ruff check src/ --fix

# 格式化代码
ruff format src/
```

### 测试

- 所有新功能必须包含测试
- 测试覆盖率要求：80%+
- 使用 pytest 框架

```bash
# 运行测试
pytest tests/ -v

# 运行覆盖率测试
pytest tests/ --cov=src --cov-report=html
```

## 📝 提交规范

使用 Conventional Commits 格式：

```
<type>(<scope>): <description>

[optional body]

[optional footer]
```

### 类型

| 类型 | 说明 |
|------|------|
| `feat` | 新功能 |
| `fix` | Bug 修复 |
| `docs` | 文档更新 |
| `style` | 代码格式（不影响功能） |
| `refactor` | 代码重构 |
| `test` | 测试相关 |
| `chore` | 构建/工具相关 |
| `perf` | 性能优化 |

### 示例

```
feat(orchestrator): add network connectivity check at startup

- Add check_network_connectivity() utility function
- Implement DNS resolution check
- Add startup network verification in orchestrator.run()

Closes #123
```

## 🔀 Pull Request 流程

1. **创建分支**
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **进行更改**
   - 编写代码
   - 添加测试
   - 更新文档

3. **运行检查**
   ```bash
   pre-commit run --all-files
   pytest tests/ -v
   ```

4. **提交更改**
   ```bash
   git add .
   git commit -m "feat: your feature description"
   ```

5. **推送并创建 PR**
   ```bash
   git push origin feature/your-feature-name
   ```

6. **PR 检查清单**
   - [ ] 代码通过所有测试
   - [ ] 代码通过 pre-commit 检查
   - [ ] 更新了相关文档
   - [ ] 遵循提交规范

## 🐛 报告 Bug

创建 Issue 时请包含：

1. **问题描述**：清晰描述遇到的问题
2. **复现步骤**：如何复现该问题
3. **期望行为**：你期望发生什么
4. **实际行为**：实际发生了什么
5. **环境信息**：
   - Python 版本
   - 操作系统
   - 相关依赖版本
6. **日志**：相关的错误日志

## 💡 功能建议

创建 Feature Request 时请包含：

1. **功能描述**：你希望添加什么功能
2. **使用场景**：这个功能解决什么问题
3. **建议实现**：如有想法，描述实现方式

## 📖 文档贡献

- 修正拼写错误
- 改进不清晰的描述
- 添加缺失的文档
- 翻译文档

## 🤝 行为准则

- 尊重所有贡献者
- 接受建设性批评
- 关注对社区最有利的事情

## 📞 联系方式

- 创建 Issue
- 发起 Discussion

---

再次感谢你的贡献！🎉
