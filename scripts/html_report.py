"""Standalone report: no JavaScript, network resources or unescaped filenames."""
from html import escape
import re
from disk_diagnose import human_size


def render_html(report):
    e = lambda value: escape(str(value), quote=True)
    sections = []
    for title, field in [('大文件排行', 'top_files'), ('一级子目录排行', 'top_directories')]:
        rows = ''.join('<tr><td>{}</td><td>{}</td></tr>'.format(e(item['path']), e(human_size(item['bytes']))) for item in report[field])
        sections.append('<h2>{}</h2><table><tr><th>路径</th><th>占用</th></tr>{}</table>'.format(title, rows))
    types = ''.join('<div class="type"><span>{} · {}个</span><b>{}%</b><div class="track"><div style="width:{}%"></div></div></div>'.format(e(item['extension']), item['files'], item['percent'], max(0, min(100, item['percent']))) for item in report['types'])
    template = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>存储洞察 · 诊断报告</title><style>
body{font:15px/1.7 system-ui,sans-serif;background:#f3f6f9;color:#203248;margin:0}main{max-width:1000px;margin:40px auto;padding:30px;background:white;border-radius:18px}h1{font-size:32px;margin:0}h2{margin-top:30px}p{overflow-wrap:anywhere}.muted{color:#708297}.metrics{display:flex;gap:14px;flex-wrap:wrap}.metric{background:#e7f7f3;padding:18px 26px;border-radius:12px}.metric b{display:block;font-size:27px}table{width:100%;border-collapse:collapse;table-layout:fixed}td,th{text-align:left;padding:12px;border-bottom:1px solid #e2e9f0;overflow-wrap:anywhere}th:last-child,td:last-child{width:150px}.type{margin:12px 0}.type b{float:right}.track{height:8px;background:#edf3f7;border-radius:5px}.track div{height:8px;background:#0f8e7d;border-radius:5px}@media print{body{background:white}main{margin:0;padding:0}}
</style><main><p class="muted">第25组 · openKylin</p><h1>存储洞察</h1><p>目录：ROOT</p><p class="muted">生成时间：TIME · 状态：STATE · 口径：METRIC</p><div class="metrics"><div class="metric">文件占用<b>SIZE</b></div><div class="metric">唯一文件<b>FILES</b></div><div class="metric">子目录<b>DIRS</b></div></div><h2>文件类型分布</h2>TYPES SECTIONS<h2>扫描边界</h2><p>SKIPS</p><p class="muted">文件占用不等于可回收空间；硬链接去重，目录元数据不计入。阈值只筛选排行，类型占比覆盖全部成功统计的文件。回收站内的文件通常仍占空间。部分完成的报告不代表全目录结果。</p></main></html>'''
    values = {'SECTIONS': ''.join(sections), 'TYPES': types, 'ROOT': e(report['root']),
        'TIME': e(report['generated_at']), 'STATE': e(report['status']), 'METRIC': e(report['metric']),
        'SIZE': e(human_size(report['total_bytes'])), 'FILES': str(report['files']),
        'DIRS': str(report['directories']), 'SKIPS': e(report['skipped_counts'])}
    return re.sub(r'\b(SECTIONS|TYPES|ROOT|TIME|STATE|METRIC|SIZE|FILES|DIRS|SKIPS)\b', lambda match: values[match[0]], template)
