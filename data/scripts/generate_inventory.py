#!/usr/bin/env python3
# 数据集清单生成脚本
import os
import hashlib
import json
import subprocess
from datetime import datetime

# 自动定位项目根目录并切换工作目录
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_SCRIPT_DIR, "..", ".."))
os.chdir(_PROJECT_ROOT)

def calculate_sha256(filepath):
    """计算文件 SHA256 值"""
    sha256_hash = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            sha256_hash.update(chunk)
    return sha256_hash.hexdigest()

def get_file_size(filepath):
    """获取文件大小（MB）"""
    size_bytes = os.path.getsize(filepath)
    return round(size_bytes / (1024 * 1024), 2)

def estimate_csv_rows(filepath):
    """快速估算 CSV 文件行数"""
    try:
        # 使用 shell 命令快速计算
        result = subprocess.run(['wc', '-l', filepath], capture_output=True, text=True)
        if result.returncode == 0:
            lines = result.stdout.strip().split()[0]
            return int(lines)
    except:
        pass

    # 备用方法：读取前几行估算
    sample_size = 1000
    with open(filepath, 'r') as f:
        for i, line in enumerate(f):
            if i >= sample_size:
                break
        # 简单线性估算（不精确，但快速）
        avg_bytes_per_line = os.path.getsize(filepath) / sample_size if sample_size > 0 else 0
        estimated_lines = int(os.path.getsize(filepath) / avg_bytes_per_line)
        return estimated_lines

def scan_datasets():
    """扫描所有数据集并生成清单"""
    data_dir = "data"
    datasets = {}

    # 扫描各数据集目录
    dataset_dirs = [
        "nsl-kdd",
        "cic-ids2017",
        "nf-cse-cic-ids2018-v2",
        "nf-unsw-nb15-v2"
    ]

    for dataset_name in dataset_dirs:
        dataset_path = os.path.join(data_dir, dataset_name)
        if os.path.exists(dataset_path):
            datasets[dataset_name] = {}

            # 扫描文件
            for root, dirs, files in os.walk(dataset_path):
                for file in files:
                    if not file.endswith('.sha256'):  # 跳过校验文件
                        filepath = os.path.join(root, file)
                        rel_path = os.path.relpath(filepath, dataset_path)

                        file_info = {
                            "path": rel_path,
                            "size_mb": get_file_size(filepath),
                            "sha256": calculate_sha256(filepath),
                            "download_date": datetime.fromtimestamp(os.path.getmtime(filepath)).isoformat()
                        }

                        # 如果是 CSV 文件，估算行数
                        if file.endswith('.csv'):
                            file_info["estimated_rows"] = estimate_csv_rows(filepath)

                        datasets[dataset_name][rel_path] = file_info

    return datasets

def generate_inventory():
    """生成完整的数据清单"""
    print("扫描数据集...")
    datasets = scan_datasets()

    # 生成 JSON 清单
    inventory = {
        "generated_date": datetime.now().isoformat(),
        "total_datasets": len(datasets),
        "datasets": datasets,
        "summary": {
            "total_files": sum(len(ds) for ds in datasets.values()),
            "total_size_mb": sum(
                sum(info["size_mb"] for info in ds.values())
                for ds in datasets.values()
            )
        }
    }

    # 保存 JSON 清单
    inventory_path = os.path.join("data", "dataset_inventory.json")
    with open(inventory_path, 'w', encoding='utf-8') as f:
        json.dump(inventory, f, indent=2, ensure_ascii=False)

    # 生成 Markdown 清单
    markdown_path = os.path.join("data", "dataset_inventory.md")
    generate_markdown_inventory(inventory, markdown_path)

    print(f"✓ 数据清单生成完成:")
    print(f"  JSON: {inventory_path}")
    print(f"  Markdown: {markdown_path}")

    # 打印汇总信息
    print("\n=== 数据汇总 ===")
    for name, dataset in datasets.items():
        total_size = sum(info["size_mb"] for info in dataset.values())
        total_files = len(dataset)
        print(f"{name}: {total_files} 文件, {total_size:.1f} MB")

    print(f"总计: {inventory['summary']['total_files']} 文件, {inventory['summary']['total_size_mb']:.1f} MB")

def generate_markdown_inventory(inventory, output_path):
    """生成 Markdown 格式的数据清单"""
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("# AI-MCTS 数据集清单\n\n")
        f.write(f"生成时间: {inventory['generated_date']}\n\n")

        f.write(f"## 数据汇总\n\n")
        f.write(f"- 数据集数量: {inventory['total_datasets']}\n")
        f.write(f"- 文件总数: {inventory['summary']['total_files']}\n")
        f.write(f"- 总大小: {inventory['summary']['total_size_mb']:.1f} MB\n\n")

        for dataset_name, dataset in inventory['datasets'].items():
            f.write(f"## {dataset_name}\n\n")

            # 数据集汇总
            total_size = sum(info["size_mb"] for info in dataset.values())
            total_files = len(dataset)
            f.write(f"- 文件数: {total_files}\n")
            f.write(f"- 总大小: {total_size:.1f} MB\n\n")

            f.write("| 文件 | 大小 (MB) | SHA256 | 下载时间 |\n")
            f.write("|------|----------|--------|----------|\n")

            for file_path, info in dataset.items():
                size_str = f"{info['size_mb']:.1f}"
                sha256_short = info['sha256'][:12] + "..."
                download_date = info['download_date'][:10]  # 只显示日期

                if 'estimated_rows' in info:
                    file_info = f"{file_path} (~{info['estimated_rows']} 行)"
                else:
                    file_info = file_path

                f.write(f"| {file_info} | {size_str} | {sha256_short} | {download_date} |\n")

            f.write("\n")

if __name__ == "__main__":
    generate_inventory()