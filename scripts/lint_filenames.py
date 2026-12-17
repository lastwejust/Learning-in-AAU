# -*- coding: utf-8 -*-
"""
检查新增资料文件的命名是否符合 docs/02 的规范。

用法（CI 里在仓库根目录执行）：
    git -c core.quotePath=false diff --name-status --diff-filter=AR base...head | python scripts/lint_filenames.py
（不加 -c core.quotePath=false 也行，脚本会自动还原 git 对中文路径的转义。）
也可以直接传文件路径：
    python scripts/lint_filenames.py "00-公共与平台课/大学物理/xxx.pdf"

退出码：0 = 全部合规（或没有待查文件）；1 = 有不合规项。
报告打印到 stdout，CI 拿它去评论 PR。
只检查错误级别的问题；警告级别只提示，不影响退出码。
"""
import codecs
import os
import re
import sys

# 只检查 0x- 开头的资料顶层目录；docs / scripts / 根目录文件跳过
CATEGORY_RE = re.compile(r"^\d{2}")
SKIP_BASENAMES = {"readme.md"}

FORBIDDEN_CHARS = set('\\:*?"<>|')
BAD_MARKERS = ("新建文件夹", "最终版", "QQ图片", "微信图片", "Screenshot", "ScreenShot")
RESIDUE_RE = re.compile(r"[\s_]*[（(]\d{1,2}[)）]\s*$")   # 结尾 (1)、(12)
COPY_RE = re.compile(r"[\s_-]*副本\s*$")                  # 结尾 - 副本
SCHOOL_RE = re.compile(r"安徽农业大学|AAU")
SEMESTER_RE = re.compile(r"^\d{4}-\d{4}-\d")              # 2023-2024-1
YEAR_RE = re.compile(r"^\d{4}年")                         # 2022年
UNKNOWN_TERM = "年份不详"                                  # 学年学期段的兜底填法
ROMAN_RE = re.compile(r"[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ]")     # 全角罗马数字 → 应换 ASCII
SETNUM_RE = re.compile(r"(试卷|试题|模拟卷|练习题)\d")      # 试卷1 → 应为 试卷_套1
ROMAN_MAP = {"Ⅰ": "I", "Ⅱ": "II", "Ⅲ": "III", "Ⅳ": "IV", "Ⅴ": "V",
             "Ⅵ": "VI", "Ⅶ": "VII", "Ⅷ": "VIII", "Ⅸ": "IX", "Ⅹ": "X",
             "Ⅺ": "XI", "Ⅻ": "XII"}


def suggest_name(basename):
    """按规范机械修正出一个建议名（仅供参考，语义信息如卷别需人工补）。"""
    stem, ext = os.path.splitext(basename)
    s = stem.replace(" ", "_")
    s = SCHOOL_RE.sub("", s)  # 校名无论在开头还是中间都去掉
    for k, v in ROMAN_MAP.items():
        s = s.replace(k, v)
    s = s.replace("《", "").replace("》", "")
    s = RESIDUE_RE.sub("", s)
    s = COPY_RE.sub("", s)
    s = re.sub(r"_{2,}", "_", s).strip("_")
    return s + ext


def check(basename):
    """返回 (errors, warnings)，元素为说明文字。"""
    errors, warnings = [], []
    if basename.lower() in SKIP_BASENAMES:
        return errors, warnings

    stem = os.path.splitext(basename)[0]
    if " " in basename:
        errors.append("文件名含空格（规范禁止），分隔符请统一用 `_`")
    if set(basename) & FORBIDDEN_CHARS:
        errors.append("文件名含非法字符：`\\ : * ? \" < > |`")
    for m in BAD_MARKERS:
        if m in basename:
            errors.append(f"文件名含「{m}」，像是临时文件名")
    if RESIDUE_RE.search(stem) or COPY_RE.search(stem):
        errors.append("文件名带 `(1)` / `- 副本` 下载残留后缀；两套不同的卷请按 `_套1`/`_套2` 编号")
    if SCHOOL_RE.search(basename):
        errors.append("文件名含校名：课程目录已限定学校，校名是冗余信息")
    if ROMAN_RE.search(basename):
        errors.append("罗马数字请统一用 ASCII 字母（如 `II` 而非 `Ⅱ`）")
    if "《" in basename or "》" in basename:
        warnings.append("书名号《》建议去掉，课程名直接写在学期后面")
    if SETNUM_RE.search(stem):
        warnings.append("多套资料请用 `_套N` 编号（如 `试卷_套2`），不要直接连数字")
    if not (SEMESTER_RE.match(stem) or YEAR_RE.match(stem) or stem.startswith(UNKNOWN_TERM)):
        warnings.append(f"文件名缺「学年学期」段：未知时以 `{UNKNOWN_TERM}_` 开头补齐结构，尽量不缺段")
    return errors, warnings


def unquote(path):
    """还原 git 对非 ASCII 路径的转义。core.quotePath 默认开启时，中文路径会被输出成
    "00-\\345\\205\\254…" 这种带引号的八进制形式，不还原的话会被下面的目录过滤全部跳过。"""
    if len(path) >= 2 and path[0] == '"' and path[-1] == '"':
        try:
            return codecs.decode(path[1:-1], "unicode_escape").encode("latin-1").decode("utf-8")
        except (UnicodeDecodeError, UnicodeEncodeError):
            pass
    return path


def main():
    # Windows 控制台默认 GBK，显式按 UTF-8 收发，和 CI（ubuntu）行为一致
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stdin and hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")

    if sys.stdin and not sys.stdin.isatty():
        raw = sys.stdin.read()
        paths = [unquote(line.split("\t")[-1]) for line in raw.splitlines() if line.strip()]
    else:
        paths = sys.argv[1:]
    if not paths:
        print("没有待检查的文件，跳过。")
        return

    report, failed, checked = [], False, 0
    for p in sorted(set(paths)):
        top = p.split("/")[0]
        if "/" not in p or not CATEGORY_RE.match(top):
            continue  # 只查资料目录里的文件
        if os.path.basename(p).lower() in SKIP_BASENAMES:
            continue  # README 不受命名规则约束，也不计入检查数
        errors, warnings = check(os.path.basename(p))
        checked += 1
        if not errors and not warnings:
            continue
        if errors:
            failed = True
        suggestion = suggest_name(os.path.basename(p))
        lines = [f"- {'❌' if errors else '⚠️'} `{p}`"]
        lines += [f"  - {m}" for m in errors]
        lines += [f"  - {m}" for m in warnings]
        lines.append(f"  - 建议名：`{suggestion}`（仅供参考，卷别、学期等语义信息需人工确认）")
        report.append("\n".join(lines))

    if not checked:
        print("新增 / 改名的文件里没有需要检查命名的内容（文档、脚本和 README 不在检查范围内）。")
        return
    if not report:
        print(f"✅ 新增文件命名全部合规（已检查 {checked} 个文件）。")
        return
    n_err = sum(1 for r in report if r.startswith("- ❌"))
    print(f"发现 {n_err} 个文件不合规、{len(report) - n_err} 个文件有改进建议（共检查 {checked} 个文件）：\n")
    print("\n".join(report))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
