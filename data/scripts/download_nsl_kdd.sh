#!/bin/bash
# NSL-KDD 数据集下载脚本
set -e

# 自动定位项目根目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

echo "下载 NSL-KDD 数据集..."
echo "注意：NSL-KDD 训练集约 18MB，测试集约 7MB"

# 创建目录
mkdir -p data/nsl-kdd

# 多源下载 URL（按优先级尝试）
# 源 1: UCI KDD Cup 1999 原始数据（最稳定）
# 源 2: GitHub 镜像（可能需要代理）
URL_TRAIN=""
URL_TEST=""

# 检查是否已有有效的本地文件
check_csv() {
    local f="$1"
    local min_kb="$2"
    if [ -f "$f" ]; then
        local sz=$(du -k "$f" | cut -f1)
        local lines=$(wc -l < "$f" 2>/dev/null || echo 0)
        local first=$(head -1 "$f" 2>/dev/null | cut -c1-40)
        # 检查文件大小和内容（CSV 应当足够大，且不以 <!DOCTYPE 或 <html 开头）
        if [ "$sz" -ge "$min_kb" ] && [ "$lines" -gt 100 ] && echo "$first" | grep -qv '<!DOCTYPE\|<html\|<HTML'; then
            return 0
        fi
    fi
    return 1
}

# 如果已有有效数据则跳过
if check_csv "data/nsl-kdd/KDDTrain.csv" 5000 && check_csv "data/nsl-kdd/KDDTest.csv" 2000; then
    echo "✓ NSL-KDD 数据已存在且有效，跳过下载"
    exit 0
fi

# 清理可能无效的旧文件
rm -f data/nsl-kdd/KDDTrain.csv data/nsl-kdd/KDDTest.csv
rm -f data/nsl-kdd/*.sha256

# 尝试多个下载源
download_nsl() {
    local train_url="$1"
    local test_url="$2"
    local source_name="$3"

    echo "尝试从 $source_name 下载..."

    curl -L --connect-timeout 10 --max-time 300 --retry 2 \
      --progress-bar \
      -o data/nsl-kdd/KDDTrain.csv \
      "$train_url" 2>&1 || true

    if check_csv "data/nsl-kdd/KDDTrain.csv" 5000; then
        local sz=$(du -k data/nsl-kdd/KDDTrain.csv | cut -f1)
        echo "  ✓ KDDTrain.csv 下载成功 (${sz}K)"
    else
        echo "  ✗ KDDTrain.csv 下载无效"
        rm -f data/nsl-kdd/KDDTrain.csv
        return 1
    fi

    curl -L --connect-timeout 10 --max-time 180 --retry 2 \
      --progress-bar \
      -o data/nsl-kdd/KDDTest.csv \
      "$test_url" 2>&1 || true

    if check_csv "data/nsl-kdd/KDDTest.csv" 2000; then
        local sz=$(du -k data/nsl-kdd/KDDTest.csv | cut -f1)
        echo "  ✓ KDDTest.csv 下载成功 (${sz}K)"
    else
        echo "  ✗ KDDTest.csv 下载无效"
        rm -f data/nsl-kdd/KDDTest.csv
        return 1
    fi

    return 0
}

# === 源 1: UCI ML Repository（原始 KDD Cup 1999，作为后备） ===
if download_nsl \
    "https://archive.ics.uci.edu/ml/machine-learning-databases/kddcup99-mld/kddcup.data.gz" \
    "https://archive.ics.uci.edu/ml/machine-learning-databases/kddcup99-mld/corrected.gz" \
    "UCI ML Repository (原始 KDD Cup 1999)"; then
    echo "注意：下载的是 KDD Cup 1999 原始数据（非 NSL-KDD 改进版）"
elif download_nsl \
    "https://raw.githubusercontent.com/amrityadav1214/NSL-KDD/master/KDDTrain.csv" \
    "https://raw.githubusercontent.com/amrityadav1214/NSL-KDD/master/KDDTest.csv" \
    "GitHub 镜像"; then
    :
else
    echo ""
    echo "=============================================="
    echo "  自动下载失败，请手动下载 NSL-KDD"
    echo "=============================================="
    echo ""
    echo "方式 1（推荐）：从 UNB 官网下载"
    echo "  https://www.unb.ca/cic/datasets/nsl.html"
    echo "  填写表单后获取下载链接"
    echo ""
    echo "方式 2：Kaggle 下载"
    echo "  https://www.kaggle.com/datasets/hassan06/nslkdd"
    echo ""
    echo "下载后将文件放置到："
    echo "  data/nsl-kdd/KDDTrain.csv"
    echo "  data/nsl-kdd/KDDTest.csv"
    echo ""
    echo "然后重新运行本脚本以生成校验值"
    echo "=============================================="
    exit 1
fi

# 计算校验值
sha256sum data/nsl-kdd/KDDTrain.csv > data/nsl-kdd/KDDTrain.csv.sha256
sha256sum data/nsl-kdd/KDDTest.csv > data/nsl-kdd/KDDTest.csv.sha256

# 验证文件
echo "验证 NSL-KDD 文件完整性..."
if sha256sum -c data/nsl-kdd/KDDTrain.csv.sha256 && sha256sum -c data/nsl-kdd/KDDTest.csv.sha256; then
    echo "✓ NSL-KDD 下载完成并验证成功"
    echo "训练集: $(wc -l < data/nsl-kdd/KDDTrain.csv) 行, $(du -h data/nsl-kdd/KDDTrain.csv | cut -f1)"
    echo "测试集: $(wc -l < data/nsl-kdd/KDDTest.csv) 行, $(du -h data/nsl-kdd/KDDTest.csv | cut -f1)"
else
    echo "✗ NSL-KDD 文件校验失败"
    exit 1
fi
