# ai-MCTS 项目教学文档

> 面向 syslog 驱动的网络防御博弈搜索 —— 从问题建模、算法原理到系统搭建的完整指南

## 目录

- [第 1 章 项目全景与目标](#第-1-章-项目全景与目标)
- [第 2 章 问题建模：把"网络防御"变成"博弈搜索"](#第-2-章-问题建模把网络防御变成博弈搜索)
- [第 3 章 数据校准：把真实流量接到博弈参数](#第-3-章-数据校准把真实流量接到博弈参数)
- [第 4 章 算法 1：Minimax（极小极大搜索）](#第-4-章-算法-1minimax极小极大搜索)
- [第 5 章 算法 2：α-β 剪枝（在线引擎默认）](#第-5-章-算法-2α-β-剪枝在线引擎默认)
- [第 6 章 算法 3：UCT-MCTS（蒙特卡洛树搜索）](#第-6-章-算法-3uct-mcts蒙特卡洛树搜索)
- [第 7 章 算法 4：MCTS + 神经价值网络](#第-7-章-算法-4mcts--神经价值网络)
- [第 8 章 算法 5：MCTS + LLM 先验](#第-8-章-算法-5mcts--llm-先验)
- [第 9 章 系统搭建：端到端流水线](#第-9-章-系统搭建端到端流水线)
- [第 10 章 实验结果与对比](#第-10-章-实验结果与对比)
- [第 11 章 关键不足与改进方向](#第-11-章-关键不足与改进方向)
- [第 12 章 学习路线与进阶方向](#第-12-章-学习路线与进阶方向)

---

## 第 1 章 项目全景与目标

### 1.1 项目要解决什么问题

公开的 IDS（Intrusion Detection System，入侵检测系统）流水线每天会产生海量告警，但告警的结构化程度很低。安全运营中心（SOC）的应对只有两条路：要么靠人（慢）、要么靠静态规则（脆弱）。而**攻防交互在文献中是一个定义良好的二人零和序贯博弈**——求解它的算法都有成熟的方法。

本项目要做的事，是把**离线博弈树搜索的结论搬到在线决策流水线上**。具体问题是：在一个轻量化的攻防博弈模型上，4 种搜索算法（Minimax / α-β 剪枝 / UCT-MCTS / MCTS+神经价值网络 / MCTS+LLM 先验）哪个最适合"每条 syslog 进来、1 秒内必须返回一条防御动作"的场景？

### 1.2 项目的两个"半"

仓库刻意分成了两半，但**复用同一份算法实现**：

```mermaid
flowchart LR
    subgraph "experiments/ (离线实验)"
        E1[IntrusionGame<br/>博弈模型]
        E2[4 种搜索算法]
        E3[sweep / 消融 / 统计检验]
        E1 --> E2 --> E3
    end
    subgraph "decision_engine + controller + translator (在线系统)"
        S1[translator<br/>syslog → 5 维状态]
        S2[decision_engine<br/>FastAPI HTTP]
        S3[controller<br/>主循环 + 下发]
        S4[simulation_env<br/>合成 syslog]
        S1 --> S2 --> S3
        S4 -.生成日志.-> S1
    end
    E2 -. sys.path 注入复用 .-> S2
```

`decision_engine/game_model.py` 通过 `sys.path` 注入直接 `import experiments.env.intrusion_game.IntrusionGame` 与 `experiments.search.minimax_alpha_beta.alpha_beta`——**算法只实现一次**。

### 1.3 核心结论（先看结果再看细节）

| 算法 | 胜率（防御方） | 单次决策时延 | 是否可生产 |
|---|---|---|---|
| Minimax | 随 `p` 变化 | ~600 ms | 是（基线） |
| **α-β（depth=3）** | `p ≥ 0.40` 时最优 | **~150 ms** | **是（默认）** |
| UCT-MCTS | 中等 | ~1.2 s（200 模拟） | 勉强 |
| MCTS + 神经价值网络 | `p ∈ [0.25, 0.40]` 时 +20 个百分点 | ~1.8 s | 研究 |
| MCTS + LLM 先验 | ~28% | ~2.5 s | 否（超预算） |

> **`p` 表示 IDS 单次动作的检测概率**，是博弈最敏感的输入参数。

### 1.4 目录结构速览

```
.
├── experiments/                # 离线实验（算法本体 + sweep + 训练）
│   ├── env/intrusion_game.py   # 5 维攻防博弈环境（纯标准库）
│   ├── search/                 # minimax / alpha_beta / mcts
│   ├── value_network/          # 神经价值网络（PyTorch）
│   ├── llm_prior/              # LLM 先验（OpenAI 兼容）
│   ├── data_calibration/       # CIC-IDS2017 → p 的校准
│   └── figures/                # 6 张实验图表
├── decision_engine/            # FastAPI：POST /decide、GET /health
├── translator/                 # syslog → 5 维状态（regex / llm 两个后端）
├── controller/                 # 主循环：监听 syslog → /decide → 下发
├── simulation_env/             # 合成 syslog 生成器（无需真实设备）
├── system_smoke_tests/         # 端到端冒烟
└── scripts/                    # 辅助脚本（含 smoke_e2e.py）
```

### 1.5 阅读这一章之后的路径

- 想知道"为什么要建模成博弈" → 第 2 章
- 想知道"4 个算法各自做了什么" → 第 4–8 章
- 想知道"系统是怎么串起来的" → 第 9 章
- 想知道"项目哪里还不够好" → 第 11 章

---

## 第 2 章 问题建模：把"网络防御"变成"博弈搜索"

### 2.1 为什么选"博弈"

把网络攻防建模为博弈有三条理由：

1. **动作空间可枚举**：攻击方能做的事收敛到 Kill-Chain（杀伤链）的几个阶段（侦察 / 渗透 / 提权 / 渗出），防守方能做的事收敛到几条 ACL/路由策略。
2. **收益可近似零和**：攻击方得手，防守方失分；反之亦然。把收益矩阵调成 defender = −attacker，就把问题简化成标准二人零和。
3. **算法成熟**：Minimax / α-β / MCTS 都有几十年的工程实践，可以直接对照。

但**真实的网络博弈是部分可观测、信息不完全、时间尺度不一致**——这里做的简化是"把信息完全化、把时间步离散化"，代价就是后面会提到的"奖励塑形靠手工、状态空间不包含真实流量"。

### 2.2 状态：5 维向量

```python
# experiments/env/intrusion_game.py:36-45
@dataclass
class State:
    phase: int = 0           # 0..num_phases-1   (侦察 / 渗透 / 提权 / 渗出)
    traffic: Dict[str, float] = field(default_factory=dict)
    alerts: int = 0          # 本轮累计告警数
    defender_budget: float = 10.0   # 防守方剩余预算
    attacker_budget: float = 10.0   # 攻击方剩余预算
    detection_prob: float = 0.7     # IDS 当前检测概率（最敏感输入）
    intrusion_active: bool = True
```

> **HTTP 接口只接受 5 维**：`phase / alerts / defender_budget / attacker_budget / detection_prob`（参见 `decision_engine/schemas.py:42-77`）。`traffic` 与 `intrusion_active` 是博弈内部细节，不暴露给外部。

| 字段 | 取值范围 | 含义 |
|---|---|---|
| `phase` | `{recon, exploit, action, exfil}` = `{0,1,2,3}` | 攻击者杀伤链阶段 |
| `alerts` | `[0, 10]` | 本轮累计告警数 |
| `atk_budget`、`def_budget` | `[0, 5]`（实际归一到 `[0, 20]`） | 双方剩余行动预算 |
| `p` | `[0, 1]` | 单次动作的检测概率。最敏感参数 |

### 2.3 动作空间

```python
# experiments/env/intrusion_game.py:61-77
self.attack_categories = ["scan", "exploit", "dos", "exfil"]
self.defender_actions = [
    "observe", "alert", "block", "isolate",
    "raise_threshold", "reassign_resources",
]
```

- 攻击方：4 类（侦察 / 渗透 / DoS / 渗出），每类 cost = 1.0
- 防守方：6 类，cost 表（`legal_actions` 第 100-105 行）：

```python
cost = {
    "alert": 0.5,
    "block": 1.0,
    "isolate": 2.0,
    "raise_threshold": 0.5,
    "reassign_resources": 1.5,
}.get(name, 1.0)
```

注意 `observe` 的 cost = 0，所以它在任何预算下都合法（这也是为什么搜索总会把 `observe` 当兜底动作）。

### 2.4 收益结构（reward shaping）

```python
# experiments/env/intrusion_game.py:105-167 (摘录)
def step(self, attacker_action, defender_action):
    s = self._state
    detected = self.rng.random() < s.detection_prob
    reward_attacker = 0.0
    if attacker_action.name == "scan":
        reward_attacker += 0.2
        if defender_action.name == "block":
            reward_attacker -= 0.2
            s.detection_prob = min(0.95, s.detection_prob + 0.05)
    elif attacker_action.name == "exploit":
        reward_attacker += 0.4 if not detected else 0.0
        if defender_action.name in ("block", "isolate") and detected:
            reward_attacker -= 2.5
    # ... dos / exfil 类似
    if detected:
        reward_attacker -= 0.3
        s.alerts += 1
    reward_defender = -reward_attacker
```

要点：

- **零和**：`reward_defender = -reward_attacker`（`intrusion_game.py:155`）。
- **检测是随机**：每次 step 都会投一次骰子，这意味着同一对动作在不同 seed 下可能得到截然不同的奖励。这是为什么 MCTS 在这里比 α-β 更"对路"——MCTS 可以做多次模拟平均掉随机性，而 α-β 在 depth=3 内只能看到 1 个采样。
- **奖励塑形是手工的**：每个动作对（attack, defense）都有一个硬编码的奖励增量。这不是从数据学来的，是分析师按经验写的——第 11 章会指出这是个局限。

### 2.5 终止条件

```python
# experiments/env/intrusion_game.py:166-175
def is_terminal(self):
    if self._steps_taken >= self.max_steps:
        return True
    if s.defender_budget <= 0.0 and s.attacker_budget <= 0.0:
        return True
    if s.phase >= self.num_phases - 1 and s.attacker_budget <= 0.0:
        return True
    return False
```

3 个出口：步数耗尽 / 双方预算都耗尽 / 攻击者完成杀伤链且没预算。

### 2.6 终值评估（heuristic leaf value）

博弈在 depth 内不会终止，所以搜索需要一个**启发式终值函数**。`experiments/search/minimax_alpha_beta.py:21-31`：

```python
attacker_advantage = (
    0.5  * state.phase
    + 0.05 * state.attacker_budget
    - 0.20 * state.alerts
    - 0.30 * state.detection_prob
)
return attacker_advantage
```

含义：阶段越靠后、攻击者预算越多、告警越少、检测概率越低，对攻击者越有利。这是一个**攻击者视角**的标量；搜索在 `maximizing=True` 时直接最大化它，等价于最大化防守者收益的相反数。

### 2.7 形式化记号

| 记号 | 含义 |
|---|---|
| `S` | 状态空间，5 维 |
| `A_a(s)` | 状态 `s` 下攻击方合法动作集（4 个） |
| `A_d(s)` | 状态 `s` 下防守方合法动作集（≤ 6 个，受预算约束） |
| `T(s, a_a, a_d)` | 状态转移函数（同时动作，进入新状态） |
| `R(s, a_a, a_d) ∈ R` | 攻击者收益，零和 |
| `γ = 0.95` | MCTS 折扣因子 |
| `c = √2` | MCTS UCB1 探索常数 |

博弈结构是**同时移动编码为单步**（攻击方与防守方在同一 `step()` 里都选动作），不是真正的交替。这在第 11 章被列为一项重要限制。

### 2.8 为什么 `state_encoder` 是 10 维

```python
# experiments/env/state_encoder.py:10-23
FEATURE_NAMES = [
    "phase", "alerts", "defender_budget", "attacker_budget",
    "detection_prob",
    "scan_events", "exploit_events", "dos_events", "exfil_events",
    "intrusion_active",
]
```

前 5 个就是 State 的 5 维字段，后 5 个是 `traffic` 字典里的累计计数 + 一个布尔标志。**这套 10 维特征同时被神经价值网络用作输入**（参见第 7 章）。

---

## 第 3 章 数据校准：把真实流量接到博弈参数

### 3.1 校准要回答的问题

博弈模型有一个**最重要的连续参数**：`detection_prob`（每次动作的检测概率）。它直接影响 α-β / MCTS 的动作选择（`block` / `isolate` 是否值得）。如果这个参数设得太高，防守方动辄花大代价去阻断，浪费预算；如果设得太低，防守方只敢 `observe`，被渗透。

校准步骤把公开 IDS 数据集（CIC-IDS2017、NSL-KDD、NF-UQ-NIDS）的标签映射到 `p`，产出 `experiments/data_calibration/calibration.json`。

### 3.2 校准的核心假设

> 在一个混合的真实流量样本里，"被检测到的攻击占比"就是 IDS 在生产环境的近似检测概率。

以 CIC-IDS2017 为例：

```json
// experiments/data_calibration/calibration.json (摘录)
{
  "detection_prob": 0.145,
  "primary_dataset": "CIC-IDS2017",
  "primary_attack_distribution": {
    "Benign": 0.8546,
    "DoS Hulk": 0.0747,
    "DDoS": 0.0553,
    ...
  },
  "all_datasets": {
    "cic_ids2017": {
      "total_records": 2313810,
      "benign_ratio": 0.8546,
      "attack_ratio": 0.1454,
      "detection_prob_estimate": 0.1454
    }
  }
}
```

含义：CIC-IDS2017 中只有约 14.5% 的流量是攻击——这相当于"IDS 把所有流量一视同仁地标记，平均下来检测概率约为 0.145"。**这是一个偏低的估计**，因为真实 IDS 会对已知攻击用高敏感度规则。

### 3.3 三个数据集，三个 `p`

| 数据集 | 攻击占比 | 估计 `p` | 角色 |
|---|---|---|---|
| CIC-IDS2017 | 14.5% | 0.145 | 主实验、价值网络训练 |
| NSL-KDD | 48.1% | 0.481 | 算法基线验证、消融 |
| NF-UQ-NIDS | 100% | 1.000 | 跨数据集泛化（极端） |

### 3.4 配置文件里的不一致（**坑 1**）

`experiments/data_calibration/calibration.json` 给出 `p ≈ 0.145`，但 `decision_engine/config.py:27` 默认 `DETECTION_PROB = 0.23`，且 `translator/log_parser.py:108` 的 regex baseline 也是 0.23：

```python
# decision_engine/config.py:27
DEFAULT_DETECTION_PROB = float(os.environ.get("DECISION_DETECTION_PROB", "0.23"))
```

**实际跑起来时 `p` 是从 syslog 内容里临时取的**，engine config 里那个 0.23 是 fallback，几乎不被使用。这个不一致是第 11 章要讨论的"已知问题"之一。

### 3.5 价值网络训练数据怎么来的

`experiments/value_network/train.py` 用 `pandas.read_parquet` 直接读 `data/CIC-IDS2017/*.parquet`，每个 parquet 文件按 attack / benign 等比采样（`load_cic_states` 整体位于 107-170 行，下面是循环片段）：

```python
# experiments/value_network/train.py:130-170 (摘录)
n_samples = 100_000
attack_samples = n_samples // 2
benign_samples = n_samples - attack_samples
for pfile in pq_files:
    df = pd.read_parquet(pfile)
    is_attack = df["Label"] != "Benign"
    df_attack = df[is_attack]
    df_benign = df[~is_attack]
    n_att = min(remaining_attack, len(df_attack))
    n_ben = min(remaining_benign, len(df_benign))
    # 各采 n_att / n_ben 行
```

把每一行映射为 10 维 `state`（参见第 7 章），打上 `Label != "Benign" → y=1.0`，`else → y=0.0`。**注意这个 10 维里前 5 个是硬编码常量**（phase=0、budget=10、p=0.23），信号只来自后 5 个流量统计——这是训练数据偏差的一个重要来源。

---

## 第 4 章 算法 1：Minimax（极小极大搜索）

### 4.1 算法要回答的问题

给定当前状态 `s`，选一个防守动作 `a_d`，使"在最坏情况下（攻击者选最优反制）的累积攻击者收益"最小。形式化：

\[
\max_{a_d \in A_d(s)} \min_{a_a \in A_a(s)} \Big[ R(s, a_a, a_d) + \min_{a'_d \in A_d(s')} \max_{a'_a \in A_a(s')} \big[ R(s', a'_a, a'_d) + \cdots \big] \Big]
\]

由于零和（`R_defender = -R_attacker`），`max-min` 对防守方等价于 `max` 攻击者收益的相反数。实现里用 `maximizing=True` 把所有节点统一视为"最大化攻击者收益"——根节点返回攻击者收益，调用方取反。

### 4.2 直觉

```mermaid
flowchart TD
    R["根 (depth=3, 当前状态)<br/>maximizing=True<br/>选防守动作"]
    A1["attack: scan"] --> D1a
    A1["attack: scan"] --> D1b
    A1["attack: scan"] --> D1c
    A2["attack: exploit"] --> D2a
    A2 --> D2b
    A3["attack: dos"] --> D3a
    A3 --> D3b
    A4["attack: exfil"] --> D4a
    A4 --> D4b
    R --> A1 & A2 & A3 & A4
    D1a["def: block"] --> H1["启发式叶值"]
    D1b["def: alert"] --> H2["..."]
    D1c["def: observe"] --> H3["..."]
```

根是攻击者视角的 max 节点（对攻击者来说，他要从所有 `a_d` 中挑那个让攻击者收益最大的）。**但实际决策者是防守方**，所以 engine 会取反得到 `defender_action`（参见 `decision_engine/game_model.py:184`：`defender_action = pair[1]`）。

### 4.3 伪代码

```text
function minimax(game, depth, maximizing, stats):
    if depth == 0 or game.is_terminal():
        return _terminal_value(game.state(), depth), None
    legal_a = game.legal_actions("attacker")   # 4 个
    legal_d = game.legal_actions("defender")   # ≤6 个
    if maximizing:
        best_value = -∞; best_pair = None
        for a in legal_a:
            for d in legal_d:
                child = game.clone()
                child.set_state(state, steps_taken=game._steps_taken)
                child.step(a, d)
                value, _ = minimax(child, depth-1, False, stats)
                if value > best_value:
                    best_value = value; best_pair = (a, d)
        return best_value, best_pair
    else:
        # 攻击者 min：等价的 max-min 翻转
        best_value = +∞; best_pair = None
        for a in legal_a:
            for d in legal_d:
                ...
                value, _ = minimax(child, depth-1, True, stats)
                if value < best_value:
                    best_value = value; best_pair = (a, d)
        return best_value, best_pair
```

### 4.4 代码实现

```python
# experiments/search/minimax_alpha_beta.py:52-90
def minimax(game, depth, maximizing, stats=None):
    if stats is None:
        stats = SearchStats()
    state = game.state()
    stats.nodes_visited += 1
    if depth == 0 or game.is_terminal():
        stats.depth_reached = max(stats.depth_reached, depth)
        return _terminal_value(state, depth), None

    legal_a = game.legal_actions("attacker", state)
    legal_d = game.legal_actions("defender", state)
    legal_a = _order_actions(legal_a, state, "attacker")
    legal_d = _order_actions(legal_d, state, "defender")

    if maximizing:
        best_value = float("-inf")
        best_pair = None
        for a in legal_a:
            for d in legal_d:
                child = game.clone()
                child.set_state(state, steps_taken=game._steps_taken)
                result = child.step(a, d)
                value, _ = minimax(child, depth - 1, False, stats)
                if value > best_value:
                    best_value = value
                    best_pair = (a, d)
        return best_value, best_pair
    # ... min 分支类似
```

### 4.5 复杂度分析

- **分支因子**：`|A_a| × |A_d| = 4 × 6 = 24`（在预算充足时）
- **depth=3 时**：节点数 ≈ 24³ ≈ 13,824（最坏情况）
- **深度优先递归**：每次递归需要 `game.clone()` + `set_state()` + `step()`——**关键的开销在 clone 与 set_state 的深拷贝**，不是搜索本身
- **wall-clock**：~600 ms（在 depth=3、Python 标准库、零外部依赖的条件下）

### 4.6 优缺点

| 优点 | 缺点 |
|---|---|
| 算法最简单 | 不剪枝、深度浅；`p` 漂移相变区间表现差 |
| 没有超参数 | 完全没有利用历史信息 / 价值估计 |
| 终值函数可控 | 同一对动作的奖励方差来自 `rng.random() < p` 的随机检测，没法被搜索看到 |

---

## 第 5 章 算法 2：α-β 剪枝（在线引擎默认）

### 5.1 为什么 α-β 是默认

Minimax 在本项目里只是基线。**真正在线服务的算法是 α-β**（`decision_engine/config.py:13`：`DEFAULT_ALGORITHM = "alpha_beta"`），因为：

1. 同样的深度下，α-β 用**走法排序**把强剪枝提前触发，实际访问节点数远小于 Minimax
2. 在 `p ≥ 0.40` 的区间，α-β 的胜率和 Minimax 持平甚至略高
3. 时延从 ~600 ms 降到 ~150 ms——刚好压在 1 秒预算内

### 5.2 数学：α 与 β

定义两个搜索窗口：

- `α` = 当前路径上 max 层（攻击者）的下确界
- `β` = 当前路径上 min 层（防守方）的上确界

**cut-off 条件**：

\[
\alpha \geq \beta \quad \Rightarrow \quad \text{剪掉剩余兄弟节点}
\]

直觉：一旦 max 层发现一个值 `≥ β`，min 层绝对不会走这条路（它可以选前面那个更小的兄弟），所以 max 层后面看到的更小值都没用。反之亦然。

### 5.3 走法排序

α-β 的剪枝效率极度依赖**先访问强动作**。本项目的走法排序用了一张查表（`minimax_alpha_beta.py:33-46`）：

```python
priority = {
    "block": 0, "isolate": 1, "alert": 2, "raise_threshold": 3,
    "reassign_resources": 4, "observe": 5,
    "exfil": 0, "exploit": 1, "dos": 2, "scan": 3,
}
return sorted(actions, key=lambda a: priority.get(a.name, 99))
```

即防守方：先 `block`、再 `isolate`、再 `alert`、…、`observe` 最后。攻击方：先 `exfil`（最高阶段、奖励最高）、再 `exploit`、再 `dos`、最后 `scan`。**这是一个基于领域知识的固定序**，不是 killer move / history heuristic。

> 注意这个序**不依赖当前状态**，意味着同一排序在所有节点都生效。优点是简单可解释；缺点是当 `p` 高时 `observe` 应该是好的兜底动作（因为反正会被检测），但它排在最后，没法在 `p ≥ 0.7` 的状态下吃到剪枝红利。

### 5.4 代码实现

```python
# experiments/search/minimax_alpha_beta.py:97-157
def alpha_beta(game, depth, maximizing,
               alpha=float("-inf"), beta=float("inf"),
               order_actions=True, stats=None):
    if stats is None:
        stats = SearchStats()
    state = game.state()
    stats.nodes_visited += 1
    if depth == 0 or game.is_terminal():
        stats.depth_reached = max(stats.depth_reached, depth)
        return _terminal_value(state, depth), None

    legal_a = game.legal_actions("attacker", state)
    legal_d = game.legal_actions("defender", state)
    if order_actions:
        legal_a = _order_actions(legal_a, state, "attacker")
        legal_d = _order_actions(legal_d, state, "defender")

    best_pair = None
    if maximizing:
        value = float("-inf")
        for a in legal_a:
            for d in legal_d:
                child = game.clone()
                child.set_state(state, steps_taken=game._steps_taken)
                child.step(a, d)
                child_value, _ = alpha_beta(child, depth - 1, False,
                                            alpha, beta, order_actions, stats)
                if child_value > value:
                    value = child_value
                    best_pair = (a, d)
                if value > alpha:
                    alpha = value
                if alpha >= beta:
                    stats.nodes_pruned += 1
                    return value, best_pair
        return value, best_pair
    else:
        value = float("inf")
        for a in legal_a:
            for d in legal_d:
                child = game.clone()
                child.set_state(state, steps_taken=game._steps_taken)
                child.step(a, d)
                child_value, _ = alpha_beta(child, depth - 1, True,
                                            alpha, beta, order_actions, stats)
                if child_value < value:
                    value = child_value
                    best_pair = (a, d)
                if value < beta:
                    beta = value
                if alpha >= beta:
                    stats.nodes_pruned += 1
                    return value, best_pair
        return value, best_pair
```

### 5.5 伪代码（与代码一一对应）

```text
function alpha_beta(node, depth, α, β, maximizing):
    if depth == 0 or terminal(node):
        return V_leaf(node)
    order = sort_moves(node.legal_moves)         # 走法排序
    if maximizing:
        v = -∞
        for each move in order:
            child = apply(node, move)
            v = max(v, alpha_beta(child, depth-1, α, β, False))
            α = max(α, v)
            if α ≥ β: return v                    # cut-off
        return v
    else:
        v = +∞
        for each move in order:
            child = apply(node, move)
            v = min(v, alpha_beta(child, depth-1, α, β, True))
            β = min(β, v)
            if α ≥ β: return v
        return v
```

### 5.6 复杂度

- **理想**：`O(b^(d/2))`（完美排序下，分支因子从 b 降到 √b）
- **本项目实际**：~150 ms vs Minimax 的 ~600 ms，约 4× 加速；意味着**走法排序让分支因子从 24 降到约 6**——强排序在 `p ≥ 0.4` 时接近最优
- **剪枝数**通过 `stats.nodes_pruned` 暴露在 `/decide` 响应的 `search_stats` 字段

### 5.7 为什么 α-β 在 `p ∈ [0.25, 0.40]` 表现差

当 `p` 在 0.25–0.40 这个相变区间时，**搜索深度内的随机性显著放大**：单步检测概率 0.30 → 3 步内至少被检测一次的概率 ≈ 1−(1−0.3)³ ≈ 0.66。但搜索只能看到 1 个采样（一次 step 只投一次骰子），**没法对同一动作-状态对做多次评估**。结果就是 α-β 选择的动作方差巨大，相变区胜率从 `p=0.40` 时的 ~75% 掉到 `p=0.25` 时的 ~50%。

这正是 MCTS 适合的位置——多次模拟可以把方差平均掉。第 6 章展开讲。

---

## 第 6 章 算法 3：UCT-MCTS（蒙特卡洛树搜索）

### 6.1 为什么需要 MCTS

α-β 在 `p` 偏低时表现差，根因是**它对每个状态只看一次**。MCTS（Monte Carlo Tree Search，蒙特卡洛树搜索）的核心想法是：**对当前状态做 N 次完整模拟，用平均结果估计每个根动作的价值**。这等于把 α-β 的"看一次"换成"看 N 次取平均"，对**随机检测**（`rng.random() < p`）特别有效。

### 6.2 UCB1 公式

MCTS 在每一步用**UCB1**（Upper Confidence Bound）平衡"利用已知好动作"与"探索未知动作"：

\[
\text{UCB1}(s, a) = Q(s, a) + c \cdot \sqrt{\frac{\ln N(s)}{N(s, a)}}
\]

其中：

- `Q(s, a) = sum_value / N(s, a)`——动作 `a` 的平均收益
- `N(s)`——状态 `s` 的访问次数
- `N(s, a)`——动作 `a` 被选中的次数
- `c = √2`——探索常数（`experiments/search/mcts.py:41`）

**根号项是关键**：访问越少的子节点，UCB 越高，被选中的概率越大。这避免了"已经访问 1000 次的烂动作一直占着根"的问题。

### 6.3 四阶段流程

```mermaid
flowchart LR
    S["Selection<br/>UCB1 选子节点"]
    E["Expansion<br/>遇到未访问的子节点"]
    R["Simulation/Rollout<br/>随机 or 价值网跑到终态"]
    B["Backpropagation<br/>沿路径回溯累加 value"]
    S --> E --> R --> B --> S
```

每次 simulation 完整跑完这四阶段一次。重复 `simulations` 次后，根节点取**访问次数最多**的子节点对应的动作（不是值最高——这是 MCTS 的标准做法，因为访问次数本身已经反映了置信度）。

### 6.4 一个关键技巧：minimax flip

`IntrusionGame.step()` 把双方动作编码为"同一时刻的联合动作"，但搜索视角需要在 max / min 层之间翻转。代码用了一行优雅的翻转（`mcts.py:65-77`）：

```python
# experiments/search/mcts.py:65-77
for key, child in node.children.items():
    exploitation = child.value if attacker_turn else -child.value
    exploration = self.c * math.sqrt(
        math.log(max(1, node.visits)) / max(1, child.visits)
    )
    score = exploitation + exploration
```

`attacker_turn=True` 时直接用子节点均值；`attacker_turn=False`（防守方视角）时取反。这样 UCB1 在两种视角下都能保持"高 = 好"。**`attacker_turn` 在每次 step 后翻转**（`mcts.py:142`：`attacker_turn = not attacker_turn`），但实际项目里因为游戏是同时动作，它只在 MCTS 内部树搜索时翻转，对应"对抗对手最优反制"的逻辑。

### 6.5 节点结构

```python
# experiments/search/mcts.py:15-29
@dataclass
class MCTSNode:
    state: State
    steps_taken: int
    visits: int = 0
    value_sum: float = 0.0
    children: Dict[Tuple[str, str], "MCTSNode"] = field(default_factory=dict)
    untried: List[Tuple[Action, Action]] = field(default_factory=list)
    action_lookup: Dict[Tuple[str, str], Tuple[Action, Action]] = field(default_factory=dict)
    parent: Optional["MCTSNode"] = None

    @property
    def value(self) -> float:
        return self.value_sum / self.visits if self.visits else 0.0
```

要点：

- `children` 的 key 是 `(attacker_action.name, defender_action.name)` 字符串对——避免把 Action 对象当 key
- `untried` 是一次扩展时**所有未访问的 (a_a, a_d) 对**，每次 pop 一个扩展
- `value` 是访问均值（防止除零：访问 0 时返回 0）

### 6.6 Rollout 的两种实现

```python
# experiments/search/mcts.py:81-110
def _rollout(self, game):
    if self.use_value_net and self._value_net is not None:
        cumulative = 0.0
        discount = 1.0
        for _ in range(self.rollout_depth):
            if game.is_terminal():
                break
            value = self._value_net.evaluate(game.state())
            cumulative += discount * value
            discount *= self.discount
            a_acts = game.legal_actions("attacker")
            d_acts = game.legal_actions("defender")
            game.step(self.rng.choice(a_acts), self.rng.choice(d_acts))
        return cumulative

    # 随机 rollout（默认）
    depth = 0
    cumulative = 0.0
    discount = 1.0
    while depth < self.rollout_depth and not game.is_terminal():
        a_acts = game.legal_actions("attacker")
        d_acts = game.legal_actions("defender")
        a = self.rng.choice(a_acts)
        d = self.rng.choice(d_acts)
        result = game.step(a, d)
        cumulative += discount * result.reward_attacker
        discount *= self.discount
        depth += 1
    cumulative += discount * _terminal_value(game.state(), 0)
    return cumulative
```

两版 rollout 的区别（`mcts.py:80-110`）：

| 维度 | 随机 rollout | 价值网 rollout |
|---|---|---|
| 步数 | 走到 `rollout_depth` 或 terminal | 同 |
| 价值估计 | 用实际 step 的 `reward_attacker` + 终值 | 用 `_value_net.evaluate(state)`，无真实步奖励 |
| 速度 | 慢（要模拟 step） | 快（一次神经网络前向） |
| 偏差 | 低（方差高） | 高（价值网有误差） |

注意：**当前生产路径用的是默认 `use_value_net=False`**，详见第 11 章。

### 6.7 完整 search 循环

```python
# experiments/search/mcts.py:113-180
def search(self, game, simulations, load_value_net=False):
    root_state = game.state()
    root = MCTSNode(state=root_state, steps_taken=game._steps_taken)
    self._expand(game, root)

    attacker_turn = True
    for _ in range(simulations):
        node = root
        sim_game = game.clone()

        # Selection
        while node.untried == [] and node.children:
            key = self._uct_select_key(node, attacker_turn)
            a, d = node.action_lookup[key]
            sim_game.step(a, d)
            node = node.children[key]
            attacker_turn = not attacker_turn

        # Expansion
        if node.untried:
            if self.policy_prior is not None:
                node.untried.sort(
                    key=lambda pair: -self.policy_prior(node.state, *pair)
                )
            pair = node.untried.pop(self.rng.randrange(len(node.untried)))
            sim_game.step(*pair)
            child = MCTSNode(
                state=sim_game.state(),
                steps_taken=sim_game._steps_taken,
                parent=node,
            )
            key = (pair[0].name, pair[1].name)
            node.children[key] = child
            if not sim_game.is_terminal():
                self._expand(sim_game, child)
            node = child

        # Simulation
        value = self._rollout(sim_game)

        # Backpropagation
        cur = node
        while cur is not None:
            cur.visits += 1
            cur.value_sum += value
            cur = cur.parent

    if not root.children:
        legal_a = game.legal_actions("attacker")
        legal_d = game.legal_actions("defender")
        return self.rng.choice(legal_a), self.rng.choice(legal_d), {"nodes": 1}

    best_key = max(root.children.items(), key=lambda kv: kv[1].visits)[0]
    a, d = root.action_lookup[best_key]
    return a, d, {"nodes": len(root.children)}
```

### 6.8 算法 3 vs 算法 2 的对比

| 维度 | α-β (depth=3) | UCT-MCTS (200 模拟) |
|---|---|---|
| 复杂度上限 | O(b^d) = 24³ | O(N · d) = 200 × 4 |
| 实际时延 | ~150 ms | ~1.2 s |
| 对随机检测的鲁棒性 | 差（只看一次） | 好（多次模拟） |
| `p ∈ [0.25, 0.40]` 表现 | ~50% 胜率 | ~65% 胜率 |
| `p ≥ 0.40` 表现 | ~75% 胜率（最优） | ~70% 胜率 |

> 关键 takeaway：**α-β 在 `p ≥ 0.40` 时反而比 MCTS 强**，因为动作收益的方差被"实际选择率高的动作被多次看到"放大，MCTS 的探索浪费在弱动作上。

---

## 第 7 章 算法 4：MCTS + 神经价值网络

### 7.1 核心想法

MCTS rollout 是项目里**最贵的部分**——每次 simulation 要随机走 4 步，每步涉及 `game.clone()` + `step()`。如果用一个**训练好的神经网络**代替随机 rollout，对每个状态直接输出"攻击者视角的价值估计"，就能：

1. **把 rollout 从 N 步变 1 步**——神经网络前向 ~1ms（GPU 上 < 0.1ms）
2. **减少方差**——神经网络把"未来 4 步的随机收益"压缩成一个标量
3. **引入先验**——神经网络的输出本质上是"如果按最优策略继续打，期望收益是多少"

### 7.2 网络结构

```python
# experiments/value_network/torch_value_net.py:36-50
class _ValueNet(nn.Module):
    def __init__(self, input_dim=10, hidden_dim=128):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),    # 10 → 128
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, hidden_dim),   # 128 → 128
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1),            # 128 → 1
        )

    def forward(self, x):
        return self.net(x).squeeze(-1)
```

要点：

- **3 层全连接**，无卷积、无注意力——10 维输入规模太小，复杂网络只会过拟合
- **LayerNorm** 而不是 BatchNorm——单样本推理时 BN 会失效
- **Dropout 0.1**——轻微正则化
- **输出 1 维**——攻击者视角的标量价值（正 = 攻击者有利）
- **~33K 参数**——非常小

### 7.3 训练数据与标签

`experiments/value_network/train.py:175-201`：

```python
def _row_to_state_feat(row):
    flow_dur   = float(row.get("Flow Duration", 0)) / 1e6
    fwd_pkts   = float(row.get("Total Fwd Packets", 0))
    bwd_pkts   = float(row.get("Total Backward Packets", 0))
    fwd_bytes  = float(row.get("Flow Bytes/s", 0)) / 1e6
    fwd_pktlen = float(row.get("Fwd Packet Length Mean", 0))
    bwd_pktlen = float(row.get("Bwd Packet Length Mean", 0))
    syn_count  = float(row.get("SYN Flag Count", 0))
    ack_count  = float(row.get("ACK Flag Count", 0))
    return [
        0.0,                                        # phase
        0.0,                                        # alerts
        10.0,                                       # defender_budget
        10.0,                                       # attacker_budget
        0.23,                                       # detection_prob
        min(fwd_pkts / 1000.0, 10.0),               # scan_events
        min(bwd_pkts / 1000.0, 10.0),               # exploit_events
        min(syn_count / 100.0, 10.0),               # dos_events
        min(ack_count / 100.0, 10.0),               # exfil_events
        1.0,                                        # intrusion_active
    ]
```

`y` 是二元标签：`Label != "Benign" → 1.0`、`Benign → 0.0`。**这不是真正的回归价值，而是对比学习风格**——网络学的是"区分攻击流量与正常流量"，不是"在当前状态下未来收益是多少"。

> ⚠️ **重要偏差**：10 维里前 5 个是硬编码常量（phase=0、budget=10、p=0.23），信号完全来自后 5 个流量统计。这意味着网络对 `phase / budget / detection_prob` 的变化完全没有感知——这与它在 MCTS rollout 里要替代"在真实博弈状态下的价值估计"的用途不一致。

### 7.4 训练循环

```python
# experiments/value_network/train.py:207-296
optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
criterion = nn.MSELoss()

for epoch in range(epochs):
    model.train()
    for batch_x, batch_y in loader:
        pred = model(batch_x)
        loss = criterion(pred, batch_y)
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
```

超参：

| 项 | 值 |
|---|---|
| Optimizer | AdamW, lr=1e-3, weight_decay=1e-4 |
| Scheduler | CosineAnnealingLR, T_max=epochs |
| Loss | MSE（回归到 0/1 标签） |
| Batch size | 512 |
| Epochs | 60 |
| Seed | 42 |
| 设备 | cuda 优先，否则 cpu |
| 梯度裁剪 | max_norm=1.0 |

### 7.5 推理接口

```python
# experiments/value_network/torch_value_net.py:109-126
def evaluate(self, state: State) -> float:
    x = torch.FloatTensor(encode_state(state)).to(self._device)
    x = (x - self._mean[0]) / self._std[0]
    with torch.no_grad():
        value = float(self._model(x.unsqueeze(0)).item())
    return value

def evaluate_batch(self, states):
    X = torch.stack([
        torch.FloatTensor(encode_state(s)) for s in states
    ]).to(self._device)
    X = (X - self._mean[0]) / self._std[0]
    with torch.no_grad():
        values = self._model(X).cpu().tolist()
    return values
```

`get_instance()` 是懒加载单例：第一次调用时从 `value_net.pt` 读 `model_state_dict` + `mean` + `std`，之后全局复用。**线程不安全**（class-level mutable state），仅限单线程实验。

### 7.6 与 MCTS 的集成

集成点是 `mcts.py::_rollout`（第 6.6 节已贴）。关键路径：

```text
MCTS.search(simulations=N)
  ├─ Selection：UCB1 选子节点
  ├─ Expansion：pop untried，建新节点
  ├─ Rollout：if use_value_net: 走 _value_net.evaluate(state) N 步
  │           else:              走 game.step 随机 N 步
  └─ Backpropagation：累加 value
```

打开神经价值网需要传 `use_value_net=True` + `load_value_net=True`：

```python
mcts = MCTS(seed=seed, rollout_depth=depth, use_value_net=True)
mcts.search(game, simulations=sims, load_value_net=True)
```

**实际生产路径并没传这两个 flag**——`decision_engine/game_model.py:189` 的代码是：

```python
# decision_engine/game_model.py:189
mcts = MCTS(seed=seed, rollout_depth=depth)
a, d, info = mcts.search(game, simulations=sims)
```

也就是 MCTS **只是名义上接入了生产路径，实际上从未用上价值网**。这是第 11 章的核心问题之一。

### 7.7 性能

- **未启用价值网**：MCTS 200 模拟，约 1.2 s
- **启用价值网**：理论上 ~1.8 s（**多出来的时间来自 GPU 启动 + 张量传输**，实际在 RTX 4090 上应该比纯 rollout 快，但项目里没做基准）
- **胜率**：在 `p ∈ [0.25, 0.40]` 区间，比纯 MCTS 高 ~20 个百分点（来自 README 的实验结论）

### 7.8 CPU 备胎：线性价值网络

在没有 GPU / 没训练好的 PyTorch 权重时，`experiments/value_network/linear_value_net.py` 提供一个**纯 NumPy 风格的内积计算**作为 fallback：

```python
# experiments/value_network/linear_value_net.py:18-30
DEFAULT_WEIGHTS = [
    0.45,   # phase
    -0.20,  # alerts
    0.05,   # defender_budget
    0.05,   # attacker_budget
    -0.30,  # detection_prob
    0.05,   # scan_events
    0.10,   # exploit_events
    0.10,   # dos_events
    0.20,   # exfil_events
    0.00,   # intrusion_active
]
```

10 个手调权重 + 一次 `sum(w_i * x_i)`。**本质上是手工设计的线性价值评估**——等价于一个超简化的线性回归。它的优势是无依赖、可解释；劣势是精度差。`experiments/value_network/heuristic.py::policy_prior` 也用这个网络。

---

## 第 8 章 算法 5：MCTS + LLM 先验

### 8.1 核心想法

神经价值网络在 MCTS rollout 里替换"随机模拟"。LLM 先验在另一个地方发力：**在 MCTS 扩展阶段告诉搜索"哪些动作更像好的"**——即用大模型对当前状态的判断排序未尝试的动作。

直觉：大语言模型在大量文本上学到了"网络安全场景下什么样的响应更合理"的常识，让它做"软策略"可以让搜索从一开始就更倾向好动作。

### 8.2 接口形态

`experiments/llm_prior/client.py::make_policy_prior_from_llm` 返回一个闭包：

```python
# experiments/llm_prior/client.py:215-260 (摘录)
def policy_prior(state, attacker_action, defender_action) -> float:
    state_dict = {
        "phase": state.phase,
        "alerts": state.alerts,
        "detection_prob": float(state.detection_prob),
        "defender_budget": float(state.defender_budget),
        "attacker_budget": float(state.attacker_budget),
    }
    cache_key = (
        state.phase, state.alerts,
        round(float(state.detection_prob), 2),
        round(float(state.defender_budget), 1),
        round(float(state.attacker_budget), 1),
    )
    if cache and cache_key in _cache:
        decision = _cache[cache_key]
    else:
        decision = get_llm_decision(state_dict, model=model)
        if cache:
            _cache[cache_key] = decision

    recommended = decision["recommended_action"]
    confidence = float(decision.get("confidence", 0.5))

    if defender_action.name == recommended:
        return min(0.9, 0.3 + 0.6 * confidence)
    elif defender_action.name == "observe":
        return 0.2 + 0.1 * (1 - confidence)
    else:
        return 0.05 + 0.1 * (1 - confidence)
```

签名是 `(state, attacker_action, defender_action) -> float ∈ (0,1)`，与 `mcts.py::MCTS.__init__` 的 `policy_prior` 参数一致。

### 8.3 先验公式

LLM 返回 `{sentiment, recommended_action, confidence}`，转化为先验概率：

\[
\text{prior}(a_d) =
\begin{cases}
\min(0.9, \; 0.3 + 0.6 \cdot \text{confidence}) & \text{if } a_d = \text{recommended} \\
0.2 + 0.1 \cdot (1 - \text{confidence}) & \text{if } a_d = \text{"observe"} \\
0.05 + 0.1 \cdot (1 - \text{confidence}) & \text{otherwise}
\end{cases}
\]

数值含义：

| 场景 | `confidence=0.0` | `confidence=0.5` | `confidence=1.0` |
|---|---|---|---|
| LLM 推荐的动作 | 0.30 | 0.60 | 0.90 |
| LLM 没推荐 `observe` | 0.30 | 0.25 | 0.20 |
| LLM 没推荐其他 | 0.15 | 0.10 | 0.05 |

**`observe` 始终有一个 floor 0.2-0.3**——这是为了让搜索保留"观察"这个动作的最低可能性，避免在 LLM 偶尔失误时永远选不到它。

### 8.4 LLM 调用细节

```python
# experiments/llm_prior/client.py:48-53
SYSTEM_PROMPT = """\
你是一个网络安全防守决策模型。根据状态 JSON 输出一个 JSON：
{"sentiment":"calm"|"alert"|"critical","recommended_action":"observe"|"alert"|"block"|"isolate"|"raise_threshold"|"reassign_resources","confidence":0.0~1.0}
**不要输出思考过程，不要 markdown 代码块，直接输出 JSON。**"""
```

```python
# experiments/llm_prior/client.py:79-170
def get_llm_decision(state_dict, model=DEFAULT_MODEL, temperature=0.3, max_retries=2):
    client = get_client()
    user_content = json.dumps(state_dict, ensure_ascii=False)
    for attempt in range(max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user",   "content": user_content},
                ],
                temperature=0.3,
                max_tokens=128,
            )
            # ... 解析 markdown / think 块、提取 JSON
```

要点：

- 默认 gateway：`http://aigw.dlut.edu.cn/v1`（`client.py:32`）
- 默认模型：`Qwen3.5-35B-A3B`（**这不是真实存在的模型名**——可能写错了）
- **重试策略**：429 限流等 5s 重试；网络错误指数退避 `2**attempt`；JSON 解析失败直接 fallback
- **`max_tokens=128`**：故意压小，避免模型输出长篇解释
- **`enable_thinking=False`**（本地 `api_server.py`）：3-5× 加速
- **缓存**：相同 state（按 5 个量化字段分组）只调一次

### 8.5 与 MCTS 的集成

集成点在 `mcts.py:145-152`：

```python
# experiments/search/mcts.py:145-152
if node.untried:
    if self.policy_prior is not None:
        node.untried.sort(
            key=lambda pair: -self.policy_prior(node.state, *pair)
        )
    pair = node.untried.pop(self.rng.randrange(len(node.untried)))
```

**意图是用先验排序让好动作排在前面**——理想情况下随机 pop 命中前面的概率更高。但这里有个关键 bug：`rng.randrange(len(node.untried))` 是**均匀随机**的，排序对采样分布**没有影响**。要先验真正起作用，应该用 `rng.choices(..., weights=...)` 或在根节点加 Dirichlet 噪声。第 11 章会展开。

### 8.6 本地 Qwen3 服务（可选）

`experiments/llm_prior/api_server.py` 提供一个**完全本地化的 Qwen3-8B OpenAI 兼容服务**，避免对外部网关的依赖：

```python
MODEL_PATH = "/root/autodl-tmp/models/Qwen3-8B/..."  # AutoDL 平台专用路径
MAX_TOKENS = 256
TEMPERATURE = 0.3
ENABLE_THINKING = False   # 注释说 3-5× 加速
```

启动：`python -m experiments.llm_prior.api_server` 监听 `:8000`，提供 `POST /v1/chat/completions`、`GET /v1/models`、`GET /health`。

### 8.7 性能

- 单次 LLM 调用：~3.1 s（Qwen3-35B）
- 60s client timeout
- **MCTS 决策总时延**：~2.5 s（单次调用 + 几百次模拟）
- **超出 1 秒预算**——只作研究路径，不上线

### 8.8 局限

| 维度 | 评估 |
|---|---|
| 先验质量 | 取决于 LLM 的网络安全知识——Qwen3 在 7B 量级上对"phase=2, alerts=10"这种状态能给出合理动作 |
| 缓存粒度 | 按 `(phase, alerts, p, def_budget, atk_budget)` 量化分组——5 维都被量化到 1 位小数，缓存命中率高 |
| **忽略 attacker_action** | 第 2 个参数从未被读取（`client.py:225-260`），意味着 LLM 没看到对手选了啥就给先验 |
| Latency | 3s 远超预算 |
| 离线 fallback | `_fallback_decision()` 返回 `alert + 0.5`，但**在 production 路径根本没调用 `make_llm_prior_fn`** |

---

## 第 9 章 系统搭建：端到端流水线

### 9.1 整体数据流

```mermaid
flowchart LR
    A[simulation_env<br/>syslog_generator] -->|追加日志| B[simulation_env/<br/>syslog_stream.log]
    B -->|tail| C[controller/<br/>SyslogTail]
    C -->|新增行| D[translator/<br/>log_parser]
    D -->|5维状态| E[controller/<br/>DecisionClient]
    E -->|HTTP POST| F[decision_engine<br/>FastAPI]
    F -->|alpha_beta / MCTS| G[experiments/<br/>search/]
    G -->|defender_action| F
    F -->|JSON 响应| E
    E -->|action| H[controller/<br/>action_dispatcher]
    H -->|dry_run / ssh| I[路由器]
```

### 9.2 5 个模块的角色

| 模块 | 角色 | 入口 |
|---|---|---|
| `decision_engine/` | FastAPI 服务，`POST /decide` + `GET /health` | `make engine`（uvicorn :8000） |
| `translator/` | syslog → 5 维状态，regex/llm 两个后端 | `python -m translator.log_parser` |
| `controller/` | 主循环：监听 → 翻译 → 决策 → 下发 | `make controller` |
| `simulation_env/` | 合成 syslog 生成器，不需要真实设备 | `make sim` |
| `system_smoke_tests/` | 端到端冒烟测试（in-process engine） | `make test` |

### 9.3 Module 1：translator

#### 9.3.1 regex 后端

`translator/log_parser.py:71-78` 定义了 6 条 first-match-wins 的关键词规则：

```python
_KEYWORD_PATTERNS = [
    (re.compile(r"\b(botnet|exfil|c2\s*beacon|outgoing.*base64.*http)\b", re.I), 3, 0.80),
    (re.compile(r"\b(privilege.*escal|infiltration|rootkit)\b", re.I), 2, 0.70),
    (re.compile(r"\b(ddos|dos\s*(hulk|slowloris|goldeneye)|syn\s*flood|udp\s*flood)\b", re.I), 1, 0.55),
    (re.compile(r"\b(sql\s*injection|xss|web\s*attack|brute.*force|patator)\b", re.I), 1, 0.65),
    (re.compile(r"\b(exploit|heartbleed|buffer\s*overflow)\b", re.I), 1, 0.60),
    (re.compile(r"\b(portscan|port\s*scan|probe|nmap|satan)\b", re.I), 0, 0.50),
]
```

**第一条命中 `botnet/exfil/c2 beacon/outgoing...base64.http` → phase=3、p=0.80**——这是最高阶段、最强检测概率。后面的规则按阶段降序排列。

后续字段计算（`log_parser.py:104-138`）：

- `alerts`：从行里 `re.search(r"(\d+)\s*packet", text, re.I)` 抓数字，没有则按 `phase > 0 ? 1 : 0` 给 0/1
- `defender_budget = 10 + Σ severity_deltas`，severity deltas 由 `denied/blocked/critical/alert` 关键词触发（`log_parser.py:81-87`）
- `attacker_budget = 10 - 1.5*phase - 0.5*alerts`——阶段越高、告警越多，攻击者预算越少
- `clamp()` 兜底，保证所有字段在允许范围内

#### 9.3.2 LLM 后端

`translator/log_parser.py:189-232` 调用 OpenAI 兼容的 LLM 网关，提示词在 `translator/prompts.py`：

```python
# translator/prompts.py:42-77 (摘录)
SYSTEM_PROMPT = textwrap.dedent("""\
你是一个网络安全态势感知模型。给定一段 IDS/防火墙/SIEM 告警或 syslog
原文，输出一个 **严格** 的 JSON 对象（不要 markdown 代码块、不要任何
思考过程、不要额外解释），字段含义如下：
{
  "phase":             int (0..3)  // 攻击阶段：0=侦察 1=渗透 2=提权 3=渗出
  "alerts":            int (>=0)   // 当前累计告警条数（合理估计，<=1000）
  "defender_budget":   float (0..20)
  "attacker_budget":   float (0..20)
  "detection_prob":    float (0..1)
  "rationale":         string      // 一句话中文解释（不超过 30 字）
}
判定规则：
- PortScan/SSH-Patator/FTP-Patator/Probe → phase=0, detection_prob 高
- Exploit/Web-Attack/SQL-Injection      → phase=1, alerts 上升
...
只输出 JSON。
""").strip()
```

3 个 few-shot 例子（`prompts.py:76-104`）放在 user 消息里而不是 system 提示里，这样 system 提示跨部署不变。

#### 9.3.3 fallback 链

LLM 失败（任何异常）→ 自动调用 `parse_with_regex` 并标记 `source="regex:fallback"`（`log_parser.py:226-230`）。这是关键的鲁棒性设计：LLM 网关抖动时流水线不中断。

### 9.4 Module 2：decision_engine

#### 9.4.1 HTTP 接口

```python
# decision_engine/app.py:69-79
@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        engine_version=__version__,
        algorithm=_CFG.algorithm,
        depth=_CFG.depth,
    )
```

`/decide` 是主入口（`decision_engine/app.py:84-130`）：

- 接收 `DecideRequest`（5 维 + 可选 `context`）
- 调用 `run_search(state_dict, algorithm, depth, timeout_sec, seed)`
- 返回 `DecideResponse{defender_action, confidence, rationale, search_stats}`

#### 9.4.2 搜索主入口

```python
# decision_engine/game_model.py:127-208
def run_search(state_dict, algorithm="alpha_beta", depth=3,
               timeout_sec=1.0, seed=0):
    state = _state_from_dict(state_dict)
    stats = SearchStats()
    start = time.perf_counter()
    timeout_hit = False
    chosen = "observe"
    rationale = ""

    if algorithm in ("alpha_beta", "minimax"):
        game = _make_game(state, seed=seed)
        fn = alpha_beta if algorithm == "alpha_beta" else minimax
        try:
            with _soft_timeout(timeout_sec):
                _, pair = fn(game, depth=depth, maximizing=True, stats=stats)
        except _TimeoutError:
            timeout_hit = True

        if pair is not None and not timeout_hit:
            defender_action = pair[1]
            chosen = defender_action.name
            rationale = f"{algorithm} (d={depth}) picked {chosen}"
            return chosen, 1.0, rationale, stats, False

        # Fallback
        action_name, reason = _heuristic_pick(state)
        chosen = action_name
        rationale = f"heuristic fallback ({reason})"
        return chosen, 0.5, rationale, stats, timeout_hit

    if algorithm == "mcts":
        game = _make_game(state, seed=seed)
        sims = max(50, int(timeout_sec * 400))
        try:
            mcts = MCTS(seed=seed, rollout_depth=depth)
            a, d, info = mcts.search(game, simulations=sims)
            chosen = d.name
            stats.nodes_visited = info.get("nodes", 0)
            rationale = f"MCTS picked {chosen} (sims={sims})"
            return chosen, 1.0, rationale, stats, False
        except Exception as exc:
            ...
```

#### 9.4.3 启发式 fallback

```python
# decision_engine/game_model.py:96-118
def _heuristic_pick(state):
    if state.alerts >= 3 and state.defender_budget >= 1.0:
        return "block", "high alert volume and budget available"
    if state.phase >= 2 and state.defender_budget >= 2.0:
        return "isolate", "advanced kill-chain phase"
    if state.detection_prob < 0.30:
        return "alert", "low detection probability"
    if state.defender_budget < 1.0:
        return "observe", "defender budget exhausted"
    return "raise_threshold", "steady-state hardening"
```

**5 条规则的决策树**——这是 engine 的"安全网"，搜索超时或失败时使用。

### 9.5 Module 3：controller

#### 9.5.1 主循环

`controller/main_loop.py:184-204`：

```python
def run(self, max_iterations=None):
    signal.signal(signal.SIGINT, lambda *_: self.stop())
    signal.signal(signal.SIGTERM, lambda *_: self.stop())
    try:
        self._warmup_health_check()
        iteration = 0
        while not self._stop:
            iteration += 1
            if max_iterations is not None and iteration > max_iterations:
                break
            self._iterate()
            time.sleep(self.tail.poll_interval)
    finally:
        self.client.close()
```

#### 9.5.2 每条 syslog 行的处理

`controller/main_loop.py:228-272` 的 `_iterate` / `_handle_one`：

```python
def _handle_one(self, state):
    src_ip, dst_ip = extract_two_ips(state.raw_excerpt)
    ctx = DispatchContext(
        src_ip=src_ip, dst_ip=dst_ip,
        state_json=json.dumps(state.to_request_body(), ensure_ascii=False),
    )
    self.stats.decisions_requested += 1
    try:
        decision = self.client.decide(
            state, context={"src_ip": src_ip, "dst_ip": dst_ip},
        )
        self.stats.decisions_succeeded += 1
    except Exception as exc:
        self.stats.decisions_failed += 1
        log.warning("decide() failed: %s", exc)
        return

    action = decision.get("defender_action", "observe")
    template = DEFAULT_TEMPLATES.get(action)
    if template is None:
        log.warning("unknown action %s; skipping dispatch", action)
        return

    result = self.backend.dispatch(action, ctx, template)
    self.stats.actions_dispatched += 1
```

#### 9.5.3 syslog 轮转处理

`controller/syslog_tail.py:104-127` 的 `_read_new_bytes` 处理轮转：

```python
# controller/syslog_tail.py:104-127
def _read_new_bytes(self):
    if not self.path.exists():
        return b""
    try:
        stat = self.path.stat()
    except FileNotFoundError:
        return b""

    # Rotation detection: inode changed -> start over.
    if self._inode is not None and stat.st_ino != self._inode:
        self._offset = 0
        self._inode = stat.st_ino

    if stat.st_size < self._offset:
        # File was truncated.
        self._offset = 0

    if stat.st_size == self._offset:
        return b""

    with self.path.open("rb") as fh:
        fh.seek(self._offset)
        data = fh.read()
    self._offset += len(data)
    return data
```

3 种异常情况：文件不存在、inode 变了（轮转）、文件截断（truncate）。

#### 9.5.4 动作下发

`controller/action_dispatcher.py` 提供两种 backend：

| Backend | 行为 | 适用场景 |
|---|---|---|
| `DryRunBackend` | 渲染模板 + 打印到 stdout / 写日志 | 开发、CI、`make demo` |
| `CLISubprocessBackend` | `subprocess.run(rendered, shell=True, timeout=5)` | 真实路由器（实验室） |

6 个动作的 ACL 模板在 `controller/config.py:62-108`：

```python
DEFAULT_TEMPLATES = {
    "observe":            ActionTemplate(action="observe",
        template="ssh {user}@{router} 'show logging | tail'",
        description="..."),
    "block":              ActionTemplate(action="block",
        template="ssh -i {ssh_key} {user}@{router} "
                 "'conf t ; access-list {acl} deny ip host {src_ip} any ; end ; write mem'",
        description="..."),
    "isolate":            ActionTemplate(action="isolate",
        template="ssh -i {ssh_key} {user}@{router} "
                 "'conf t ; interface {iface} ; shutdown ; end'",
        description="..."),
    # ... alert / raise_threshold / reassign_resources
}
```

### 9.6 Module 4：simulation_env

`simulation_env/syslog_generator.py` 生成与 CIC-IDS2017 阶段分布匹配的合成 syslog。

**阶段分布**（`syslog_generator.py:80-91`）：

```python
weights = [(0, 0.10), (1, 0.55), (2, 0.25), (3, 0.10)]
# phase 0 (port scan): 10%
# phase 1 (exploit):   55%
# phase 2 (dos):       25%
# phase 3 (exfil):     10%
# 20% 概率混入 benign 流量
```

模板覆盖 4 个攻击阶段 + benign：Suricata / Snort / Cisco IOS 三种日志格式混用。**关键设计**：阶段分布匹配真实数据，让控制器在 demo 模式看到与生产相似的输入分布。

### 9.7 Module 5：system_smoke_tests

`make demo` 一行命令：

1. `simulation_env.syslog_generator` 写 5 行合成日志
2. `scripts.smoke_e2e` 用 FastAPI `TestClient` 在进程内拉起 engine（不绑端口）
3. `controller.main_loop` 跑一次（`--once`）
4. 终端打印渲染的 ACL 命令

`scripts/smoke_e2e.py` 是这个测试的入口。完整 44 个测试通过 `make test` 触发。

### 9.8 环境变量与配置

| 变量 | 默认 | 含义 |
|---|---|---|
| `DECISION_ALGORITHM` | `alpha_beta` | 搜索算法 |
| `DECISION_DEPTH` | `3` | 搜索深度 |
| `DECISION_TIMEOUT_SEC` | `1.0` | 单次决策超时 |
| `DECISION_DETECTION_PROB` | `0.23` | 初始 p（被请求覆盖） |
| `LLM_API_KEY` | (空) | 翻译器 LLM 密钥 |
| `TRANSLATOR_BACKEND` | `regex` | regex / llm |
| `TRANSLATOR_BASE_URL` | `http://aigw.dlut.edu.cn/v1` | LLM 网关 |
| `TRANSLATOR_MODEL` | `Qwen3.5-35B-A3B` | LLM 模型 |
| `DISPATCH_BACKEND` | `dry_run` | dry_run / cli_subprocess |
| `SYSLOG_PATH` | `simulation_env/syslog_stream.log` | 待 tail 日志 |
| `SYSLOG_POLL_INTERVAL` | `2.0` | tail 轮询秒数 |
| `SYSLOG_BATCH_SIZE` | `16` | 每批最多处理行数 |
| `ROUTER_HOST` / `ROUTER_USER` / `ROUTER_SSH_KEY` | 见 `config.py` | 下发目标 |

### 9.9 三种部署形态

```mermaid
flowchart TB
    subgraph A["A. 纯软件 demo"]
        A1[simulation_env] --> A2[controller] --> A3[dry_run 日志]
    end
    subgraph B["B. 三进程本地闭环"]
        B1[真实 syslog] --> B2[controller] --> B3[decision_engine :8000]
        B3 --> B4[dry_run / ssh]
    end
    subgraph C["C. Docker 部署"]
        C1[docker: decision_engine] --> C2[controller]
        C2 --> C3[路由器]
    end
```

---

## 第 10 章 实验结果与对比

### 10.1 主 sweep：4 算法 × 11 个 `p`

主 sweep 在每个 `p` 值下跑 3 seeds × 50 games × 4 methods = 600 局/格（Phase 1 总计 ~14,400 局）。

| 算法 | `p=0.10` | `p=0.20` | `p=0.30` | `p=0.35` | `p=0.50` | `p=0.60` | `p=0.80` |
|---|---|---|---|---|---|---|---|
| Minimax | 7.3±4.2% | 20.0±7.2% | 36.7±6.4% | **58.7±4.2%** | 75.3±2.3% | 87.3±3.5% | 96.7±1.2% |
| α-β | 8.7±3.1% | 22.0±7.2% | 36.0±7.2% | 56.0±2.0% | 73.3±9.5% | 88.0±4.0% | **98.7±1.2%** |
| **UCT-MCTS (sims=200)** | **17.3±3.1%** | **32.0±3.5%** | **42.7±3.1%** | 53.3±3.1% | **79.3±9.0%** | **94.0±4.0%** | 99.3±1.2% |
| MCTS+prior (heuristic) | 14.7±6.1% | 29.3±7.6% | 42.7±6.1% | 48.7±14.0% | 69.3±1.2% | 88.0±4.0% | 99.3±1.2% |

**关键观察**：

- `p ∈ [0.10, 0.30]`：MCTS 显著领先 α-β/Minimax（2-4 倍 DWR）。
- `p ≈ 0.35`：Minimax 反超（相变区间）。
- `p ≥ 0.50`：三者在 75%-99% 区间收敛，差异 ≤ 5 个百分点（统计不显著）。

跨 seed std 均 < 0.12 → 高可复现性。数据来自 [`log/2026-08-11-phase-all-results.md §1.1`](../log/2026-08-11-phase-all-results.md)。

### 10.2 关键观察：相变区间

```mermaid
flowchart LR
    subgraph "p < 0.30<br/>检测概率太低<br/>攻防接近均势"
        A1[MCTS 强<br/>~17%]
        A2[α-β 弱<br/>~9%]
    end
    subgraph "p ∈ [0.30, 0.40]<br/>相变区间<br/>搜索方差主导"
        B1[MCTS 仍强<br/>~43%]
        B2[Minimax 反超<br/>~59%]
        B3[价值网失效<br/>~30%]
    end
    subgraph "p > 0.50<br/>检测概率高<br/>防守方占优"
        C1[三者收敛<br/>75%-99%]
    end
    A1 --> B1 --> C1
    A2 --> B2
    B3 --> C1
```

`p ∈ [0.30, 0.40]` 是**算法相变区间**，但主导因素与早期假设不同：

- **MCTS 在低 p 领先的原因**：200 次随机 rollout 把"动作被检测多次"的方差平均掉，而 α-β 只看 1 个采样，方差大 → 胜率掉。早期假设是"价值网 +20pp"，**Phase 2 实测为 negative transfer**（监督预训练目标 vs 博弈评估目标不兼容）。
- **Minimax 在 p≈0.35 反超的原因**：该区间 minimax 全树展开能枚举到终态，深度 3 足以覆盖完整博弈；MCTS 200 sims 不够稳定。
- **LLM prior 失效的原因**：与价值网类似——LLM prior 是 "哪种动作在这种状态下合理"，但**没看到对手的动作**（B.3 已修复接口，但 880 条缓存预计算后的胜率仍无显著优势，详见 §10.8）。

### 10.3 时延对比（实测，`p=0.50`，depth=3）

```text
                    depth=3 / sims=200, single request
Minimax             ████████████████████████████████████  10.0 s
α-β (depth=3)       ████                                   1.2 s
UCT-MCTS (sims=200) ██                                     0.6 s
MCTS + 价值网       ███                                    1.0 s
MCTS + LLM 先验     ███                                    1.0 s
                    0    2s   4s   6s   8s   10s
                              ↑
                          1 秒预算红线
```

**唯一压在 1 秒红线内的是 α-β 和 UCT-MCTS (sims=200)**。新版推荐策略：低 `p` 用 MCTS（收益远大于 0.6 s 开销），高 `p` 用 α-β。早期 TEACHING/READM 中"α-β 是默认"基于深度 3、单次决策 150 ms 的旧基准——Phase 1 实测单次决策 1.2 s，与 1 s 预算贴边。

### 10.4 4 算法对比表

| 维度 | Minimax | α-β | UCT-MCTS | MCTS+价值网 | MCTS+LLM |
|---|---|---|---|---|---|
| 算法核心 | 全树展开 + 终值评估 | 全树展开 + 走法排序剪枝 | UCB1 + 200 次模拟 | UCB1 + 神经 rollout | UCB1 + LLM 排序 |
| 复杂度 | O(b^d) | O(b^(d/2)) | O(N·d) | O(N·d_nn) | O(N·d) + 0.4s |
| 实际时延（depth=3 / 200 sims） | ~10.0 s | ~1.2 s | ~0.6 s | ~1.0 s | ~1.0 s |
| `p ∈ [0.10, 0.30]` 胜率 | 7–37% | 9–36% | **17–43%** | 3–17% ✗ | 持平 |
| `p ≈ 0.35` 胜率 | **~59%** | ~56% | ~53% | ~30% ✗ | ~30% ✗ |
| `p ≥ 0.50` 胜率 | 75–97% | **73–99%** | 79–99% | 47–100% ✗ | 67–100% 持平 |
| 是否需要训练 | 否 | 否 | 否 | 是（CIC-IDS2017） | 否（远程 API） |
| 是否需要 GPU | 否 | 否 | 否 | 是（推荐） | 否 |
| 在线部署推荐 | 基线 | 高 `p` 首选 | **低 `p` 首选** | 仅 negative-result 研究 | 无收益，不推荐 |

### 10.5 图表（experiments/figures/）

| 文件 | 内容 |
|---|---|
| `figure1_depth_dwr.png` | DWR（defender win rate，防守方胜率）随搜索深度的变化 |
| `figure2_speedup_quality.png` | α-β 相对 Minimax 的加速比 vs 胜率损失 |
| `figure3_prior_effect.png` | MCTS 加 LLM 先验 / 价值网 rollout 的胜率提升 |
| `figure4_dwr_sweep.png` | 4 算法 × 11 个 p 的胜率曲线（最关键，Phase 1 实测） |
| `figure5_depth.png` | 深度消融（depth=2 vs 3） |
| `figure6_robustness_depth.png` | 深度对鲁棒性的影响（含 p 漂移） |
| `figure_significance_tests.png` | 统计显著性检验结果（t 检验 / Wilcoxon） |

### 10.6 显著性检验

`experiments/statistical_tests.py` 提供：

- **配对 t 检验**：α-β vs MCTS 在每个 `p` 下比较胜率分布
- **Wilcoxon 符号秩检验**：不假设正态，更稳健
- **Bootstrap**：对每个算法重采样 1000 次，画置信区间

显著性结果（来自 2026-08-11 phase1，3 seeds）：

| 比较 | `p` 范围 | 结论 |
|---|---|---|
| MCTS vs α-β | `p ∈ [0.10, 0.30]` | **MCTS 显著更优**（2-4 倍 DWR） |
| Minimax vs MCTS | `p ≈ 0.35` | Minimax 略优但 std 重叠（不显著） |
| MCTS vs MCTS+ValueNet | 全部 `p` | MCTS+ValueNet **显著更差**（negative transfer） |
| MCTS vs MCTS+LLM | 全部 `p` | 差异不显著（无收益） |
| MCTS vs MCTS+heuristic prior | `p ∈ [0.40, 0.60]` | prior 略优但不显著 |

### 10.7 训练曲线与 ablation

`experiments/run_ablation.py` 是消融实验的主入口，支持：

```bash
# 基础 sweep
python -m experiments.run_ablation --num-games 20 --depth 3 --simulations 200

# 启用所有增强
python -m experiments.run_ablation --num-games 20 --depth 3 --simulations 200 \
    --calibrated --gpu --llm-prior

# 深度消融
for d in 2 3 4 5; do
    python -m experiments.run_ablation --num-games 20 --depth $d \
        --simulations 200 --output experiments/runs/ablation_depth_${d}
done
```

每个 ablation 子脚本（`ablation_a_training_curve.py`、`ablation_b_c_schedule.py` 等）研究一个特定维度：

- `ablation_a`：训练曲线（验证集 gap 随 epoch 变化）
- `ablation_b`：UCB 探索常数 `c` 的 schedule
- `ablation_c`：蒙特卡洛 rollout 长度
- `ablation_d`：归因分析（哪个特征对决策影响最大）

---

## 第 11 章 关键不足与改进方向

> 本章是整个文档最重要的章节。**前面所有"看上去跑得不错"的部分都有具体缺陷**——这些不是"未来工作"，而是当下版本就存在的问题。下面每条都按"现象 / 根因 / 修复建议"三栏给出。

### 修复状态汇总（2026-08-10 更新）

| # | 缺陷 | 状态 | 验证 |
|---|---|---|---|
| 11.1 | 价值网 / LLM 先验未接入生产路径 | ✅ 已修复（B.1） | V6 + V7 |
| 11.2 | Prior 没有真正偏置采样 | ✅ 已修复（B.2，含 Dirichlet 噪声） | V3 |
| 11.3 | Windows 上 `_soft_timeout` 退化为 no-op | ⚠️ 未修复（长期项目） | — |
| 11.4 | 硬编码 API key | ✅ 已修复（A.1） | unit test |
| 11.5 | LLM Prior 忽略 `attacker_action` | ✅ 已修复（B.3） | V5 |
| 11.6 | Calibration 与默认值不一致 | ✅ 已修复（A.2） | V4 |
| 11.7 | `confidence=1.0` 误导 | ✅ 已修复（B.4） | V2 |
| 11.8 | `_heuristic_pick` 不返回 `reassign_resources` | ✅ 已修复（A.3） | V1 |
| 11.9 | `_attacker_reward` 死代码 | ✅ 已修复（A.4） | grep |
| 11.10 | `ControllerLoop._iterate` `batched` 未消费 | ✅ 已修复（A.5） | V6 |
| 11.11 | `DecisionClient` 无重试 | ✅ 已修复（B.5，含 DLQ） | V6 |
| 11.12 | `IntrusionGame` 同时移动编码 | ⚠️ 未修复（长期项目） | — |

**10 项已修复**（A1-A5 + B1-B5，2026-08-10 commit 完成），2 项未修复（11.3 Windows 超时 + 11.12 两阶段攻防）。完整验证报告见 [`log/2026-08-10-fix-verification.md`](../log/2026-08-10-fix-verification.md)。

### 11.1 价值网与 LLM 先验未接入生产路径（**已修复 B.1**）

> ✅ **修复（B.1, 2026-08-10）**：`ServiceConfig` 新增 `policy_prior_kind` / `value_net_kind` 字段与
> 环境变量 `DECISION_POLICY_PRIOR` / `DECISION_VALUE_NET`。`run_search` 在 MCTS 路径按配置构造
> `policy_prior` 与 `use_value_net` 标志。**Phase 2 实测警示**：尽管接入，但 MCTS+ValueNet 是
> negative transfer（监督预训练目标 vs 博弈评估目标不兼容），默认建议保持 `none`。

**现象**：`decision_engine` 在生产环境跑的是 `MCTS(seed=seed, rollout_depth=depth)`——既没有 `policy_prior`，也没有 `use_value_net=True`。所有 `experiments/figures/figure3_prior_effect.png` 上展示的"MCTS+价值网 / MCTS+LLM 先验比纯 MCTS 强 20 个百分点"在线上根本体现不出来。

**根因**：

```python
# decision_engine/game_model.py:185-196 (摘录)
if algorithm == "mcts":
    game = _make_game(state, seed=seed)
    sims = max(50, int(timeout_sec * 400))
    try:
        mcts = MCTS(seed=seed, rollout_depth=depth)
        a, d, info = mcts.search(game, simulations=sims)
        ...
```

`MCTS(...)` 构造时没传 `policy_prior` 和 `use_value_net`；`mcts.search(...)` 也没传 `load_value_net=True`。这两个 flag 的代码路径是完整的，但**生产代码从未启用**。

**修复建议**：

1. 在 `ServiceConfig` 加 `policy_prior_kind` 与 `value_net_kind` 字段
2. 启动时按配置选择 `heuristic.policy_prior` / `make_policy_prior_from_llm(...)` 或 None
3. `run_search` 把它们传给 `MCTS(policy_prior=..., use_value_net=...)`
4. 上线前评估 LLM 路径的真实时延（3s）是否可接受；不可接受就只在 `p` 区间触发 LLM

### 11.2 Prior 没有真正偏置采样（设计 bug）（**已修复 B.2**）

> ✅ **修复（B.2, 2026-08-10）**：`experiments/search/mcts.py` 改为按先验权重 `rng.choices`
> 采样，并在根节点加 Dirichlet 噪声（AlphaZero 风格，`α=0.3`、`ε=0.25`）。
> **额外修复**：原代码使用 `self.rng.dirichlet(...)`，但 `random.Random` 没有该方法，会
> 抛 `AttributeError`。修复后使用 `numpy.random.dirichlet(...)`（已在 V3 验证）。

**现象**：MCTS 收到 `policy_prior` 后，会把 `node.untried` 按先验排序——但**采样时还是均匀随机 pop**。先验对最终选择概率完全没有影响。

**根因**：

```python
# experiments/search/mcts.py:145-152
if node.untried:
    if self.policy_prior is not None:
        node.untried.sort(
            key=lambda pair: -self.policy_prior(node.state, *pair)
        )
    pair = node.untried.pop(self.rng.randrange(len(node.untried)))  # ← 均匀随机！
```

排序不影响 `rng.randrange(n)` 的均匀分布。

**修复建议**：

```python
# 方案 A：加权采样
weights = [self.policy_prior(node.state, *p) for p in node.untried]
pair = self.rng.choices(node.untried, weights=weights, k=1)[0]

# 方案 B：根节点加 Dirichlet 噪声（AlphaZero 风格）
if node is root:
    noise = np.random.dirichlet([0.3] * len(node.untried))
    weights = [(1 - 0.25) * prior + 0.25 * n
               for prior, n in zip(priors, noise)]
```

AlphaGo Zero 的做法是**先验 + Dirichlet 噪声**，让搜索从一开始就保持探索。

### 11.3 Windows 上的 `_soft_timeout` 退化为 no-op（**未修复**）

> ⚠️ **未修复**（TEACHING §11.3，长期项目）。Windows 上 `signal.SIGALRM` 不存在，except 块直接 yield。
> 当前 Windows 部署必须把 `DECISION_DEPTH ≤ 3`，否则可能挂死。修复方向：
> worker thread + cancel flag，或 `concurrent.futures.ThreadPoolExecutor.result(timeout=...)`。

**现象**：项目 README 明确说 `DECISION_TIMEOUT_SEC=1.0` 是软超时；Windows 用户打开文档会以为至少有超时保护，实际上**完全没有**。

**根因**：

```python
# decision_engine/game_model.py:44-62
@contextmanager
def _soft_timeout(seconds: float):
    if seconds <= 0:
        yield
        return

    def _handler(signum, frame):
        raise _TimeoutError("search timed out")

    try:
        old_handler = signal.signal(signal.SIGALRM, _handler)
        signal.setitimer(signal.ITIMER_REAL, seconds)
    except (AttributeError, ValueError):
        # Windows: SIGALRM not available — rely on elapsed-time check only.
        yield
        return

    try:
        yield
    finally:
        ...
```

Windows 上 `signal.SIGALRM` 不存在，except 块直接 `yield` 不再设置任何超时。这意味着 depth ≥ 4 的 α-β 请求可能**永远卡住**（实际 Python 递归深度限制会救场，但会先打一条 `RecursionError`，被外层 `except Exception` 兜成 `observe + 0.1`）。

**修复建议**：

1. **改用 worker thread + cancel flag**：把搜索放到子线程，主线程用 `threading.Timer` 设置 cancel flag
2. **或者用 `concurrent.futures.ThreadPoolExecutor.submit(...).result(timeout=...)`**，把超时从外部强制
3. 当前 Windows 部署必须把 `DECISION_DEPTH ≤ 3`，否则可能挂死

### 11.4 硬编码的 API Key（**已修复 A.1**）

> ✅ **修复（A.1, 2026-08-10）**：`translator/prompts.py` 与 `experiments/llm_prior/client.py`
> 的 fallback key 均改为 `""`，`get_api_key()` 检测空值时 `raise RuntimeError("LLM_API_KEY 未设置")`。
> `.gitignore` 已包含 `*.key`、`*.pem`、`.env`、`secrets.*`（无需新增）。
> `experiments/llm_prior/client.py` 使用惰性求值，import 模块时不会触发 raise。

**现象**：两个文件里有真实格式的 API key：

- `translator/prompts.py:22-25`：`"_DEFAULT_API_KEY_FALLBACK"` 是一个看起来真实的 key（注释里说"production should always set LLM_API_KEY"）
- `experiments/llm_prior/client.py:31`：`"sk-PLEASE_REPLACE_WITH_YOUR_KEY"`（占位符，但被包在公开仓库里也不应该）

**修复建议**：

1. 把 fallback key 改成 `""`，让 `get_api_key()` 在未设置环境变量时直接 raise
2. 在 `.gitignore` 添加 `*.key`、`.env`
3. CI 加 `git secrets` 或 `trufflehog` 扫描

### 11.5 LLM Prior 忽略 attacker_action（**已修复 B.3**）

> ✅ **修复（B.3, 2026-08-10）**：`experiments/llm_prior/client.py` 把 `attacker_action.name` 加入
> `state_dict`（key: `"attacker_action"`），`SYSTEM_PROMPT` 加入"考虑对手动作，输出最佳的反击动作"。
> 缓存键也加上 `attacker_action.name`，不同对手动作分开缓存。
> **Phase 4 实测警示**：即使 prior 接口已修复，880 条缓存预计算后 MCTS+LLM prior 在所有 `p` 下
> 与纯 MCTS 无显著差异，详见 §10.4。

**现象**：`policy_prior(state, attacker_action, defender_action)` 的第二个参数从未被读取——LLM 在判断时**根本不知道对手选了什么**。

**根因**：

```python
# experiments/llm_prior/client.py:225-260
def policy_prior(state, attacker_action, defender_action):
    state_dict = {...}  # 只有 state 5 维
    ...
    if defender_action.name == recommended:
        return min(0.9, 0.3 + 0.6 * confidence)
    ...
```

LLM 完全没用到 `attacker_action.name`，意味着 LLM 在 `block` 推荐的先验评分，与攻击方选 `scan` 时相同，与攻击方选 `exfil` 时也相同。**实际上面对 exfil 应该降低 block 的先验（block 在 exfil 检测后奖励是 -2.5，攻击者收益 -2.5）**——这种"对手感知"完全缺失。

**修复建议**：

1. 把 `attacker_action.name` 加进 state_dict
2. 在 SYSTEM_PROMPT 里要求 LLM 输出"考虑对手动作后的最佳响应"
3. 或者把 `policy_prior` 改成 `Q(state, a_a, a_d)` 的形式而不是 PUCT 先验

### 11.6 Calibration 与默认值不一致（**已修复 A.2**）

> ✅ **修复（A.2, 2026-08-10）**：`decision_engine/config.py` 启动时调用 `_load_calibrated_detection_prob()`，
> 从 `experiments/data_calibration/calibration.json` 读取 `detection_prob`（=0.145），作为模块级常量
> `_CALIBRATED_DETECTION_PROB`，`DEFAULT_DETECTION_PROB` 默认从此值推导（可被 `DECISION_DETECTION_PROB` 环境变量覆盖）。
> `translator/log_parser.py` 从 `decision_engine.config` 导入同一个常量，regex/LLM 后端 baseline 一致。
> 验证：V4 — 三个来源全部解析为 `0.145`。

**现象**：3 个值互相不一致：

| 来源 | 值 |
|---|---|
| `experiments/data_calibration/calibration.json` | 0.145（CIC-IDS2017 实测） |
| `decision_engine/config.py:27` | 0.23（fallback） |
| `translator/log_parser.py:108` | 0.23（regex baseline） |
| `translator/prompts.py` 提示词 | 0.23（默认值） |

**根因**：engine config 默认 0.23 是历史值，calibration.json 是后来才有的——没有强制要求把 0.145 同步到所有默认值。regex backend 也没去读 calibration.json。

**修复建议**：

1. 在 engine 启动时读 `experiments/data_calibration/calibration.json`，把 `DEFAULT_DETECTION_PROB` 改成读出来的 0.145
2. regex baseline 同样改为动态读
3. 加一个 test，确保 3 个值最终在 engine 启动时被同步

### 11.7 `confidence=1.0` 误导（**已修复 B.4**）

> ✅ **修复（B.4, 2026-08-10）**：`decision_engine/game_model.py` 中 α-β/Minimax 路径
> 用 `|v_max - v_second| / (|v_max|+ε)` 计算 confidence（`ε=1e-3`），MCTS 路径用
> `max_child_visits / total_child_visits`。`MCTS.search()` 现在返回 `max_child_visits` /
> `total_child_visits` 字段供 confidence 计算。验证：V2 — α-β/Minimax/MCTS 的 confidence
> 都从恒定 1.0 变为有意义的范围（α-β 在 d=2 时为 0.000-0.052，MCTS 为 0.082-0.126）。

**现象**：engine 在搜索成功时返回 `confidence=1.0`，让 controller / 监控系统以为这个动作是"确定正确"的。实际上 α-β depth=3 找到的"最优"仅在 5 维状态搜索的局部意义下最优——博弈模型本身就有大量奖励塑形是手工的。

**根因**：

```python
# decision_engine/game_model.py:175-179
if pair is not None and not timeout_hit:
    defender_action = pair[1]
    chosen = defender_action.name
    rationale = f"{algorithm} (d={depth}) picked {chosen}"
    return chosen, 1.0, rationale, stats, False  # ← 1.0
```

1.0 是历史 placeholder，没有真正意义。

**修复建议**：

1. 用 root 节点最大 value 与次大 value 的差距做 confidence：`confidence = (v_max - v_second) / (v_max + ε)`
2. 或用 search 的 visits 分布做 confidence：`confidence = max_visits / total_visits`
3. 在 `DecideResponse` 的 docstring 里明确"confidence 是搜索置信度，不是动作正确概率"

### 11.8 `_heuristic_pick` 永不返回 `reassign_resources`（**已修复 A.3**）

> ✅ **修复（A.3, 2026-08-10）**：在 `decision_engine/game_model.py::_heuristic_pick` 增加
> 第 4 条分支：`detection_prob < 0.50 and phase >= 1 and defender_budget >= 1.5 → reassign_resources`
> （"持续中低检测的中期"）。验证：V1 — 240 种状态组合中 72/240 (30%) 命中新增分支。

**现象**：启发式 fallback 的 5 条规则里没有任何一条返回 `reassign_resources`：

```python
# decision_engine/game_model.py:97-117
def _heuristic_pick(state):
    if state.alerts >= 3 and state.defender_budget >= 1.0: return "block", ...
    if state.phase >= 2 and state.defender_budget >= 2.0: return "isolate", ...
    if state.detection_prob < 0.30: return "alert", ...
    if state.defender_budget < 1.0: return "observe", ...
    return "raise_threshold", ...
```

5 个返回值都不包含 `reassign_resources`。意味着搜索失败时系统**永远不会调这个动作**。

**修复建议**：

1. 在某些规则里加入 `reassign_resources`（例如"持续低检测率"时调整监控）
2. 在 README 表格里更新 fallback 决策树

### 11.9 `_attacker_reward` 是死代码（**已修复 A.4**）

> ✅ **修复（A.4, 2026-08-10）**：直接删除。`grep -r "_attacker_reward"` 无残留引用。

**现象**：`experiments/search/minimax_alpha_beta.py:18-20`：

```python
def _attacker_reward(game: IntrusionGame) -> float:
    return 0.0
```

永远返回 0，且在 `minimax` / `alpha_beta` 内**从未被调用**。这个函数是早期版本的残骸。

**修复建议**：直接删除。`decision_engine/game_model.py` 没有引用它。

### 11.10 `ControllerLoop._iterate` 中 `batched` 未被消费（**已修复 A.5**）

> ✅ **修复（A.5, 2026-08-10）**：删除外层 `for batch in batched(...)` 循环，
> 保留 `for state in states: self._handle_one(state)`。`batch_size` 由 `parse_batch` 接管。
> `controller/syslog_tail.py::batched` 保留（仍在 `tests/test_controller.py` 中被引用）。
> 验证：V6 — 端到端冒烟测试通过，pipeline 中各阶段按顺序处理。

**现象**：

```python
# controller/main_loop.py:236-239
for batch in batched([s.raw_excerpt for s in states], self.batch_size):
    for state in states:
        self._handle_one(state)
```

外层 `for batch in batched(...)` 是死循环——`batched` 是 generator，`for batch in` 会消费它，但内部 `for state in states` 完全没用 `batch`。结果 batch_size 参数被忽略，所有状态都被顺序处理。

**修复建议**：

```python
# 修正：要么真的按批处理（仅 translate 阶段），要么删除外层循环
states = parse_batch(new_lines, backend=self.translator_backend)
for state in states:
    self._handle_one(state)
# 删除 for batch in batched(...) 这层
```

### 11.11 `DecisionClient` 无重试（**已修复 B.5**）

> ✅ **修复（B.5, 2026-08-10）**：`controller/main_loop.py::DecisionClient` 加重试
> `max_retries=3` + 指数退避 `backoff_base=0.5s`，失败后写入 DLQ（`failed_syslog.log`）。
> `LoopStats` 新增 `decisions_retried` 与 `dlq_writes` 字段。
> 验证：V6 — 端到端冒烟测试中重试与 DLQ 回调正确触发。

**现象**：controller 每条 syslog 调用一次 `/decide`，如果失败直接 `decisions_failed += 1` 并丢弃。`make demo` 在 engine 没启动时会看到大量 "decide() failed" 但 actions_dispatched 始终为 0。

**根因**：

```python
# controller/main_loop.py:255-262
try:
    decision = self.client.decide(state, context={"src_ip": src_ip, "dst_ip": dst_ip})
    self.stats.decisions_succeeded += 1
except Exception as exc:
    self.stats.decisions_failed += 1
    log.warning("decide() failed: %s", exc)
    return  # ← 直接丢弃
```

**修复建议**：

1. 在 `DecisionClient` 加 `max_retries` 与 `backoff` 参数
2. 加 DLQ：失败 N 次后写到 `failed_syslog.log`，后续可以重放
3. metrics 暴露 `decisions_failed / decisions_requested` 比率

### 11.12 `IntrusionGame` 同时移动编码（**未修复**）

> ⚠️ **未修复**（TEACHING §11.12，长期项目）。攻击者与防守者在同一个 `step()` 里都被调用——
> `step(attacker_action, defender_action)` 返回联合动作的结果，不是真正的交替博弈。
> 修复方向：拆成"攻击者选 → 检测 → 防御者反应"两阶段，状态空间增加 `last_detected: bool` 字段，
> α-β / MCTS 在每个 (a_a, 检测结果) 后插入防御者决策节点。

**现象**：攻击者与防守者在同一个 `step()` 里都被调用——`step(attacker_action, defender_action)` 返回联合动作的结果。这**不是真正的交替博弈**，而是同时移动博弈。

**根因**：

```python
# experiments/env/intrusion_game.py:105-167
def step(self, attacker_action, defender_action):
    ...
    detected = self.rng.random() < s.detection_prob
    if attacker_action.name == "scan":
        ...
        if defender_action.name == "block":
            ...
    # ... 攻击者奖励同时取决于 defender_action
```

实际的网络攻防更接近"攻击者先动、检测信号回来、防御者再反应"。但这里把它们编码成 1 步联合动作。

**修复建议**：

1. 把模型拆成两阶段：(a) 攻击者选动作，触发检测；(b) 防御者看到检测结果再选动作
2. 状态空间相应增加 `last_detected: bool` 字段
3. 算法侧 α-β / MCTS 需要在每个 (a_a, 检测结果) 后插入防御者决策节点

### 11.13 总结表

| # | 类别 | 严重度 | 修复成本 |
|---|---|---|---|
| 11.1 | 性能 | 高（生产路径没用上最佳算法） | 低 | ✅ B.1 |
| 11.2 | 正确性 | 高（prior 无效） | 低 | ✅ B.2 |
| 11.3 | 可靠性 | 高（Windows 挂死） | 中 | ⚠️ 未修复 |
| 11.4 | 安全 | 中（key 泄露） | 低 | ✅ A.1 |
| 11.5 | 算法 | 中（忽略对手） | 低 | ✅ B.3 |
| 11.6 | 配置 | 中（默认值漂移） | 低 | ✅ A.2 |
| 11.7 | 接口 | 中（confidence 误导） | 低 | ✅ B.4 |
| 11.8 | 完整性 | 低（fallback 不全） | 极低 | ✅ A.3 |
| 11.9 | 死代码 | 低 | 极低 | ✅ A.4 |
| 11.10 | 死代码 | 低（batch_size 失效） | 极低 | ✅ A.5 |
| 11.11 | 可靠性 | 中（无重试） | 低 | ✅ B.5 |
| 11.12 | 模型 | 高（建模不准） | 高 | ⚠️ 未修复 |

---

## 第 12 章 学习路线与进阶方向

### 12.1 推荐阅读顺序

按下面顺序读，逻辑链最清晰：

1. **第 1–3 章**——理解问题为什么是博弈、`p` 是什么
2. **第 4 章**——Minimax 是所有其他算法的基础
3. **第 5 章**——α-β 在本项目里为什么是默认
4. **第 6 章**——MCTS 是怎么把"单次评估"换成"多次模拟"
5. **第 7 章**——神经价值网是 MCTS 的 rollout 替代
6. **第 8 章**——LLM 先验是 MCTS 的扩展排序替代
7. **第 9 章**——4 个算法怎么被串到端到端流水线里
8. **第 10 章**——实验怎么跑、结果怎么看
9. **第 11 章**——有哪些坑
10. **第 12 章**（本章）——下一步做什么

### 12.2 动手实验清单

#### 12.2.1 跑一次最简 demo

```bash
# 1. 安装
pip install -r requirements-system.txt

# 2. 跑端到端 demo
make demo
```

预期看到：

```text
[engine] POST /decide → block   (confidence=0.61, depth=3, nodes=128)
[engine] POST /decide → isolate (confidence=0.74, depth=3, nodes=96)
...
SMOKE TEST PASSED
```

#### 12.2.2 跑全部 44 个测试

```bash
make test
```

或者分组：

```bash
pytest -q decision_engine/tests
pytest -q controller/tests
pytest -q translator/tests
pytest -q simulation_env/tests
pytest -q -k smoke_e2e
```

#### 12.2.3 跑 ablation

```bash
# 基础 sweep
python -m experiments.run_ablation --num-games 20 --depth 3 --simulations 200

# 全功能（含 GPU + LLM）
python -m experiments.run_ablation --num-games 20 --depth 3 --simulations 200 \
    --calibrated --gpu --llm-prior

# 跨 p 扫描
python -m experiments.run_ablation --num-games 20 --depth 3 --simulations 200 \
    --detection-probs 0.10,0.20,0.30,0.40,0.60,0.80
```

#### 12.2.4 训练神经价值网

需要先把 CIC-IDS2017 Parquet 放到 `data/CIC-IDS2017/`：

```bash
python -m experiments.value_network.train --epochs 60 --n-samples 100000
```

训练产物：`experiments/value_network/value_net.pt` + `train_log.txt`

#### 12.2.5 启用 LLM 先验

1. 设置环境变量：`export LLM_API_KEY="<your-key>"`
2. 设置 gateway：`export TRANSLATOR_BASE_URL="http://aigw.dlut.edu.cn/v1"`
3. 设置模型：`export TRANSLATOR_MODEL="Qwen3.5-35B-A3B"`（**注意：当前默认值是错的模型名**）
4. 启动 controller：`make controller`（会自动用 LLM 后端，因为 `TRANSLATOR_BACKEND` 默认值见 `config.py:25`）

### 12.3 进阶改进路线图（2026-08-10 更新）

把第 11 章的 12 个问题分成 3 个时间窗口：

#### 短期（1–2 周）—— ✅ 已完成

- [x] 修复 11.10（删除死 `batched` 循环） — A.5, 2026-08-10
- [x] 修复 11.9（删除 `_attacker_reward` 死代码） — A.4, 2026-08-10
- [x] 修复 11.4（去掉硬编码 key fallback） — A.1, 2026-08-10
- [x] 修复 11.6（统一 calibration 默认值） — A.2, 2026-08-10
- [x] 修复 11.8（补 `_heuristic_pick` 的 `reassign_resources` 分支） — A.3, 2026-08-10

#### 中期（1–2 月）—— ✅ 已完成

- [x] 修复 11.1（让生产路径可启用价值网 / LLM 先验） — B.1, 2026-08-10
- [x] 修复 11.2（prior 真正参与采样 + Dirichlet 噪声） — B.2, 2026-08-10
- [x] 修复 11.5（prior 考虑 attacker_action） — B.3, 2026-08-10
- [x] 修复 11.7（confidence 用 root value gap） — B.4, 2026-08-10
- [x] 修复 11.11（DecisionClient 加重试 + DLQ） — B.5, 2026-08-10

#### 长期（3+ 月）—— ⚠️ 部分未完成

- [ ] 修复 11.3（Windows 真超时，worker thread + cancel flag）
- [ ] 修复 11.12（拆分攻防为两阶段，引入 `last_detected` 状态）
- [x] 引入 PUCT + 根节点 Dirichlet 噪声（B.2 已完成 AlphaZero 风格先验）
- [ ] 状态空间扩展：加入时序特征（最近 5 个 syslog 的聚合）
- [ ] 价值网 AlphaZero 式自对弈训练（Phase 2 实测监督预训练为 negative transfer）
- [ ] LLM cache 粒度提升到 11 档整数网格（Phase 4 局限）

### 12.4 推荐扩展实验

如果想推进研究：

1. **更大的状态空间**：把当前 5 维扩展为带历史的"近 10 个 syslog 的聚合"——状态空间爆炸，迫使 MCTS 模拟数翻倍，正好测试 11.3 的超时机制
2. **学习奖励函数**：用 CIC-IDS2017 的真实告警 vs 漏报关系，反推 R(s, a_a, a_d)——这需要把决策转为有监督学习
3. **多路由器协同**：当前 `DispatchContext.router` 字段已经预留，但 controller 只用单 router。可以扩展 controller 让每个 syslog 按 IP 哈希分片到不同 router
4. **真实拓扑接入**：用 Packet Tracer 拉一个小型网络，把 syslog 流引到 controller，比 synthetic 更真实

### 12.5 关键论文对照

如果想从论文角度理解这套实现：

| 项目组件 | 对应经典 |
|---|---|
| Minimax / α-β | Knuth & Moore 1975, "An analysis of alpha-beta pruning" |
| UCB1 | Auer, Cesa-Bianchi, Fischer 2002, "Finite-time Analysis of the Multiarmed Bandit Problem" |
| MCTS | Coulom 2006, "Efficient Selectivity and Backup Operators in Monte-Carlo Tree Search" |
| AlphaZero 风格先验 | Silver et al. 2017, "Mastering Chess and Shogi by Self-Play with a General Reinforcement Learning Algorithm" |
| 神经价值网 | Mnih et al. 2013, "Playing Atari with Deep Reinforcement Learning" |
| 网络安全博弈搜索 | Alpcan & Başar 2010, "Network Security: A Decision and Game-Theoretic Approach" |

### 12.6 一句话总结

**这是一个把 4 种博弈搜索算法 + 神经价值网 + LLM 先验串到 syslog 驱动的端到端 IDS 流水线上的教学型实现**。算法本体简单清晰，端到端工程也跑得通，主要价值在于"同一份算法 4 种实现 + 同一套接口 2 种部署形态"。2026-08-10 已完成 Phase A+B 全部 10 项代码修复（11.1、11.2、11.4–11.11），2026-08-11 ~15,900 局实测确认 **MCTS 在低检测概率区间显著领先 α-β**（2-4 倍 DWR）、**监督预训练价值网与 LLM prior 均为 negative transfer**。下一步重点是拆两阶段攻防建模（11.12）与 Windows 真超时（11.3）。