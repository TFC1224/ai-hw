#!/bin/bash
# CIC-IDS2017 数据集下载脚本
set -e

# 自动定位项目根目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

echo "下载 CIC-IDS2017 数据集..."
echo "注意：CIC-IDS2017 需要从 UNB 官网注册后获取真实下载链接"
echo ""

# 创建目录
mkdir -p data/cic-ids2017/{raw,full_data,backup}

# ============================================
# 重要：以下 URL 为占位符，需要替换为真实链接
# 获取方式：https://www.unb.ca/cic/datasets/ids-2017.html
# 填写申请表单后，UNB 会发送包含真实下载链接的邮件
# ============================================

# 检查是否已有有效数据
check_zip() {
    local f="$1"
    if [ -f "$f" ]; then
        local sz=$(du -k "$f" | cut -f1)
        # 真实 MachineLearningCSV.zip 约 4GB = 4,000,000K
        # 如果小于 100MB 则可能是假的
        if [ "$sz" -gt 100000 ]; then
            return 0
        fi
    fi
    return 1
}

# 如果已有有效数据则跳过
if check_zip "data/cic-ids2017/MachineLearningCSV.zip"; then
    echo "✓ MachineLearningCSV.zip 已存在且看起来有效，跳过下载"
else
    # 尝试下载（占位符 URL，预期会失败）
    echo "尝试下载 MachineLearningCSV.zip..."
    echo ""

    # 用户可通过环境变量设置真实 URL
    CIC_CSV_URL="${CIC_CSV_URL:-}"

    if [ -z "$CIC_CSV_URL" ]; then
        echo "=============================================="
        echo "  未设置 CIC_CSV_URL 环境变量"
        echo "=============================================="
        echo ""
        echo "CIC-IDS2017 需要手动获取下载链接。步骤："
        echo ""
        echo "1. 访问 https://www.unb.ca/cic/datasets/ids-2017.html"
        echo "2. 填写申请表单（学术邮箱）"
        echo "3. 收到邮件后获取 MachineLearningCSV.zip 的真实下载链接"
        echo "4. 设置环境变量后重新运行："
        echo ""
        echo "   export CIC_CSV_URL='你的真实下载链接'"
        echo "   bash data/scripts/download_cic_ids.sh"
        echo ""
        echo "或者手动下载后放置到："
        echo "   data/cic-ids2017/MachineLearningCSV.zip"
        echo ""
        echo "之后重新运行本脚本以自动解压和校验"
        echo "=============================================="
        exit 1
    fi

    curl -L --connect-timeout 10 --max-time 3600 --retry 2 \
      --progress-bar \
      -o data/cic-ids2017/MachineLearningCSV.zip \
      "$CIC_CSV_URL" 2>&1 | tee -a data/download_progress.log

    if ! check_zip "data/cic-ids2017/MachineLearningCSV.zip"; then
        echo "✗ 下载的文件过小（可能为无效链接或 HTML 错误页），已保存至"
        echo "  data/cic-ids2017/MachineLearningCSV.zip"
        echo "请检查 URL 是否正确，或手动下载后替换"
        exit 1
    fi
fi

# 备份原始文件
cp data/cic-ids2017/MachineLearningCSV.zip data/cic-ids2017/backup/

# 解压数据
echo "解压 MachineLearningCSV.zip..."
cd data/cic-ids2017/

if unzip -o MachineLearningCSV.zip -d raw/; then
    echo "MachineLearningCSV 解压完成"
else
    echo "✗ MachineLearningCSV.zip 解压失败，文件可能损坏"
    exit 1
fi

cd "$PROJECT_ROOT"

# 计算校验值
echo "计算文件校验值..."
sha256sum data/cic-ids2017/MachineLearningCSV.zip > data/cic-ids2017/MachineLearningCSV.zip.sha256

# 生成数据清单
echo "生成 CIC-IDS2017 数据清单..."
find data/cic-ids2017/raw/ -type f | head -20 > data/cic-ids2017/raw_MANIFEST.txt

# 记录下载信息
echo "CIC-IDS2017 下载信息记录：" >> data/download_progress.log
echo "下载时间: $(date)" >> data/download_progress.log
echo "文件大小: $(du -h data/cic-ids2017/MachineLearningCSV.zip)" >> data/download_progress.log

echo "✓ CIC-IDS2017 下载完成并验证成功"
