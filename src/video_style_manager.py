#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
视频风格管理模块

负责:
1. 根据视频主题智能匹配视觉风格
2. 使用电影IP框架承载专业内核
3. 生成自定义视觉样式描述
"""

import logging
import random
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Tuple

from rich.console import Console

console = Console()
logger = logging.getLogger(__name__)


class MovieIPFramework(Enum):
    """电影IP框架枚举"""
    ZOOTOPIA = "疯狂动物城"  # 适合角色关系、流程协作类
    AVENGERS = "复仇者联盟"  # 适合团队协作、危机应对类
    MISSION_IMPOSSIBLE = "碟中谍"  # 适合挑战任务、突破难关类
    STAR_WARS = "星球大战"  # 适合宏大叙事、战略决策类
    HARRY_POTTER = "哈利波特"  # 适合知识体系、技能成长类
    LORD_OF_RINGS = "指环王"  # 适合长期项目、团队远征类
    MATRIX = "黑客帝国"  # 适合数字化转型、技术变革类
    INTERSTELLAR = "星际穿越"  # 适合探索未知、创新突破类


@dataclass
class VideoStyleConfig:
    """视频风格配置"""
    ip_framework: MovieIPFramework
    visual_style_name: str  # 显示名称
    character_mapping: str  # 角色映射
    story_framework: str  # 故事框架
    custom_style_description: str  # 自定义视觉样式描述


class VideoStyleManager:
    """视频风格管理器

    根据视频主题智能匹配电影IP框架，生成自定义视觉样式描述
    遵循"用广为人知的流行IP框架，承载专业内核"的原则
    """

    # 主题关键词到电影IP的映射
    THEME_IP_MAPPINGS = {
        # 疯狂动物城：适合角色关系、流程协作、部门协调类
        MovieIPFramework.ZOOTOPIA: {
            "keywords": ["角色", "部门", "协调", "流程", "协作", "业主", "监理", "各方", "配合", "沟通"],
            "weight": 10
        },
        # 复仇者联盟：适合团队协作、危机应对、综合挑战类
        MovieIPFramework.AVENGERS: {
            "keywords": ["团队", "危机", "挑战", "综合", "应对", "解决", "关键", "突破", "拯救", "终极"],
            "weight": 9
        },
        # 碟中谍：适合挑战任务、突破难关、风险防控类
        MovieIPFramework.MISSION_IMPOSSIBLE: {
            "keywords": ["风险", "陷阱", "难关", "突破", "任务", "攻略", "秘籍", "绝招", "破解"],
            "weight": 8
        },
        # 星球大战：适合宏大叙事、战略决策、行业发展类
        MovieIPFramework.STAR_WARS: {
            "keywords": ["战略", "发展", "趋势", "未来", "行业", "变革", "转型", "升级", "新时代"],
            "weight": 7
        },
        # 哈利波特：适合知识体系、技能成长、培训教育类
        MovieIPFramework.HARRY_POTTER: {
            "keywords": ["学习", "培训", "技能", "知识", "方法", "秘籍", "入门", "掌握", "精通"],
            "weight": 7
        },
        # 指环王：适合长期项目、团队远征、艰苦任务类
        MovieIPFramework.LORD_OF_RINGS: {
            "keywords": ["长期", "项目", "远征", "艰难", "坚持", "团队", "征途", "历程"],
            "weight": 6
        },
        # 黑客帝国：适合数字化转型、技术变革、新模式类
        MovieIPFramework.MATRIX: {
            "keywords": ["数字化", "智能", "技术", "创新", "模式", "变革", "颠覆", "新思维"],
            "weight": 8
        },
        # 星际穿越：适合探索未知、创新突破、前沿研究类
        MovieIPFramework.INTERSTELLAR: {
            "keywords": ["探索", "未知", "前沿", "研究", "发现", "突破", "新领域", "创新"],
            "weight": 7
        }
    }

    # EPC角色到动物城角色的映射
    ZOOTOPIA_ROLE_MAPPING = {
        "业主": "动物城交通局（狮子市长）",
        "设计院": "动物城城市规划局（慢吞吞的树懒闪电）",
        "施工方": "动物城市政维修队（兔子朱迪警官）",
        "采购方": "动物城物资供应中心（狐狸尼克）",
        "监理": "动物城警察局（牛局长）",
        "总包": "动物城特别行动组（朱迪和尼克搭档）",
        "分包": "动物城各种小动物团队",
        "政府": "动物城市政厅",
        "审计": "动物城督察组（鼹鼠）",
    }

    # 复仇者联盟角色映射
    AVENGERS_ROLE_MAPPING = {
        "业主": "神盾局局长尼克·弗瑞",
        "设计院": "钢铁侠托尼·斯塔克（技术担当）",
        "施工方": "美国队长史蒂夫（执行担当）",
        "采购方": "黑寡妇娜塔莎（资源协调）",
        "监理": "鹰眼克林特（监督观察）",
        "总包": "复仇者联盟队长",
        "分包": "各路超级英雄",
        "风险": "灭霸级威胁",
        "危机": "纽约之战式危机",
    }

    def __init__(self):
        """初始化视频风格管理器"""
        self._style_cache: dict = {}

    def select_ip_framework(self, video_title: str) -> MovieIPFramework:
        """根据视频主题选择最适合的电影IP框架

        Args:
            video_title: 视频标题

        Returns:
            最匹配的电影IP框架
        """
        title_lower = video_title.lower()
        scores: dict = {}

        for framework, config in self.THEME_IP_MAPPINGS.items():
            score = 0
            matched_keywords = []

            for keyword in config["keywords"]:
                if keyword in video_title:
                    score += config["weight"]
                    matched_keywords.append(keyword)

            if score > 0:
                scores[framework] = {
                    "score": score,
                    "matched": matched_keywords
                }

        if scores:
            # 选择得分最高的
            best_framework = max(scores.keys(), key=lambda x: scores[x]["score"])
            console.print(f"[dim]  IP匹配: {best_framework.value} (匹配词: {scores[best_framework]['matched']})[/dim]")
            return best_framework

        # 默认使用疯狂动物城（最适合EPC角色关系）
        return MovieIPFramework.ZOOTOPIA

    def generate_style_config(self, video_title: str) -> VideoStyleConfig:
        """生成完整的视频风格配置

        Args:
            video_title: 视频标题

        Returns:
            视频风格配置
        """
        framework = self.select_ip_framework(video_title)
        return self._build_style_config(framework, video_title)

    def _build_style_config(self, framework: MovieIPFramework, video_title: str) -> VideoStyleConfig:
        """根据IP框架构建风格配置

        Args:
            framework: 电影IP框架
            video_title: 视频标题

        Returns:
            视频风格配置
        """
        if framework == MovieIPFramework.ZOOTOPIA:
            return self._build_zootopia_config(video_title)
        elif framework == MovieIPFramework.AVENGERS:
            return self._build_avengers_config(video_title)
        elif framework == MovieIPFramework.MISSION_IMPOSSIBLE:
            return self._build_mission_impossible_config(video_title)
        elif framework == MovieIPFramework.STAR_WARS:
            return self._build_star_wars_config(video_title)
        elif framework == MovieIPFramework.HARRY_POTTER:
            return self._build_harry_potter_config(video_title)
        elif framework == MovieIPFramework.MATRIX:
            return self._build_matrix_config(video_title)
        else:
            return self._build_generic_config(framework, video_title)

    def _build_zootopia_config(self, video_title: str) -> VideoStyleConfig:
        """构建疯狂动物城风格配置"""
        custom_description = f"""使用《疯狂动物城》的动画风格，将工程总承包中的角色映射为动物城中的不同部门：
- 业主 → 动物城交通局（狮子市长）：负责制定规则和目标
- 设计院 → 动物城城市规划局（树懒闪电）：虽然慢但专业精准
- 施工方 → 动物城市政维修队（兔子朱迪）：快速高效执行任务
- 采购方 → 动物城物资供应中心（狐狸尼克）：聪明灵活调配资源
- 监理 → 动物城警察局（牛局长）：严格监督确保质量

用"解决城市系统性危机（如交通瘫痪、设施故障）"的故事框架，来演绎"{video_title}"这个主题。

视觉风格：明亮温暖的3D动画风格，角色设计参考动物城的可爱动物形象，场景为现代化动物城市。
重点展示不同角色（动物）之间的协作与冲突解决过程。
"""
        return VideoStyleConfig(
            ip_framework=MovieIPFramework.ZOOTOPIA,
            visual_style_name="疯狂动物城·工程城",
            character_mapping="EPC角色→动物城各部门",
            story_framework="城市危机协作模式",
            custom_style_description=custom_description
        )

    def _build_avengers_config(self, video_title: str) -> VideoStyleConfig:
        """构建复仇者联盟风格配置"""
        custom_description = f"""使用《复仇者联盟》的超级英雄风格，将工程总承包视为一场需要英雄联盟应对的"终极危机"：
- 业主 → 神盾局局长尼克·弗瑞：召集团队，设定战略目标
- 设计院 → 钢铁侠托尼·斯塔克：技术担当，提供核心方案
- 施工方 → 美国队长史蒂夫：执行担当，带领团队冲锋
- 采购方 → 黑寡妇娜塔莎：资源协调，多方周旋
- 监理 → 鹰眼克林特：监督观察，发现隐患

用"英雄联盟对抗灭霸级威胁"的故事框架，来演绎"{video_title}"这个主题。

视觉风格：史诗级大片质感，暗色调配金色光芒，超级英雄出场特效，团队集结的震撼画面。
重点展示各角色（英雄）的特长发挥和团队配合。
"""
        return VideoStyleConfig(
            ip_framework=MovieIPFramework.AVENGERS,
            visual_style_name="复仇者联盟·工程联盟",
            character_mapping="EPC角色→复仇者成员",
            story_framework="危机应对模式",
            custom_style_description=custom_description
        )

    def _build_mission_impossible_config(self, video_title: str) -> VideoStyleConfig:
        """构建碟中谍风格配置"""
        custom_description = f"""使用《碟中谍》的特工动作风格，将工程总承包中的挑战视为不可能完成的任务：
- 主角视角：总包方作为特工阿汤哥
- 任务目标：完成"{video_title}"
- 障碍设置：合同陷阱、风险漏洞、突发危机
- 破解方案：专业的知识武器和团队配合

视觉风格：高科技特工片质感，快节奏剪辑，紧张的配乐，关键步骤有倒计时特效。
重点展示如何识别陷阱、破解难关、化险为夷的过程。
"""
        return VideoStyleConfig(
            ip_framework=MovieIPFramework.MISSION_IMPOSSIBLE,
            visual_style_name="碟中谍·工程任务",
            character_mapping="总包方→特工阿汤哥",
            story_framework="任务突破模式",
            custom_style_description=custom_description
        )

    def _build_star_wars_config(self, video_title: str) -> VideoStyleConfig:
        """构建星球大战风格配置"""
        custom_description = f"""使用《星球大战》的史诗科幻风格，将工程总承包行业视为一个庞大的银河帝国：
- 行业趋势 → 原力觉醒：新变革正在到来
- 企业转型 → 绝地训练：学习新技能应对变化
- 战略决策 → 绝地议会：高层智慧决策

用"银河帝国的变革与新时代的到来"的宏大叙事，来演绎"{video_title}"这个主题。

视觉风格：太空歌剧风格，星球大战经典配色（黑/白/蓝），光剑特效，飞船穿梭。
重点展示行业大势和战略层面的思考。
"""
        return VideoStyleConfig(
            ip_framework=MovieIPFramework.STAR_WARS,
            visual_style_name="星球大战·工程银河",
            character_mapping="企业→星球势力",
            story_framework="宏大叙事模式",
            custom_style_description=custom_description
        )

    def _build_harry_potter_config(self, video_title: str) -> VideoStyleConfig:
        """构建哈利波特风格配置"""
        custom_description = f"""使用《哈利波特》的魔法学院风格，将工程总承包知识体系化为一座魔法学院：
- 基础知识 → 魔法基础课：必修的核心内容
- 进阶技能 → 高级魔法课：提升实战能力
- 案例分析 → 决斗实战课：真实对抗演练
- 专家观点 → 校长邓布利多：顶层智慧指引

用"魔法学徒成长为魔法大师"的进阶路径，来演绎"{video_title}"这个主题。

视觉风格：魔法奇幻风格，霍格沃茨学院色调，魔法特效，书本翻页转场。
重点展示知识的体系化和技能的成长路径。
"""
        return VideoStyleConfig(
            ip_framework=MovieIPFramework.HARRY_POTTER,
            visual_style_name="哈利波特·工程魔法学院",
            character_mapping="知识点→魔法技能",
            story_framework="成长进阶模式",
            custom_style_description=custom_description
        )

    def _build_matrix_config(self, video_title: str) -> VideoStyleConfig:
        """构建黑客帝国风格配置"""
        custom_description = f"""使用《黑客帝国》的赛博朋克风格，将工程总承包的数字化转型视为"看清真相"：
- 传统模式 → 矩阵世界：旧有的规则和限制
- 数字化 → 红色药丸：突破传统的新路径
- 创新模式 → 黑客技能：掌握新规则的能力

用"打破矩阵，看到真实世界"的觉醒叙事，来演绎"{video_title}"这个主题。

视觉风格：赛博朋克风格，绿色数字雨，慢动作特效，虚实对比。
重点展示传统与创新的对比，以及数字化带来的变革。
"""
        return VideoStyleConfig(
            ip_framework=MovieIPFramework.MATRIX,
            visual_style_name="黑客帝国·工程矩阵",
            character_mapping="传统模式→矩阵世界",
            story_framework="觉醒变革模式",
            custom_style_description=custom_description
        )

    def _build_generic_config(self, framework: MovieIPFramework, video_title: str) -> VideoStyleConfig:
        """构建通用风格配置"""
        return VideoStyleConfig(
            ip_framework=framework,
            visual_style_name=f"{framework.value}风格",
            character_mapping="角色映射",
            story_framework="故事框架",
            custom_style_description=f"使用《{framework.value}》的风格来演绎：{video_title}"
        )

    def get_custom_style_description(self, video_title: str) -> str:
        """获取自定义视觉样式描述

        用于 NotebookLM 视频生成的 instructions 参数

        Args:
            video_title: 视频标题

        Returns:
            自定义视觉样式描述
        """
        config = self.generate_style_config(video_title)
        return config.custom_style_description
