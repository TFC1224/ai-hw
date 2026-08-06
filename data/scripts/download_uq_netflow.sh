#!/bin/bash
# UQ NetFlow 数据集下载脚本
set -e

# 自动定位项目根目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

echo "下载 UQ NetFlow 数据集..."
echo "注意：数据托管在澳大利亚 CloudStor，国内服务器可能需要代理"
echo ""

# 创建目录
mkdir -p data/nf-cse-cic-ids2018-v2 data/nf-unsw-nb15-v2

# UQ Cyber Research Centre 下载链接
UQ_BASE_URL="https://cloudstor.aarnet.edu.au/plus/s/ds5zW91vdgjEj9i/download"

# 检查文件是否有效
check_data() {
    local f="$1"
    local min_kb="$2"
    if [ -f "$f" ]; then
        local sz=$(du -k "$f" | cut -f1)
        if [ "$sz" -ge "$min_kb" ]; then
            return 0
        fi
    fi
    return 1
}

# 下载函数：支持重试和代理
download_file() {
    local url="$1"
    local output="$2"
    local desc="$3"

    echo "下载 $desc..."

    # 如果已有有效数据则跳过
    local min_kb=10000  # 至少 10MB 才算有效
    if check_data "$output" $min_kb; then
        echo "  ✓ 文件已存在且有效，跳过下载"
        return 0
    fi

    # 尝试直连
    echo "  尝试直连..."
    if curl -L --connect-timeout 15 --max-time 1800 --retry 2 \
      --progress-bar \
      -o "$output" \
      "$url" 2>&1 | tee -a data/download_progress.log; then
        if check_data "$output" $min_kb; then
            echo "  ✓ 下载成功"
            return 0
        fi
    fi

    # 如果设置了代理，尝试通过代理
    if [ -n "$https_proxy" ] || [ -n "$HTTPS_PROXY" ] || [ -n "$http_proxy" ] || [ -n "$HTTP_PROXY" ]; then
        echo "  尝试通过代理..."
        if curl -L --connect-timeout 15 --max-time 1800 --retry 2 \
          --progress-bar \
          -o "$output" \
          "$url" 2>&1 | tee -a data/download_progress.log; then
            if check_data "$output" $min_kb; then
                echo "  ✓ 通过代理下载成功"
                return 0
            fi
        fi
    fi

    return 1
}

# 下载所有文件
FAILED=""

# NF-CSE-CIC-IDS2018-v2
if ! download_file \
    "$UQ_BASE_URL?path=%2FNF-CSE-CIC-IDS2018-v2&files=NF-CSE-CIC-IDS2018-v2.csv" \
    "data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv" \
    "NF-CSE-CIC-IDS2018-v2 CSV"; then
    FAILED="$FAILED NF-CSE-CIC-IDS2018-v2.csv"
fi

if ! download_file \
    "$UQ_BASE_URL?path=%2FNF-CSE-CIC-IDS2018-v2&files=NF-CSE-CIC-IDS2018-v2.parquet" \
    "data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.parquet" \
    "NF-CSE-CIC-IDS2018-v2 Parquet"; then
    FAILED="$FAILED NF-CSE-CIC-IDS2018-v2.parquet"
fi

# NF-UNSW-NB15-v2
if ! download_file \
    "$UQ_BASE_URL?path=%2FNF-UNSW-NB15-v2&files=NF-UNSW-NB15-v2.csv" \
    "data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.csv" \
    "NF-UNSW-NB15-v2 CSV"; then
    FAILED="$FAILED NF-UNSW-NB15-v2.csv"
fi

if ! download_file \
    "$UQ_BASE_URL?path=%2FNF-UNSW-NB15-v2&files=NF-UNSW-NB15-v2.parquet" \
    "data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.parquet" \
    "NF-UNSW-NB15-v2 Parquet"; then
    FAILED="$FAILED NF-UNSW-NB15-v2.parquet"
fi

# 如果有失败的，给出指引
if [ -n "$FAILED" ]; then
    echo ""
    echo "=============================================="
    echo "  部分文件下载失败:$FAILED"
    echo "=============================================="
    echo ""
    echo "可能的原因和解决方案："
    echo ""
    echo "1. 网络无法访问澳大利亚 CloudStor（国内服务器常见）"
    echo "   解决：设置代理环境变量"
    echo "     export https_proxy=http://your-proxy:port"
    echo "     然后重新运行本脚本"
    echo ""
    echo "2. 手动下载"
    echo "   访问 https://www.cyber.uq.edu.au/project/machine-learning-based-nids-datasets"
    echo "   手动下载后放置到对应目录："
    echo "     data/nf-cse-cic-ids2018-v2/"
    echo "     data/nf-unsw-nb15-v2/"
    echo ""
    echo "3. 仅用 NSL-KDD 做基线实验（跳过泛化测试）"
    echo "=============================================="

    # 不退出，因为 NSL-KDD 数据可能已经可用
    if [ -z "$(ls -A data/nf-cse-cic-ids2018-v2/*.csv data/nf-cse-cic-ids2018-v2/*.parquet data/nf-unsw-nb15-v2/*.csv data/nf-unsw-nb15-v2/*.parquet 2>/dev/null)" ]; then
        echo ""
        echo "当前 UQ NetFlow 目录为空，泛化测试将不可用"
    fi
    exit 1
fi

# 计算校验值
echo "计算校验值..."
for f in \
    data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv \
    data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.parquet \
    data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.csv \
    data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.parquet; do
    if [ -f "$f" ]; then
        sha256sum "$f" > "${f}.sha256"
    fi
done

# 生成合并校验文件
cat data/nf-cse-cic-ids2018-v2/*.sha256 > data/nf-cse-cic-ids2018-v2/SHA256SUMS 2>/dev/null || true
cat data/nf-unsw-nb15-v2/*.sha256 > data/nf-unsw-nb15-v2/SHA256SUMS 2>/dev/null || true

# 验证文件完整性
echo "验证下载文件..."
for sumfile in data/nf-cse-cic-ids2018-v2/SHA256SUMS data/nf-unsw-nb15-v2/SHA256SUMS; do
    if [ -s "$sumfile" ]; then
        if sha256sum -c "$sumfile"; then
            echo "✓ $(dirname $sumfile) 验证通过"
        else
            echo "✗ $(dirname $sumfile) 验证失败"
            exit 1
        fi
    fi
done

# 记录下载信息
echo "UQ NetFlow 下载信息记录：" >> data/download_progress.log
echo "下载时间: $(date)" >> data/download_progress.log
echo "NF-CSE-CIC-IDS2018-v2: $(du -sh data/nf-cse-cic-ids2018-v2/ 2>/dev/null | cut -f1)" >> data/download_progress.log
echo "NF-UNSW-NB15-v2: $(du -sh data/nf-unsw-nb15-v2/ 2>/dev/null | cut -f1)" >> data/download_progress.log

echo "✓ UQ NetFlow 数据集下载完成"
