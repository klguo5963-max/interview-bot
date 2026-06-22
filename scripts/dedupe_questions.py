#!python3
"""题库去重脚本 — 删除重复题，更新 question_tags.json 的 qid 引用"""
import json, re, sys
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
QUESTIONS_FILE = DATA / "questions.json"
TAGS_FILE = DATA / "question_tags.json"
BACKUP_FILE = DATA / "questions.json.bak"

def normalize(text: str) -> str:
    """归一化：去掉所有空白字符"""
    return re.sub(r'\s+', '', text).strip()

def load_json(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_json(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def main():
    # 1. 加载并备份
    questions = load_json(QUESTIONS_FILE)
    original_count = len(questions)
    shutil.copy2(QUESTIONS_FILE, BACKUP_FILE)
    print(f"✅ 已备份 → {BACKUP_FILE}")

    # 2. 分组：按归一化文本
    groups = defaultdict(list)
    for i, q in enumerate(questions):
        key = normalize(q['question'])
        groups[key].append(i)

    # 3. 找重复组
    dup_groups = {k: v for k, v in groups.items() if len(v) > 1}
    print(f"\n🔍 发现 {len(dup_groups)} 组完全重复（共 {sum(len(v) for v in dup_groups.values())} 题）")

    # 4. 找 [基础] 前缀与无前缀的重复
    prefix_map = {}  # normalized_base → [i_with_prefix, ...]
    base_indices = {}  # normalized_base → i_without_prefix
    for i, q in enumerate(questions):
        text = q['question']
        if text.startswith('[基础]'):
            base = normalize(text.replace('[基础]', '', 1))
            if base not in prefix_map:
                prefix_map[base] = []
            prefix_map[base].append(i)
        else:
            base_indices[normalize(text)] = i

    prefix_dups = []
    for base, pfx_indices in prefix_map.items():
        if base in base_indices:
            prefix_dups.append((base_indices[base], pfx_indices))

    print(f"🔍 发现 {len(prefix_dups)} 组 [基础] 前缀重复（共 {sum(1 + len(v) for _, v in prefix_dups)} 题）")

    # 5. 决定每组的保留版本（得分越高越优先）
    to_remove = set()
    id_remap = {}  # removed_id → kept_id

    def score(q):
        s = 0
        if q.get('answer', '').strip():
            s += 100  # 有答案优先
        if not q['question'].startswith('[基础]'):
            s += 10   # 无前缀优先
        return s

    # 处理完全重复组
    for key, indices in dup_groups.items():
        candidates = [(score(questions[i]), i) for i in indices]
        candidates.sort(key=lambda x: (-x[0], indices[0]))  # 同分按原始顺序
        best_idx = candidates[0][1]
        best_id = questions[best_idx]['id']
        for _, idx in candidates[1:]:
            qid = questions[idx]['id']
            to_remove.add(idx)
            id_remap[qid] = best_id

    # 处理 [基础] 前缀重复
    for base_idx, pfx_indices in prefix_dups:
        base_q = questions[base_idx]
        if base_idx in to_remove:
            continue  # 已经被标记删除就不作为保留方
        base_id = base_q['id']
        for pi in pfx_indices:
            if pi in to_remove:
                continue
            pf_q = questions[pi]
            # 如果前缀版有答案而基础版没有，保留前缀版
            if pf_q.get('answer', '') and not base_q.get('answer', ''):
                qid = questions[base_idx]['id']
                to_remove.add(base_idx)
                id_remap[qid] = pf_q['id']
            else:
                to_remove.add(pi)
                id_remap[pf_q['id']] = base_id

    # 6. 移除标记的题
    remove_indices = sorted(to_remove, reverse=True)
    for idx in remove_indices:
        questions.pop(idx)

    print(f"\n🗑️  删除 {len(to_remove)} 题，保留 {len(questions)} 题")

    # 7. 保存去重后的题库
    save_json(QUESTIONS_FILE, questions)

    # 8. 更新 question_tags.json 中的 qid 引用
    tags = load_json(TAGS_FILE)
    remap_count = 0

    def update_qids(node):
        nonlocal remap_count
        if isinstance(node, dict):
            if 'qids' in node and isinstance(node['qids'], list):
                new_qids = []
                for qid in node['qids']:
                    if qid in id_remap:
                        remap_count += 1
                        new_qid = id_remap[qid]
                        if new_qid not in new_qids:
                            new_qids.append(new_qid)
                    else:
                        if qid not in new_qids:
                            new_qids.append(qid)
                node['qids'] = new_qids
            for v in node.values():
                update_qids(v)
        elif isinstance(node, list):
            for item in node:
                update_qids(item)

    update_qids(tags)
    save_json(TAGS_FILE, tags)

    # 9. 验证：题库无重复
    questions2 = load_json(QUESTIONS_FILE)
    norm_check = defaultdict(list)
    for i, q in enumerate(questions2):
        norm_check[normalize(q['question'])].append(i)
    dup_after = {k: v for k, v in norm_check.items() if len(v) > 1}

    # 验证：question_tags 无死链接
    all_qids = {q['id'] for q in questions2}
    dead_links = []

    def check_dead_links(node):
        if isinstance(node, dict):
            if 'qids' in node and isinstance(node['qids'], list):
                for qid in node['qids']:
                    if qid not in all_qids:
                        dead_links.append(qid)
            for v in node.values():
                check_dead_links(v)
        elif isinstance(node, list):
            for item in node:
                check_dead_links(item)

    check_dead_links(load_json(TAGS_FILE))

    print(f"\n📊 最终统计:")
    print(f"  原题数: {original_count}")
    print(f"  删除: {len(to_remove)}")
    print(f"  保留: {len(questions)}")
    print(f"  去重后重复组: {len(dup_after)}")
    print(f"  tags 重映射: {remap_count}")
    print(f"  tags 死链接: {len(dead_links)}")

    if dup_after:
        print(f"  ⚠️ 仍有重复: {dup_after}")
    if dead_links:
        print(f"  ⚠️ 死链接: {dead_links}")

    print("\n✅ 去重完成")

if __name__ == '__main__':
    import shutil
    main()
