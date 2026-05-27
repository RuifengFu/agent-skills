# DeepWiki 使用指南

DeepWiki 是一个自动生成开源项目文档的网站，基于实际源码分析，比官方文档更聚焦代码实现。


## 基本用法

URL 格式：https://deepwiki.com/{owner}/{repo}

示例：
- https://deepwiki.com/google-deepmind/mujoco
- https://deepwiki.com/bulletphysics/bullet3
- https://deepwiki.com/RobotLocomotion/drake
- https://deepwiki.com/facebook/react
- https://deepwiki.com/tensorflow/tensorflow


## 页面结构

典型的 DeepWiki 页面包含：

1. Overview
   - 项目简介
   - 核心概念
   - 架构概览

2. Key Concepts
   - 核心数据结构
   - 设计原则
   - 重要抽象

3. Architecture
   - 模块划分
   - 依赖关系
   - 代码组织

4. 具体模块页面
   - 详细的实现细节
   - 关键文件路径
   - 核心函数说明

5. Glossary
   - 术语解释


## 使用技巧

### 快速定位核心代码
- 看 "Relevant source files" 折叠面板
- 找到具体的 .c/.cpp/.py/.js 文件路径
- 可以直接点击链接跳转到 GitHub 源码

### 理解架构
- 先看 Overview 和 Key Concepts
- 再看 Architecture 或 System Architecture
- 最后看具体模块的详细页面

### 找关键数据结构
- 搜索 "Structure" 或 "Data Structure"
- 关注字段定义和内存布局
- 记录初始化和销毁流程

### 找核心算法
- 搜索 "Algorithm" 或 "Pipeline"
- 关注执行流程和调用链
- 记录关键函数名和参数


## 案例：MuJoCo 物理引擎

访问：https://deepwiki.com/google-deepmind/mujoco

关键页面：
1. Overview
   - mjModel vs mjData 分离
   - 编译后不可变模型
   - 运行时状态预分配

2. mjModel Structure
   - 扁平化数组存储
   - 缓存友好设计
   - 自包含（包含所有信息）

3. mjData Structure
   - 预分配内存
   - Arena 分配器用于约束
   - 运行时状态

4. Physics Simulation Pipeline
   - mj_step -> mj_step1 + mj_step2
   - mj_fwdPosition -> mj_fwdVelocity -> mj_fwdAcceleration
   - 碰撞检测和约束求解

5. Constraint Solvers
   - PGS（Projected Gauss-Seidel）
   - CG（Conjugate Gradient）
   - Newton
   - NoSlip

6. Collision Detection
   - 简单几何体（球、胶囊、盒子、凸包）
   - GJK/EPA 算法
   - 不支持凹形（设计选择）


## 案例：Bullet3 物理引擎

访问：https://deepwiki.com/bulletphysics/bullet3

关键页面：
1. Overview
   - 双重表示：btRigidBody + btMultiBody
   - 游戏引擎出身
   - PyBullet 是 Python 封装

2. Core Physics
   - btRigidBody：最大坐标法
   - btMultiBody：最小坐标法（Featherstone）
   - 用户可选

3. Collision Detection
   - btDbvt：动态包围体树
   - GJK + EPA
   - 支持凹形（通过三角网格）

4. Constraint Solver
   - btSequentialImpulseConstraintSolver
   - 顺序脉冲法
   - 支持 warm starting


## 案例：Drake 机器人工具箱

访问：https://deepwiki.com/RobotLocomotion/drake

关键页面：
1. Overview
   - 控制理论导向
   - 系统理论框架
   - 强调可验证性

2. MultibodyPlant
   - 内部：Mobilizer（最小坐标）
   - 外部：Joint（最大坐标）
   - 透明转换

3. Contact Solvers
   - TAMSI：Drake 自研
   - SAP：新求解器
   - 外部求解器：SNOPT, IPOPT

4. Optimization
   - 轨迹优化
   - 直接配点法
   - 模型预测控制


## 注意事项

1. 覆盖范围
   - 覆盖大部分主流开源项目
   - 但不是所有项目都有
   - 可以尝试访问，404 则没有

2. 更新频率
   - 基于 GitHub 仓库的最新代码
   - 通常是最近几个月的版本
   - 可能比官方文档更新

3. 准确性
   - 基于实际源码分析
   - 自动生成，可能有小错误
   - 建议结合直接源码阅读验证

4. 深度
   - 比官方文档更聚焦实现
   - 但不如直接读源码详细
   - 适合作为源码阅读的起点


## 配合直接源码阅读

DeepWiki 适合快速概览，但深入分析还需要直接看源码：

1. 先用 DeepWiki 了解架构
2. 找到关键文件路径
3. git clone --depth 1 获取源码
4. 用 head/tail/read_file 读取核心文件
5. 关注：
   - 数据结构定义
   - 入口函数
   - 核心循环
   - 内存管理
   - 并行策略


## 常见搜索模式

在 DeepWiki 页面中搜索：
- "Structure"：找数据结构
- "Algorithm"：找算法实现
- "Pipeline"：找执行流程
- "Solver"：找求解器
- "Memory"：找内存管理
- "Thread" 或 "Parallel"：找并行策略
