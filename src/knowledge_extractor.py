#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
知识提炼模块

负责:
1. 从 知识提炼提示词.txt 加载最新提示词
2. 优化提示词以最大化知识提取效果
3. 使用 NotebookLM Studio 报告功能生成知识提炼报告
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from rich.console import Console

console = Console()
logger = logging.getLogger(__name__)


class KnowledgeExtractor:
    """知识提炼器

    负责加载、优化和执行知识提炼提示词
    """

    def __init__(self, project_dir: Path):
        """初始化知识提炼器

        Args:
            project_dir: 项目根目录
        """
        self.project_dir = project_dir
        self.prompt_file = project_dir / "知识提炼提示词.txt"
        self._base_prompt: Optional[str] = None

    def load_prompt(self) -> str:
        """加载最新的知识提炼提示词

        每次调用都会重新读取文件，确保使用最新版本

        Returns:
            提示词内容
        """
        try:
            if self.prompt_file.exists():
                with open(self.prompt_file, "r", encoding="utf-8") as f:
                    self._base_prompt = f.read().strip()
                console.print(f"[green]已加载最新提示词: {self.prompt_file}[/green]")
                return self._base_prompt
            else:
                console.print(f"[yellow]提示词文件不存在: {self.prompt_file}[/yellow]")
                return self._get_default_prompt()
        except Exception as e:
            logger.error(f"加载提示词失败: {e}")
            return self._get_default_prompt()

    def _get_default_prompt(self) -> str:
        """获取默认提示词（当文件不存在时使用）"""
        return """你是一位顶尖的研究员和知识创新专家。基于我上传的全部文档，请深度消化、交叉验证并构建一套可供后续思考和行动的知识系统。

请以结构清晰的研究报告形式回答以下问题：

1. 核心价值提炼：每份文档的核心观点和价值是什么？
2. 关键分歧识别：专家们在哪些核心问题上存在分歧？
3. 实践应用指南：如何将这些知识应用到实际工作中？
4. 前沿趋势洞察：这些材料揭示了哪些未来趋势？
"""

    def optimize_prompt(self, base_prompt: Optional[str] = None) -> str:
        """优化提示词以最大化知识提取效果

        针对工程总承包领域的特殊需求进行优化

        Args:
            base_prompt: 基础提示词，如不提供则使用已加载的

        Returns:
            优化后的提示词
        """
        prompt = base_prompt or self._base_prompt or self.load_prompt()

        # 检查是否已经包含完整的优化结构
        if "第一步：理解根基性知识文档" in prompt and "第五步：洞察推进与应用转化" in prompt:
            # 已经是完整版提示词，直接返回
            return prompt

        # 如果是简化版提示词，添加优化增强
        optimization_suffix = """

---

**增强优化要求**：

针对工程总承包(EPC)领域的特殊需求，请特别关注：

1. **风险防控知识**：识别所有涉及合同风险、履约风险、法律风险的内容
2. **实务操作指南**：提取可立即落地的操作建议和检查清单
3. **案例价值挖掘**：每个案例的成功要素和失败教训
4. **争议解决策略**：不同争议情境下的最优应对方案
5. **行业趋势预判**：EPC模式发展的早期信号和未来方向

请确保：
- 每个观点都有具体的材料支撑
- 提取的知识可直接用于短视频脚本创作
- 标注观点的来源文档以便追溯
"""
        return prompt + optimization_suffix

    def get_report_title(self, notebook_name: str) -> str:
        """生成报告标题

        格式: 笔记+当前日期

        Args:
            notebook_name: 笔记本名称

        Returns:
            报告标题
        """
        date_str = datetime.now().strftime("%Y%m%d")
        return f"笔记{date_str}"

    def get_report_prompt(self, notebook_name: str) -> str:
        """获取用于生成知识提炼报告的完整提示词

        Args:
            notebook_name: 笔记本名称

        Returns:
            完整的报告生成提示词
        """
        base = self.load_prompt()
        optimized = self.optimize_prompt(base)

        # 添加报告格式要求
        report_format = f"""

---

**报告格式要求**：
- 报告标题：{self.get_report_title(notebook_name)}
- 请按步骤结构化输出，每个步骤有明确的标题
- 使用 Markdown 格式，包含层级标题和列表
- 关键观点用粗体标注
- 重要案例用引用格式突出

请基于以上要求，生成《{notebook_name}深度知识提炼报告》。
"""
        return optimized + report_format

    def is_knowledge_base_file(self, filename: str) -> bool:
        """判断是否为根基性知识文件

        Args:
            filename: 文件名

        Returns:
            是否为根基性知识文件
        """
        return filename.startswith("根基知识") or "根基知识" in filename

    def is_note_file(self, filename: str) -> bool:
        """判断是否为笔记文件

        Args:
            filename: 文件名

        Returns:
            是否为笔记文件
        """
        return "笔记" in filename

    def should_exclude_from_cleanup(self, filename: str) -> bool:
        """判断文件是否应该在清理时保留

        Args:
            filename: 文件名

        Returns:
            True 表示保留，False 表示可以删除
        """
        # 根基知识文件保留
        if self.is_knowledge_base_file(filename):
            return True
        # 笔记文件保留
        if self.is_note_file(filename):
            return True
        return False
