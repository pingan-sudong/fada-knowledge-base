#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量抓取最高人民法院法答网精选答问全量问答（40批）"""
import requests,re,json,time,os
from bs4 import BeautifulSoup

H={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
CN={'零':0,'一':1,'二':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}

def cn2num(s):
    """中文数字转阿拉伯数字，支持 十/二十/三十/四十 等"""
    s=s.strip()
    if s.isdigit(): return int(s)
    if s=='十': return 10
    if '十' in s:
        parts=s.split('十')
        a=CN.get(parts[0],0) if parts[0] else 1
        b=CN.get(parts[1],0) if len(parts)>1 and parts[1] else 0
        return a*10+b
    n=0
    for ch in s: n=n*10+CN.get(ch,0)
    return n

# 批次URL清单：38个官网 + 2个柳州法院转载
OFFICIAL={
 519921:40,515511:39,504661:38,488441:37,487091:36,485941:35,484391:34,483111:33,
 481991:32,481371:30,481361:31,480761:29,478831:28,472471:26,471151:25,469701:23,
 469691:24,469021:22,466371:21,465691:20,464401:19,459181:17,455371:16,452221:15,
 451061:14,451051:13,448831:12,448271:11,446311:10,441371:9,439701:8,438391:7,
 434921:6,433701:5,429992:4,428772:3,426912:2,426272:1,
}
MIRROR={18:'https://lzljfy.gxcourt.gov.cn/article/detail/2025/09/id/8992720.shtml',
        27:'https://lzljfy.gxcourt.gov.cn/article/detail/2026/01/id/9135608.shtml'}

# 部门法推断（按专题标题关键词）
TOPIC_MAP=[
 ('刑事','刑事'),('执行','执行'),('婚姻家庭','婚家'),('婚家','婚家'),('仲裁','仲裁'),
 ('知识产权','知产'),('专利','知产'),('植物新品种','知产'),('反垄断','知产'),
 ('环境资源','环境'),('国家赔偿','国赔'),('司法救助','国赔'),('立案','立案'),
 ('行政','行政'),('诉讼时效','合同'),('人格权','人格权'),('工伤保险','劳动'),
 ('劳动争议','劳动'),('民营','公司'),('商事','合同'),('合同','合同'),('传销','刑事'),
 ('引渡','刑事'),('串通投标','刑事'),('食品药品','行政'),('未成年人','婚家'),
 ('人民陪审','司法'),('国际商事','商事'),
]

def guess_topic(title, question=''):
    for kw,t in TOPIC_MAP:
        if kw in title: return t
    # 早期批次无专题名，按问题内容关键词归类
    q=question or ''
    CONTENT_MAP=[
     ('刑事','刑事','犯罪|刑罚|缓刑|吸毒|贩毒|盗窃|诈骗|受贿|渎职|赌博|刑期|数罪|自首|立功|累犯|监狱|假释|减刑|没收|毒品'),
     ('执行','执行','被执行人|执行法院|执行异议|代位权|以物抵债|执行担保|执行和解|追加.*被执行人|保全|冻结|查封|拍卖'),
     ('婚家','婚家','离婚|夫妻|婚姻|抚养|赡养|继承|收养|彩礼|家庭|子女|配偶|监护'),
     ('劳动','劳动','劳动|工伤|社保|社会保险|工资|加班|解除劳动合同|劳动者|用人单位| employment'),
     ('公司','公司','股东|股权|公司|出资|决议|法定代表人|破产|清算|债权人'),
     ('合同','合同|债权','合同|债权|债务|违约|利息|借款|买卖|租赁|担保|定金|时效|抵销|解除'),
     ('行政','行政','行政|行政处罚|行政许可|行政赔偿|复议|被告|政府'),
     ('知产','知产','专利|商标|著作权|知识产权|不正当竞争|技术秘密| Plant'),
     ('人格权','人格权','名誉|隐私|肖像|人格|个人信息|姓名权'),
     ('环境','环境','环境|生态|污染|赔偿磋商|公益诉讼'),
    ]
    import re as _re
    for t,_,pat in CONTENT_MAP:
        if _re.search(pat,q): return t
    return '综合'

def get_html(url):
    last=None
    for attempt in range(3):
        try:
            r=requests.get(url,headers=H,timeout=30)
            r.encoding='utf-8'
            if r.status_code==200 and len(r.text)>500: return r.text
            last=f'HTTP {r.status_code}'
        except Exception as e:
            last=type(e).__name__
        time.sleep(0.8*(attempt+1))
    raise RuntimeError(f'重试3次仍失败: {last}')

def parse_official(html, batch, title, url):
    """解析官网页面，返回问答列表"""
    soup=BeautifulSoup(html,'html.parser')
    z=(soup.find(id='zoom') or soup.find(class_='txt_txt') or soup.find(class_='TRS_Editor')
       or soup.find(class_='yui-g') or soup.find(class_='article-content') or soup.find(class_='content'))
    if not z or '问题1' not in z.get_text():
        # 兜底：找含'问题1'的div，取文本最短（最深层）的
        cands=[d for d in soup.find_all('div') if '问题1' in d.get_text() and len(d.get_text())>1500]
        z=min(cands,key=lambda d:len(d.get_text()),default=z)
    if not z: return [],'未找到正文容器'
    # 双轨提取：优先 p 标签（多数批次），不足时用换行文本（strong/裸文本排版）
    def to_paras(raw):
        return [re.sub(r'\s+',' ',t).strip() for t in raw if t.strip()]
    ps=[p.get_text(' ',strip=True) for p in z.find_all('p')]
    paras=to_paras(ps)
    q_re_test=re.compile(r'^问题\s*\d+\s*[：:]')
    if sum(1 for p in paras if q_re_test.match(p))<2:
        paras=to_paras(z.get_text('\n',strip=True).split('\n'))
    if sum(1 for p in paras if q_re_test.match(p))<2:
        # 第三轨：单段连续文本，用 问题N： 正则切分（转载页常见）
        whole=re.sub(r'\s+',' ',z.get_text(' ',strip=True))
        marks=list(re.finditer(r'问题\s*(\d+)\s*[：:]',whole))
        if len(marks)>=2:
            paras=[]
            for i,m in enumerate(marks):
                seg=whole[m.start():(marks[i+1].start() if i+1<len(marks) else len(whole))]
                # 在段内把 答疑意见/咨询人/答疑专家 前插入换行，拆成多个逻辑段
                seg=re.sub(r'(答疑意见|咨询人|答疑专家|答复专家)\s*[：:]',r'\n\1：',seg)
                paras.extend([x.strip() for x in seg.split('\n') if x.strip()])

    qa=[]; cur=None
    q_re=re.compile(r'^问题\s*(\d+)\s*[：:]\s*(.+)$')
    consult_re=re.compile(r'^咨询人\s*[：:]\s*(.+)$')
    expert_re=re.compile(r'^(?:答疑专家|答复专家)\s*[：:]\s*(.+)$')
    ans_re=re.compile(r'^答疑意见\s*[：:]\s*(.*)$')
    for p in paras:
        m=q_re.match(p)
        if m:
            if cur: qa.append(cur)
            qtext=m.group(2).strip()
            cur={'id':f'{batch}-{m.group(1)}','batch':batch,'batchTitle':title,
                 'topic':guess_topic(title,qtext),'question':qtext,
                 'answerParts':[],'consultant':'','expert':'','url':url,'source':'最高人民法院官网'}
            continue
        m=consult_re.match(p)
        if m and cur:
            cur['consultant']=m.group(1).strip(); continue
        m=expert_re.match(p)
        if m and cur:
            cur['expert']=m.group(1).strip(); continue
        m=ans_re.match(p)
        if m and cur:
            if m.group(1).strip(): cur['answerParts'].append(m.group(1).strip())
            continue
        if cur and cur['answerParts'] is not None:
            # 跳过开栏语/标题行
            if any(k in p for k in ['开栏语','开栏的话','法答网是最高人民法院','信息来源','责任编辑']): continue
            cur['answerParts'].append(p)
    if cur: qa.append(cur)
    for q in qa:
        q['answer']='\n\n'.join(q.pop('answerParts'))
    return qa,None

def main():
    results=[]
    log=[]
    # 官网38批
    for docid,batch in sorted(OFFICIAL.items(),key=lambda x:-x[1]):
        url=f'https://www.court.gov.cn/zixun/xiangqing/{docid}.html'
        try:
            html=get_html(url)
            # 提取标题
            sp=BeautifulSoup(html,'html.parser')
            tt=sp.find('h1') or sp.find(class_='title')
            title=re.sub(r'\s+','',tt.get_text()) if tt else f'第{batch}批'
            title=re.sub(r'^法答网精选答问[（(]?第?[一二三四五六七八九十\d]+批[）)]?[—\-]*','',title)
            title=title.replace('法答网精选答问','') or f'第{batch}批'
            qa,err=parse_official(html,batch,title,url)
            results.extend(qa)
            log.append(f'第{batch:>2}批(官网) {url.split("/")[-1]}: {len(qa)}条 标题={title[:20]}'+(f' ⚠{err}' if err else ''))
            time.sleep(0.3)
        except Exception as e:
            log.append(f'第{batch:>2}批(官网) 失败: {type(e).__name__} {str(e)[:60]}')
    # 转载2批
    for batch,url in MIRROR.items():
        try:
            html=get_html(url)
            sp=BeautifulSoup(html,'html.parser')
            tt=sp.find('h1') or sp.find(class_='title')
            title=re.sub(r'\s+','',tt.get_text()) if tt else f'第{batch}批'
            title=re.sub(r'^法答网精选答问[（(]?第?[一二三四五六七八九十\d]+批[）)]?[—\-]*','',title).replace('法答网精选答问','') or f'第{batch}批'
            qa,err=parse_official(html,batch,title,url)
            for q in qa: q['source']='地方法院转载（柳江区法院）'
            results.extend(qa)
            log.append(f'第{batch:>2}批(转载) : {len(qa)}条 标题={title[:20]}'+(f' ⚠{err}' if err else ''))
            time.sleep(0.3)
        except Exception as e:
            log.append(f'第{batch:>2}批(转载) 失败: {type(e).__name__} {str(e)[:60]}')

    results.sort(key=lambda q:(-q['batch'],int(q['id'].split('-')[1]) if q['id'].split('-')[1].isdigit() else 0))
    _out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'all_qa.json')
    with open(_out, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print('\n'.join(log))
    print(f'\n=== 总计 {len(results)} 条问答 ===')
    print('批次覆盖:',sorted(set(q['batch'] for q in results)))
    from collections import Counter
    print('部门法分布:',dict(Counter(q['topic'] for q in results)))
    # 质量抽检
    bad=[q['id'] for q in results if not q['question'] or len(q['answer'])<30 or not q['consultant']]
    print('字段异常条目:',bad[:20],f'(共{len(bad)}条)')

if __name__=='__main__':
    main()
