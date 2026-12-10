#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""法答网精选答问 增量更新：发现官网新批次 -> 解析 -> 合并 -> 同步 data.js + MD + 更新日志"""
import sys, os, re, json, time
# 通用路径：脚本所在目录为 ART（放 all_qa.json），上一级为仓库根 KB（放 data.js / MD问答库）
ART = os.path.dirname(os.path.abspath(__file__))
KB  = os.path.dirname(ART)
sys.path.insert(0, ART)
import fetch_all as F
import requests
from bs4 import BeautifulSoup


def crawl_date(html):
    m = re.search(r'(20\d{2})[-年/](\d{1,2})[-月/](\d{1,2})', html)
    return f'{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}' if m else ''


def discover_batches():
    """从官网搜索页动态发现所有批次的 批次号->URL"""
    found = {}
    for pg in range(1, 8):
        url = ('https://www.court.gov.cn/search.html?content='
               + requests.utils.quote('法答网精选答问') + f'&page={pg}')
        try:
            html = F.get_html(url)
        except Exception:
            continue
        soup = BeautifulSoup(html, 'html.parser')
        for a in soup.find_all('a', href=True):
            title = a.get_text(' ', strip=True)
            m = re.search(r'/zixun/xiangqing/(\d+)\.html', a['href'])
            if not m or '法答网' not in title:
                continue
            bm = re.search(r'第([一二三四五六七八九十百零\d]+)批', title)
            if not bm:
                continue
            b = F.cn2num(bm.group(1))
            if b > 0:
                found[b] = f'https://www.court.gov.cn/zixun/xiangqing/{m.group(1)}.html'
        time.sleep(0.2)
    return found


def batch_title(html, batch):
    sp = BeautifulSoup(html, 'html.parser')
    tt = sp.find('h1') or sp.find(class_='title')
    title = re.sub(r'\s+', '', tt.get_text()) if tt else f'第{batch}批'
    title = re.sub(r'^法答网精选答问[（(]?第?[一二三四五六七八九十\d]+批[）)]?[—\-]*', '', title)
    title = title.replace('法答网精选答问', '') or f'第{batch}批'
    return title


def safe(s):
    return re.sub(r'[\\/:*?"<>|]', '', s).strip()[:30]


def gen_md_for(items):
    """为新批次问答生成独立 MD 文件"""
    base = os.path.join(KB, 'MD问答库')
    os.makedirs(base, exist_ok=True)
    n = 0
    for q in items:
        bdir = os.path.join(base, f'第{q["batch"]:02d}批_{safe(q["batchTitle"])}')
        os.makedirs(bdir, exist_ok=True)
        num = q['id'].split('-')[1]
        fn = os.path.join(bdir, f'{num}_{safe(q["question"])}.md')
        md = f'''# 法答网精选答问（第{q["batch"]}批）——{q["batchTitle"]}

**问题{num}：** {q["question"]}

**发布日期：** {q.get("date","")}　　**部门法：** {q["topic"]}

## 答疑意见

{q["answer"]}

---

**咨询人：** {q["consultant"] or '（官网原文未列明）'}

**答疑专家：** {q["expert"] or '（官网原文未列明）'}

**出处：** 法答网精选答问（第{q["batch"]}批）——{q["batchTitle"]}

**原文链接：** {q["url"]}

> 来源：最高人民法院官网（court.gov.cn）{q.get('source','')}。本文件为学习研究整理，答疑意见著作权归最高人民法院及答疑专家所有，具体内容以官网原文为准。
'''
        open(fn, 'w', encoding='utf-8').write(md)
        n += 1
    return n


def write_data(allqa):
    lines = [
        '// 法答网精选答问知识库 - 全量数据（来源：最高人民法院官网 court.gov.cn）',
        f'// 最后同步时间：{time.strftime("%Y-%m-%d %H:%M:%S")}　共 {len(allqa)} 条',
        'window.FADA_DATA = ' + json.dumps(allqa, ensure_ascii=False, indent=1) + ';'
    ]
    open(os.path.join(KB, 'data.js'), 'w', encoding='utf-8').write('\n'.join(lines))


def main():
    log = []
    data_path = os.path.join(ART, 'all_qa.json')
    existing = json.load(open(data_path, encoding='utf-8'))
    have = set(q['batch'] for q in existing)
    log.append(f'本地现有：{len(have)} 批 / {len(existing)} 条')

    online = discover_batches()
    log.append(f'官网发现：{len(online)} 批' + (f'（第{min(online)}~{max(online)}批）' if online else ''))

    # 候选来源合并：搜索页动态发现 + 已知官网清单兜底 + 转载批
    candidates = dict(online)
    for docid, b in F.OFFICIAL.items():
        candidates.setdefault(b, f'https://www.court.gov.cn/zixun/xiangqing/{docid}.html')
    for b, u in F.MIRROR.items():
        candidates[b] = u

    new_batches = sorted(set(candidates) - have)
    log.append(f'待更新批次：{new_batches if new_batches else "无（已是最新）"}')

    added = []
    for b in new_batches:
        url = candidates[b]
        try:
            html = F.get_html(url)
        except Exception as e:
            log.append(f'  第{b}批 抓取失败：{type(e).__name__}')
            continue
        title = batch_title(html, b)
        qa, err = F.parse_official(html, b, title, url)
        dt = crawl_date(html)
        is_mirror = b in F.MIRROR
        for q in qa:
            q['date'] = dt
            q['source'] = '地方法院转载（柳江区法院）' if is_mirror else '最高人民法院官网'
        added.extend(qa)
        log.append(f'  第{b}批（{title[:16]}）新增 {len(qa)} 条' + (f' ⚠{err}' if err else ''))
        time.sleep(0.3)

    if added:
        existing.extend(added)
        existing.sort(key=lambda q: (-q['batch'],
                      int(q['id'].split('-')[1]) if q['id'].split('-')[1].isdigit() else 0))
        json.dump(existing, open(data_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        write_data(existing)
        nmd = gen_md_for(added)
        log.append(f'✅ 已合并 {len(added)} 条，生成 {nmd} 个 MD，data.js 已同步')
        result = {'updated': True, 'new_batches': new_batches,
                  'added_count': len(added), 'total': len(existing)}
    else:
        # 即使无新增，也刷新一次 data.js 的同步时间戳
        write_data(existing)
        result = {'updated': False, 'new_batches': [], 'added_count': 0, 'total': len(existing)}

    log.append(f'当前总计：{len(existing)} 条')
    print('\n'.join(log))
    print('RESULT_JSON=' + json.dumps(result, ensure_ascii=False))
    # 写日志供定时任务留痕
    with open(os.path.join(ART, 'update_log.txt'), 'a', encoding='utf-8') as f:
        f.write(f'\n[{time.strftime("%Y-%m-%d %H:%M:%S")}]\n' + '\n'.join(log) + '\n')
    return result


if __name__ == '__main__':
    main()
