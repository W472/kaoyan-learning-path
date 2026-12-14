"""考研知识图谱种子数据（科目 → 章节 → 知识点 → 题型）与初始化逻辑。"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import DEMO_DISPLAY_NAME, DEMO_PASSWORD, DEMO_USERNAME
from .models import (
    Chapter,
    KnowledgePoint,
    KpQuestionType,
    Prerequisite,
    Profile,
    QuestionType,
    Subject,
    User,
)
from .security import hash_password

# 题型缩写 → 展示名
TYPE_NAME = {
    "选": "选择题", "填": "填空题", "解": "解答题", "证": "证明题",
    "综": "综合题", "算": "算法/计算", "阅": "阅读", "写": "写作", "背": "背诵",
}

# 四级结构：科目 → 章节（模块）→ 知识点（难度/考频/题型）
# 章节的 pre 为同科目内的章节序号，表示"上一章最后一题 → 本章第一题"的先修边
KG_RAW = [
    {
        "id": "math", "name": "数学一", "short": "数学", "color": "#2b5ce6",
        "soft": "#eef3ff", "base": 48,
        "chapters": [
            {"name": "高等数学 · 函数、极限与连续", "group": "高等数学", "pre": [], "kps": [
                ("函数性质与初等函数", .25, .45, "选,填"),
                ("数列极限与收敛判别", .45, .60, "选,解"),
                ("函数极限与无穷小比较", .40, .70, "选,填"),
                ("连续性与间断点分类", .36, .55, "选,填"),
                ("极限计算综合（等价无穷小/洛必达/泰勒）", .60, .90, "解"),
            ]},
            {"name": "高等数学 · 一元函数微分学", "group": "高等数学", "pre": [0], "kps": [
                ("导数与微分概念", .30, .50, "选,填"),
                ("求导法则与高阶导数", .45, .70, "填,解"),
                ("微分中值定理及应用", .66, .85, "证,解"),
                ("单调性 · 极值 · 凹凸性", .50, .80, "解"),
                ("不等式证明与方程根讨论", .70, .60, "证,解"),
            ]},
            {"name": "高等数学 · 一元函数积分学", "group": "高等数学", "pre": [1], "kps": [
                ("不定积分：换元与分部", .50, .80, "解"),
                ("定积分性质与计算", .50, .75, "填,解"),
                ("变限积分与积分函数求导", .60, .70, "解"),
                ("定积分几何应用（面积/体积/弧长）", .55, .60, "解"),
                ("反常积分敛散性", .50, .45, "选,解"),
            ]},
            {"name": "高等数学 · 多元函数微积分", "group": "高等数学", "pre": [1], "kps": [
                ("偏导数与全微分", .45, .70, "填,解"),
                ("多元复合与隐函数求导", .60, .70, "解"),
                ("多元极值与条件极值", .64, .60, "解"),
                ("二重积分（直角/极坐标）", .60, .85, "解"),
                ("三重积分与曲线曲面积分", .80, .55, "解"),
            ]},
            {"name": "高等数学 · 无穷级数", "group": "高等数学", "pre": [2], "kps": [
                ("常数项级数敛散判别", .60, .60, "选,解"),
                ("幂级数收敛域与和函数", .70, .60, "解"),
                ("傅里叶级数", .55, .30, "选,填"),
            ]},
            {"name": "高等数学 · 常微分方程", "group": "高等数学", "pre": [2], "kps": [
                ("一阶方程（可分离/一阶线性）", .50, .65, "解"),
                ("可降阶的高阶方程", .55, .40, "解"),
                ("二阶常系数线性方程", .55, .60, "解"),
            ]},
            {"name": "线性代数 · 行列式与矩阵", "group": "线性代数", "pre": [], "kps": [
                ("行列式性质与计算", .40, .70, "填,解"),
                ("矩阵运算与逆矩阵", .40, .75, "填,解"),
                ("初等变换与矩阵的秩", .50, .80, "选,解"),
                ("分块矩阵", .55, .40, "选,填"),
            ]},
            {"name": "线性代数 · 向量与线性方程组", "group": "线性代数", "pre": [6], "kps": [
                ("向量组线性相关性", .55, .80, "选,证"),
                ("向量空间与基、维数", .50, .35, "选,填"),
                ("齐次与非齐次方程组解结构", .60, .90, "解"),
                ("含参数方程组的讨论", .65, .70, "解"),
            ]},
            {"name": "线性代数 · 特征值与二次型", "group": "线性代数", "pre": [7], "kps": [
                ("特征值与特征向量", .60, .85, "解"),
                ("相似对角化", .62, .70, "解,证"),
                ("实对称矩阵与正交变换", .60, .60, "解"),
                ("二次型与正定性判定", .60, .65, "解"),
            ]},
            {"name": "概率论 · 随机事件与概率", "group": "概率论", "pre": [], "kps": [
                ("古典概型与条件概率", .40, .70, "选,填"),
                ("全概率与贝叶斯公式", .50, .75, "解"),
                ("事件独立性", .40, .55, "选"),
            ]},
            {"name": "概率论 · 随机变量及其分布", "group": "概率论", "pre": [9], "kps": [
                ("一维离散型与连续型分布", .50, .80, "选,解"),
                ("分布函数与随机变量函数分布", .55, .60, "解"),
                ("二维随机变量与边缘分布", .60, .70, "解"),
                ("随机变量独立性判定", .50, .60, "选,解"),
            ]},
            {"name": "概率论 · 数字特征与极限定理", "group": "概率论", "pre": [10], "kps": [
                ("期望与方差计算", .50, .85, "填,解"),
                ("协方差与相关系数", .55, .60, "解"),
                ("大数定律与中心极限定理", .50, .50, "选,填"),
                ("统计量与抽样分布", .60, .60, "选,解"),
                ("矩估计与最大似然估计", .60, .60, "解"),
            ]},
        ],
    },
    {
        "id": "pro", "name": "专业课 408", "short": "408", "color": "#7357e0",
        "soft": "#f2efff", "base": 38,
        "chapters": [
            {"name": "数据结构 · 线性表", "group": "数据结构", "pre": [], "kps": [
                ("顺序表结构与操作", .35, .60, "选,算"),
                ("单链表操作与实现", .40, .70, "算,综"),
                ("双链表与循环链表", .40, .40, "选,算"),
                ("顺序表与链表的对比应用", .50, .50, "综"),
            ]},
            {"name": "数据结构 · 栈、队列与串", "group": "数据结构", "pre": [0], "kps": [
                ("栈与队列基本操作", .35, .60, "选,算"),
                ("栈的应用：表达式求值/递归", .50, .55, "综"),
                ("队列应用：BFS与缓冲", .50, .50, "综"),
                ("串与KMP模式匹配", .65, .50, "算,综"),
            ]},
            {"name": "数据结构 · 树与二叉树", "group": "数据结构", "pre": [1], "kps": [
                ("二叉树性质与遍历", .50, .85, "选,算"),
                ("线索二叉树", .50, .30, "选"),
                ("树、森林与二叉树转换", .45, .40, "选"),
                ("哈夫曼树与编码", .50, .55, "算"),
                ("二叉排序树与平衡二叉树", .62, .60, "综"),
            ]},
            {"name": "数据结构 · 图", "group": "数据结构", "pre": [2], "kps": [
                ("图的存储结构", .45, .60, "选"),
                ("图的遍历（DFS/BFS）", .50, .80, "算,综"),
                ("最小生成树", .55, .50, "算"),
                ("最短路径", .60, .75, "算,综"),
                ("拓扑排序与关键路径", .62, .60, "综"),
            ]},
            {"name": "数据结构 · 查找", "group": "数据结构", "pre": [], "kps": [
                ("顺序查找与折半查找", .35, .70, "选,算"),
                ("B树与B+树", .65, .50, "选,综"),
                ("散列表与冲突处理", .50, .60, "算"),
            ]},
            {"name": "数据结构 · 排序", "group": "数据结构", "pre": [3], "kps": [
                ("插入排序与交换排序", .45, .70, "算,综"),
                ("选择排序与堆排序", .55, .70, "算"),
                ("归并排序与基数排序", .55, .50, "算"),
                ("排序算法比较与稳定性", .55, .60, "选,综"),
            ]},
            {"name": "计算机组成原理 · 数据表示与运算", "group": "组成原理", "pre": [], "kps": [
                ("数制、定点与浮点表示", .40, .70, "选,填"),
                ("定点与浮点运算", .55, .70, "算"),
                ("校验码（奇偶/CRC/海明）", .50, .50, "算,选"),
            ]},
            {"name": "计算机组成原理 · 存储系统", "group": "组成原理", "pre": [6], "kps": [
                ("存储层次与Cache映射", .60, .85, "算,综"),
                ("主存扩展与芯片连接", .50, .60, "综"),
                ("虚拟存储器与地址转换", .60, .60, "算,综"),
            ]},
            {"name": "计算机组成原理 · 指令系统与CPU", "group": "组成原理", "pre": [6], "kps": [
                ("指令格式与寻址方式", .50, .75, "选,算"),
                ("CPU结构与数据通路", .66, .70, "综"),
                ("指令周期与流水线", .66, .60, "算,综"),
                ("控制器与微程序", .60, .45, "选"),
            ]},
            {"name": "计算机组成原理 · 总线与I/O", "group": "组成原理", "pre": [8], "kps": [
                ("总线结构与定时", .50, .55, "选"),
                ("中断与DMA方式", .55, .65, "综"),
            ]},
            {"name": "操作系统 · 进程与线程", "group": "操作系统", "pre": [], "kps": [
                ("进程状态与调度算法", .45, .80, "算,综"),
                ("同步与互斥（PV操作）", .60, .90, "综"),
                ("死锁与银行家算法", .55, .60, "算,综"),
                ("线程与多核调度", .50, .50, "选"),
            ]},
            {"name": "操作系统 · 内存管理", "group": "操作系统", "pre": [10], "kps": [
                ("连续分配、分页与分段", .55, .70, "算,综"),
                ("虚拟内存与页面置换算法", .60, .80, "算,综"),
                ("段页式与地址变换", .50, .40, "选"),
            ]},
            {"name": "操作系统 · 文件管理", "group": "操作系统", "pre": [], "kps": [
                ("文件目录与FCB", .45, .55, "选"),
                ("文件分配方式与磁盘空间管理", .55, .60, "算"),
            ]},
            {"name": "操作系统 · I/O管理", "group": "操作系统", "pre": [11], "kps": [
                ("I/O控制方式与缓冲", .50, .50, "选"),
                ("磁盘调度算法", .50, .55, "算"),
            ]},
            {"name": "计算机网络 · 体系结构", "group": "计算机网络", "pre": [], "kps": [
                ("分层模型与数据封装", .35, .60, "选"),
                ("性能指标计算（时延/带宽）", .30, .40, "算"),
            ]},
            {"name": "计算机网络 · 数据链路层", "group": "计算机网络", "pre": [14], "kps": [
                ("差错控制与CRC", .45, .55, "算"),
                ("以太网与交换机工作原理", .50, .60, "选,综"),
                ("介质访问控制与PPP", .40, .40, "选"),
            ]},
            {"name": "计算机网络 · 网络层", "group": "计算机网络", "pre": [15], "kps": [
                ("IP地址与子网划分", .60, .90, "算"),
                ("路由算法与路由协议", .60, .70, "综"),
                ("ARP / ICMP / DHCP", .50, .60, "选"),
                ("IPv6与NAT", .40, .30, "选"),
            ]},
            {"name": "计算机网络 · 传输层", "group": "计算机网络", "pre": [16], "kps": [
                ("TCP连接建立与释放", .65, .85, "综"),
                ("TCP流量控制与拥塞控制", .65, .80, "算,综"),
                ("UDP与应用场景", .35, .50, "选"),
            ]},
            {"name": "计算机网络 · 应用层", "group": "计算机网络", "pre": [17], "kps": [
                ("DNS解析过程", .45, .60, "选"),
                ("HTTP/HTTPS与Web缓存", .50, .70, "综"),
                ("邮件协议与FTP", .40, .40, "选"),
            ]},
        ],
    },
    {
        "id": "eng", "name": "英语一", "short": "英语", "color": "#0f9c8a",
        "soft": "#e6f7f4", "base": 52,
        "chapters": [
            {"name": "英语 · 词汇与长难句", "group": "词汇长难句", "pre": [], "kps": [
                ("核心词汇与高频词根", .40, .90, "背"),
                ("长难句结构拆解", .55, .80, "阅"),
            ]},
            {"name": "英语 · 阅读理解", "group": "阅读理解", "pre": [0], "kps": [
                ("阅读题型与定位技巧", .60, .95, "阅"),
                ("篇章逻辑与作者态度", .65, .85, "阅"),
                ("真题精读与错题归因", .60, .75, "阅"),
            ]},
            {"name": "英语 · 新题型与翻译", "group": "新题型翻译", "pre": [0], "kps": [
                ("新题型（七选五/排序/小标题）", .55, .60, "阅"),
                ("英译汉技巧与语序调整", .55, .50, "写"),
            ]},
            {"name": "英语 · 写作", "group": "写作", "pre": [0], "kps": [
                ("小作文（书信/通知）模板", .50, .60, "写"),
                ("大作文结构与论证展开", .60, .70, "写"),
            ]},
            {"name": "英语 · 完形填空", "group": "完形填空", "pre": [0], "kps": [
                ("完形填空高频搭配与逻辑", .50, .40, "选"),
            ]},
        ],
    },
    {
        "id": "pol", "name": "思想政治", "short": "政治", "color": "#d1871f",
        "soft": "#fdf3e2", "base": 42,
        "chapters": [
            {"name": "政治 · 马克思主义基本原理", "group": "马原", "pre": [], "kps": [
                ("唯物论与辩证法", .50, .70, "选,背"),
                ("政治经济学与科学社会主义", .55, .60, "选,背"),
            ]},
            {"name": "政治 · 毛中特", "group": "毛中特", "pre": [0], "kps": [
                ("新民主主义革命与社会主义改造", .50, .65, "选,背"),
                ("中国特色社会主义理论体系", .50, .70, "选,背"),
            ]},
            {"name": "政治 · 中国近现代史纲要", "group": "史纲", "pre": [], "kps": [
                ("近代史主线与重大事件", .45, .60, "选,背"),
                ("党史重要会议与文献", .50, .55, "选,背"),
            ]},
            {"name": "政治 · 思修与法基", "group": "思修法基", "pre": [], "kps": [
                ("道德修养与法律基础", .40, .50, "选,背"),
            ]},
            {"name": "政治 · 时政与主观题", "group": "时政主观题", "pre": [0, 1, 2], "kps": [
                ("年度时政热点", .40, .80, "选,背"),
                ("材料分析题答题模板", .50, .70, "综"),
            ]},
        ],
    },
]


def make_profile() -> Profile:
    return Profile(
        name=DEMO_DISPLAY_NAME,
        school="南京大学",
        major="计算机科学与技术",
        combo="数学一 + 408 + 英语一 + 政治",
        exam_date=date.today() + timedelta(days=372),
        daily_min=360,
        rest_day=0,
        target_mastery=0.78,
        horizon=60,
        subject_cap=55,
        weights={"gap": 0.40, "freq": 0.28, "fit": 0.20, "pre": 0.12},
        baseline={"math": 48, "pro": 38, "eng": 52, "pol": 42},
    )


def seed_knowledge_graph(db: Session) -> bool:
    """幂等初始化知识图谱。返回是否执行了写入。"""
    if (db.scalar(select(func.count()).select_from(Subject)) or 0) > 0:
        return False

    # 第一阶段：科目 / 章节 / 知识点，先落库以满足先修边外键
    order = 0
    chapter_kp_ids: dict[str, list[str]] = {}
    for si, sub in enumerate(KG_RAW):
        db.add(Subject(
            id=sub["id"], name=sub["name"], short=sub["short"], color=sub["color"],
            soft=sub["soft"], base=sub["base"], sort=si,
        ))
        for ci, ch in enumerate(sub["chapters"]):
            chapter_id = f"{sub['id']}-c{ci}"
            db.add(Chapter(
                id=chapter_id, subject_id=sub["id"], name=ch["name"],
                group_name=ch["group"], sort=ci,
            ))
            ids: list[str] = []
            for ki, (name, difficulty, frequency, types) in enumerate(ch["kps"]):
                kp_id = f"{sub['id']}-{ci}-{ki}"
                db.add(KnowledgePoint(
                    id=kp_id, chapter_id=chapter_id, name=name, difficulty=difficulty,
                    frequency=frequency, types=types, sort=ki, order_index=order,
                ))
                ids.append(kp_id)
                order += 1
            chapter_kp_ids[chapter_id] = ids
    db.flush()

    # 第二阶段：章内链（上一知识点 → 下一知识点）与章节间先修边
    for sub in KG_RAW:
        for ci, ch in enumerate(sub["chapters"]):
            ids = chapter_kp_ids[f"{sub['id']}-c{ci}"]
            for index in range(1, len(ids)):
                db.add(Prerequisite(kp_id=ids[index], pre_id=ids[index - 1]))
            for pi in ch["pre"]:
                if pi >= len(sub["chapters"]):
                    continue
                prev_ids = chapter_kp_ids.get(f"{sub['id']}-c{pi}", [])
                if prev_ids and ids:
                    db.add(Prerequisite(kp_id=ids[0], pre_id=prev_ids[-1]))
    db.commit()
    return True


def seed_question_types(db: Session) -> bool:
    """幂等写入题型节点与知识点—题型关联，补齐四级图谱。"""
    wrote = False
    if (db.scalar(select(func.count()).select_from(QuestionType)) or 0) == 0:
        for sort, (code, name) in enumerate(TYPE_NAME.items()):
            db.add(QuestionType(code=code, name=name, sort=sort))
        db.flush()
        wrote = True

    if (db.scalar(select(func.count()).select_from(KpQuestionType)) or 0) == 0:
        for sub in KG_RAW:
            for ci, ch in enumerate(sub["chapters"]):
                for ki, (_, _, _, types) in enumerate(ch["kps"]):
                    kp_id = f"{sub['id']}-{ci}-{ki}"
                    for code in sorted({t for t in types.split(",") if t}):
                        db.add(KpQuestionType(kp_id=kp_id, type_code=code))
        wrote = True

    db.commit()
    return wrote


def ensure_demo_user(db: Session) -> User:
    user = db.scalar(select(User).where(User.username == DEMO_USERNAME))
    if user:
        if not user.profile:
            user.profile = make_profile()
            db.commit()
        return user
    user = User(
        username=DEMO_USERNAME,
        password_hash=hash_password(DEMO_PASSWORD),
        display_name=DEMO_DISPLAY_NAME,
    )
    user.profile = make_profile()
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def initialize_database(db: Session) -> None:
    seed_knowledge_graph(db)
    seed_question_types(db)
    ensure_demo_user(db)
