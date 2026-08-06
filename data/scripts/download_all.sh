#!/bin/bash
# 全自动数据集下载脚本
set -e

# 自动定位项目根目录（脚本位于 data/scripts/ 下）
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"
echo "项目根目录: $PROJECT_ROOT"

echo "开始下载 AI-MCTS 项目所需数据集..."
echo "启动时间: $(date)"
echo "---"

# 确保必要目录存在
mkdir -p data/scripts
mkdir -p data/data_cards
mkdir -p data/{raw,processed,features,backup}

# 创建进度日志
echo "AI-MCTS 数据集下载开始" > data/download_progress.log
echo "开始时间: $(date)" >> data/download_progress.log

# 设置错误陷阱
trap 'echo "错误发生于: $(date)" >> data/download_progress.log; exit 1' ERR

# 阶段 1: 检查环境
echo "阶段 1: 检查下载环境..."
echo "检查磁盘空间..."
available_space=$(df -h . | awk 'NR==2 {print $4}')
echo "可用磁盘空间: $available_space"

echo "检查网络连接..."
if ping -c 1 google.com >/dev/null 2>&1; then
    echo "✓ 网络连接正常"
else
    echo "⚠ 可能存在网络问题，但继续尝试下载"
fi

echo "---"

# 阶段 2: 下载 NSL-KDD（基线数据集）
echo "阶段 2: 下载 NSL-KDD 数据集..."
if bash data/scripts/download_nsl_kdd.sh; then
    echo "✓ NSL-KDD 下载成功"
    echo "NSL-KDD 下载完成: $(date)" >> data/download_progress.log
else
    echo "✗ NSL-KDD 下载失败"
    exit 1
fi

echo "---"

# 阶段 3: 下载 CIC-IDS2017（主数据集）
echo "阶段 3: 下载 CIC-IDS2017 主数据集..."
# 注意：此脚本需要用户先获取官方下载链接
README_MSG="⚠ 注意: download_cic_ids.sh 中的下载链接需要替换为官方实际链接"

if bash data/scripts/download_cic_ids.sh; then
    echo "✓ CIC-IDS2017 下载成功"
    echo "CIC-IDS2017 下载完成: $(date)" >> data/download_progress.log
else
    echo "✗ CIC-IDS2017 下载失败"
    echo "$README_MSG"
    # NSL-KDD 已足够进行初步实验，所以不完全退出
    echo "继续下载其他数据集..."
fi

echo "---"

# 阶段 4: 下载 UQ NetFlow（泛化测试数据集）
echo "阶段 4: 下载 UQ NetFlow 数据集..."
if bash data/scripts/download_uq_netflow.sh; then
    echo "✓ UQ NetFlow 下载成功"
    echo "UQ NetFlow 下载完成: $(date)" >> data/download_progress.log
else
    echo "✗ UQ NetFlow 下载失败"
    echo "⚠ 泛化测试数据将不可用，但可以进行基础实验"
fi

echo "---"

# 阶段 5: 验证所有数据集
echo "阶段 5: 验证数据集完整性..."
if bash data/scripts/verify_datasets.sh; then
    echo "✓ 所有数据集验证通过"
    echo "数据验证完成: $(date)" >> data/download_progress.log
else
    echo "⚠ 部分数据集验证失败，但可用的数据已保存"
    echo "验证状态: $(date)" >> data/download_progress.log
fi

echo "---"

# 阶段 6: 生成数据清单
echo "阶段 6: 生成数据清单..."
if python3 data/scripts/generate_inventory.py; then
    echo "✓ 数据清单生成成功"
    echo "清单生成完成: $(date)" >> data/download_progress.log
else
    echo "⚠ 数据清单生成失败，但数据已下载"
fi

echo "---"

# 完成
echo "下载流程完成！"
echo "完成时间: $(date)"
echo "完成时间: $(date)" >> data/download_progress.log

# 生成最终摘要
echo ""
echo "=== 下载摘要 ==="
echo "日志文件: data/download_progress.log"
echo "数据清单: data/dataset_inventory.json 和 data/dataset_inventory.md"

# 显示可用数据集
echo "可用数据集:"
if [ -f "data/nsl-kdd/KDDTrain.csv" ]; then
    echo "✓ NSL-KDD (基线数据集)"
fi
if [ -f "data/cic-ids2017/raw/Monday-WorkingHours.csv" ]; then
    echo "✓ CIC-IDS2017 (主数据集)"
fi
if [ -f "data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv" ]; then
    echo "✓ NF-CSE-CIC-IDS2018-v2 (泛化测试)"
fi
if [ -f "data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.csv" ]; then
    echo "✓ NF-UNSW-NB15-v2 (泛化测试)"
fi

# 显示总大小
total_size=$(du -sh data/ | cut -f1)
echo "下载总大小: $total_size"

echo ""
echo "🎉 数据集下载准备完成！现在可以开始实验了。"
echo "推荐按以下顺序进行实验:"
echo "1. 使用 NSL-KDD 进行算法验证"
echo "2. 使用 CIC-IDS2017 进行主要实验"
echo "3. 使用 UQ NetFlow 进行泛化测试"

echo ""
echo "$README_MSG"
