#!/bin/bash
# 数据集完整性验证脚本
set -e

# 自动定位项目根目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$PROJECT_ROOT"

echo "验证所有下载的数据集..."

# 验证结果计数器
TOTAL_CHECKS=0
PASSED_CHECKS=0

# 验证函数
verify_dataset() {
    local dataset_name="$1"
    local files="$2"
    local expected_min_size="$3"  # 可选参数，预期最小文件大小

    echo "验证数据集: $dataset_name"

    for file in $files; do
        if [ -f "$file" ]; then
            TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

            # 检查文件大小
            file_size=$(du -h "$file" | cut -f1)
            echo "  ✓ 文件存在: $file (大小: $file_size)"

            # 如果设置了预期大小，进行简单验证
            if [ -n "$expected_min_size" ]; then
                size_bytes=$(du -b "$file" | cut -f1)
                min_bytes=$((expected_min_size * 1024 * 1024))  # MB to bytes

                if [ "$size_bytes" -lt "$min_bytes" ]; then
                    echo "  ⚠ 警告: 文件大小小于预期"
                else
                    PASSED_CHECKS=$((PASSED_CHECKS + 1))
                    echo "  ✓ 文件大小正常"
                fi
            else
                PASSED_CHECKS=$((PASSED_CHECKS + 1))
            fi

            # 如果有 SHA256 文件，进行校验
            if [ -f "${file}.sha256" ]; then
                echo "  校验 SHA256..."
                if sha256sum -c "${file}.sha256"; then
                    echo "  ✓ SHA256 校验通过"
                else
                    echo "  ✗ SHA256 校验失败"
                    return 1
                fi
            fi
        else
            echo "  ✗ 文件缺失: $file"
            return 1
        fi
    done

    echo ""
}

# 验证 NSL-KDD
verify_dataset "NSL-KDD" \
    "data/nsl-kdd/KDDTrain.csv data/nsl-kdd/KDDTest.csv" \
    10  # 预期最小 10MB

# 验证 CIC-IDS2017
verify_dataset "CIC-IDS2017" \
    "data/cic-ids2017/MachineLearningCSV.zip data/cic-ids2017/GeneratedLabelledFlows.zip" \
    100  # 预期最小 100MB

# 验证 UQ NetFlow - NF-CSE-CIC-IDS2018
verify_dataset "NF-CSE-CIC-IDS2018-v2" \
    "data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.parquet" \
    500  # 预期最小 500MB

# 验证 UQ NetFlow - NF-UNSW-NB15
verify_dataset "NF-UNSW-NB15-v2" \
    "data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.csv data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.parquet" \
    200  # 预期最小 200MB

# 统计结果
echo ""
echo "=== 验证结果汇总 ==="
echo "总检查项: $TOTAL_CHECKS"
echo "通过检查: $PASSED_CHECKS"
echo "失败检查: $((TOTAL_CHECKS - PASSED_CHECKS))"

if [ "$PASSED_CHECKS" -eq "$TOTAL_CHECKS" ]; then
    echo "✓ 所有数据集验证通过！"
    exit 0
else
    echo "✗ 部分数据集验证失败，请检查上述错误信息"
    exit 1
fi